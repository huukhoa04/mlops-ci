"""Prediction API. Uses the model in artifacts/ if present, else the newest compatible one in R2.

Set MODEL_MAX_RUN_ID to ignore models newer than that run (inclusive cap, also a rollback).
"""

import json
import os
from contextlib import asynccontextmanager

import joblib
import pandas as pd
from fastapi import FastAPI
from pydantic import BaseModel

from mlops_ci import registry
from mlops_ci.contract import incompatibility
from mlops_ci.storage import verify

# Contract versions this server code can handle. See contract.py for when they change.
SUPPORTED_CONTRACTS = {1}


class Wine(BaseModel):
    alcohol: float
    malic_acid: float
    ash: float
    alcalinity_of_ash: float
    magnesium: float
    total_phenols: float
    flavanoids: float
    nonflavanoid_phenols: float
    proanthocyanins: float
    color_intensity: float
    hue: float
    od280_od315_of_diluted_wines: float
    proline: float


def rejection(manifest: dict) -> str | None:
    max_run_id = os.getenv("MODEL_MAX_RUN_ID")
    return incompatibility(manifest, SUPPORTED_CONTRACTS, set(Wine.model_fields), max_run_id)


def load_model():
    if not (registry.MODEL.exists() and registry.MANIFEST.exists()):
        registry.fetch_newest(rejection)
    manifest = json.loads(registry.MANIFEST.read_text(encoding="utf-8"))
    if reason := rejection(manifest):
        raise RuntimeError(f"cannot serve model {manifest['run_id']}: {reason}")
    verify(registry.MODEL, manifest["model"]["sha256"])
    return joblib.load(registry.MODEL), manifest


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.model, app.state.manifest = load_model()
    yield


app = FastAPI(title="Wine classifier", lifespan=lifespan)


@app.get("/health")
def health() -> dict:
    manifest = app.state.manifest
    return {"status": "ok", "run_id": manifest["run_id"], "metrics": manifest["metrics"]}


@app.post("/predict")
def predict(wine: Wine) -> dict:
    # Select by the trained feature names so request field order never matters.
    model = app.state.model
    row = pd.DataFrame([wine.model_dump()])[list(model.feature_names_in_)]
    probabilities = model.predict_proba(row)[0]
    return {
        "class": int(model.classes_[probabilities.argmax()]),
        "probabilities": [round(float(p), 4) for p in probabilities],
        "run_id": app.state.manifest["run_id"],
    }
