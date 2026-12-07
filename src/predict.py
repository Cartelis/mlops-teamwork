"""Offline prediction with a local model file: python src/predict.py --input examples/propaganda.json"""
import argparse
import json
import os

import joblib

parser = argparse.ArgumentParser()
parser.add_argument("--input", default="/app/examples/propaganda.json")
parser.add_argument("--model", default=os.environ.get("MODEL_PATH", "/app/models/model.pkl"))
args = parser.parse_args()
model = joblib.load(args.model)
with open(args.input) as stream:
    texts = json.load(stream).get("texts")
if not isinstance(texts, list) or not texts or not all(isinstance(t, str) and t.strip() for t in texts):
    parser.error('Input must be {"texts": [nonempty strings]}.')
probabilities = model.predict_proba(texts)[:, 1]
print(json.dumps({"predictions": [{"label": int(p >= 0.5), "propaganda_probability": round(float(p), 4)} for p in probabilities]}))
