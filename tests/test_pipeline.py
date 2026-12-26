"""End-to-end check without R2: make data -> train -> serve."""

import json
import tomllib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from mlops_ci import data, train
from mlops_ci.serve import app

ROOT = Path(__file__).parent.parent
SAMPLE = json.loads((ROOT / "tests/sample.json").read_text())
PARAMS = tomllib.loads((ROOT / "params.toml").read_text())


@pytest.fixture(autouse=True)
def dataset(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    data.make()


def test_train_and_serve():
    manifest = train.train(PARAMS)
    assert manifest["metrics"]["accuracy"] >= PARAMS["min_accuracy"]

    with TestClient(app) as client:
        assert client.get("/health").json()["run_id"] == manifest["run_id"]
        assert client.post("/predict", json=SAMPLE).json()["class"] == 0
        assert client.post("/predict", json={"alcohol": 14}).status_code == 422


def test_training_rejects_data_that_does_not_match_manifest():
    data.CSV.write_text(data.CSV.read_text() + "\n")
    with pytest.raises(ValueError, match="checksum mismatch"):
        train.train(PARAMS)
