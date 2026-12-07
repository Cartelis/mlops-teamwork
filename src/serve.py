"""Inference API: loads the @champion model from the MLflow registry once at startup.

If the model cannot be loaded the process exits (fail fast), so the pod never becomes
ready and Kubernetes keeps sending traffic to the old pods.
"""
import os
from typing import Annotated

import mlflow
from fastapi import FastAPI
from pydantic import BaseModel, Field, StringConstraints

from common import connect_tracking

connect_tracking()

MODEL_URI = os.environ.get("MODEL_URI", "models:/propaganda-classifier@champion")
MAX_TEXTS = 64      # one request = at most one page of moderator work
MAX_CHARS = 2000    # PTC sentences: p95 ≈ 47 words, longest ≈ 130 words

model = mlflow.sklearn.load_model(MODEL_URI)
app = FastAPI(title="Propaganda detection API")

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_CHARS)]


class PredictRequest(BaseModel):
    texts: list[Text] = Field(min_length=1, max_length=MAX_TEXTS)


@app.get("/health")
def health():
    return {"status": "ok", "model_uri": MODEL_URI}


@app.post("/predict")
def predict(request: PredictRequest):
    # Invalid input never reaches this line: pydantic answers 422 with the reason.
    probabilities = model.predict_proba(request.texts)[:, 1]
    return {
        "model_uri": MODEL_URI,
        "predictions": [
            {"label": int(p >= 0.5), "propaganda_probability": round(float(p), 4)}
            for p in probabilities
        ],
    }
