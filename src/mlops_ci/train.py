"""Train, evaluate and gate a model; with --publish, store it in R2."""

import argparse
import json
import os
import tomllib
from datetime import UTC, datetime
from pathlib import Path

import joblib
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from mlops_ci import data, registry
from mlops_ci.contract import requirements
from mlops_ci.storage import sha256, verify


def train(params: dict) -> dict:
    """Write model.joblib and manifest.json to artifacts/ and return the manifest."""
    dataset = data.read_manifest()
    verify(data.CSV, dataset["sha256"])
    df = pd.read_csv(data.CSV)

    x_train, x_test, y_train, y_test = train_test_split(
        df[dataset["features"]],
        df[dataset["target"]],
        test_size=params["test_size"],
        random_state=params["seed"],
        stratify=df[dataset["target"]],
    )
    model = make_pipeline(
        StandardScaler(), LogisticRegression(alpha=params["alpha"], max_iter=params["max_iter"])
    )
    model.fit(x_train, y_train)
    predicted = model.predict(x_test)

    registry.ARTIFACTS.mkdir(exist_ok=True)
    joblib.dump(model, registry.MODEL)

    now = datetime.now(UTC)
    git_sha = os.getenv("GITHUB_SHA", "local")
    run_id = f"{now:%Y%m%dT%H%M%SZ}-{git_sha[:7]}"
    manifest = {
        "run_id": run_id,
        "created_at": now.isoformat(timespec="seconds"),
        "git_sha": git_sha,
        "params": params,
        "metrics": {
            "accuracy": round(accuracy_score(y_test, predicted), 4),
            "f1_macro": round(f1_score(y_test, predicted, average="macro"), 4),
        },
        "data": {k: dataset[k] for k in ("key", "sha256", "rows")},
        "model": {"key": registry.model_key(run_id), "sha256": sha256(registry.MODEL)},
        "requires": requirements(dataset["features"]),
    }
    registry.MANIFEST.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", action="store_true", help="upload the model to R2")
    args = parser.parse_args()

    params = tomllib.loads(Path("params.toml").read_text(encoding="utf-8"))
    manifest = train(params)
    print(json.dumps(manifest, indent=2))

    if manifest["metrics"]["accuracy"] < params["min_accuracy"]:
        raise SystemExit(f"quality gate failed: accuracy is below {params['min_accuracy']}")
    if args.publish:
        registry.publish(manifest)


if __name__ == "__main__":
    main()
