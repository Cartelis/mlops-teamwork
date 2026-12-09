"""Inference API: loads the @champion model from the MLflow registry once at startup.

If the model cannot be loaded the process exits (fail fast), so the pod never becomes
ready and Kubernetes keeps sending traffic to the old pods.
"""
import os
import time
from typing import Annotated

import mlflow
from fastapi import FastAPI, Request
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Histogram,
    generate_latest,
)
from pydantic import BaseModel, Field, StringConstraints
from starlette.responses import Response

from common import connect_tracking

METRIC_REGISTRY = CollectorRegistry()
REQUESTS = Counter(
    "propaganda_api_requests_total",
    "HTTP requests",
    ["method", "endpoint", "status"],
    registry=METRIC_REGISTRY,
)
LATENCY = Histogram(
    "propaganda_api_request_duration_seconds",
    "Latency",
    ["endpoint"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0),
    registry=METRIC_REGISTRY,
)
PREDICTIONS = Counter(
    "propaganda_predictions_total",
    "Predictions by label",
    ["label"],
    registry=METRIC_REGISTRY,
)
TEXTS = Histogram(
    "propaganda_api_batch_size",
    "Texts per request",
    buckets=(1, 2, 4, 8, 16, 32, 64),
    registry=METRIC_REGISTRY,
)

connect_tracking()

MODEL_URI = os.environ.get("MODEL_URI", "models:/propaganda-classifier@champion")
MAX_TEXTS = 64      # one request = at most one page of moderator work
MAX_CHARS = 2000    # PTC sentences: p95 ≈ 47 words, longest ≈ 130 words

model = mlflow.sklearn.load_model(MODEL_URI)

model_ref = MODEL_URI.removeprefix("models:/")
model_name, separator, model_alias = model_ref.rpartition("@")
if separator:
    registered_model = mlflow.MlflowClient().get_model_version_by_alias(model_name, model_alias)
    MODEL_INFO = {
        "version": str(registered_model.version),
        "run_id": registered_model.run_id,
    }
else:
    MODEL_INFO = {"version": None, "run_id": None}
app = FastAPI(title="Propaganda detection API")

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_CHARS)]


class PredictRequest(BaseModel):
    texts: list[Text] = Field(min_length=1, max_length=MAX_TEXTS)

@app.middleware("http")
async def observe(request: Request, call_next):
    start = time.perf_counter()
    status = 500  # jei call_next išmes išimtį, tai ir bus 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        route = request.scope.get("route")
        path = route.path if route else "unmatched"  # riboja label'ų kiekį (nepažįstami keliai)
        REQUESTS.labels(request.method, path, str(status)).inc()
        if path in ("/predict", "/health"):
            LATENCY.labels(path).observe(time.perf_counter() - start)

@app.get("/metrics")
def metrics():
    return Response(generate_latest(METRIC_REGISTRY), media_type=CONTENT_TYPE_LATEST)

@app.get("/health")
def health():
    return {"status": "ok", "model_uri": MODEL_URI, **MODEL_INFO}


@app.post("/predict")
def predict(request: PredictRequest):
    # Invalid input never reaches this line: pydantic answers 422 with the reason.
    probabilities = model.predict_proba(request.texts)[:, 1]
    TEXTS.observe(len(request.texts))
    predictions = []
    for probability in probabilities:
        label = int(probability >= 0.5)
        PREDICTIONS.labels(str(label)).inc()
        predictions.append(
            {"label": label, "propaganda_probability": round(float(probability), 4)}
        )

    return {
        "model_uri": MODEL_URI,
        **MODEL_INFO,
        "predictions": predictions,
    }
