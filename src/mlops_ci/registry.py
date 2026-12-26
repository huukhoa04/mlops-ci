"""Model registry: models/wine/<run_id>/{model.joblib,manifest.json} in R2.

models/wine/latest.json is a copy of the last published manifest, for tools that track the latest
model. Servers do not rely on it, because the latest model may not be compatible with them.

Run ids start with a UTC timestamp, so sorting them by name sorts them by age.
"""

import json
from collections.abc import Callable
from pathlib import Path

from mlops_ci.storage import R2, sha256, verify

ARTIFACTS = Path("artifacts")
MODEL = ARTIFACTS / "model.joblib"
MANIFEST = ARTIFACTS / "manifest.json"
PREFIX = "models/wine/"
LATEST = f"{PREFIX}latest.json"


def model_key(run_id: str) -> str:
    return f"{PREFIX}{run_id}/{MODEL.name}"


def publish(manifest: dict) -> None:
    r2 = R2()
    r2.upload(MODEL, manifest["model"]["key"])
    # After the model: it is only visible to servers once its manifest exists.
    r2.upload(MANIFEST, f"{PREFIX}{manifest['run_id']}/{MANIFEST.name}")
    r2.upload(MANIFEST, LATEST)


def _download(r2: R2, manifest: dict) -> None:
    r2.download(manifest["model"]["key"], MODEL)
    verify(MODEL, manifest["model"]["sha256"])
    MANIFEST.write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def fetch_latest() -> tuple[dict, bool]:
    """Sync ARTIFACTS with latest.json. Returns its manifest and whether a download was needed."""
    r2 = R2()
    if LATEST not in r2.list(LATEST):
        raise RuntimeError(f"{LATEST} does not exist yet; run the Train workflow once")
    manifest = json.loads(r2.read(LATEST))
    if MODEL.exists() and MANIFEST.exists():
        local = json.loads(MANIFEST.read_text(encoding="utf-8"))
        if local == manifest and sha256(MODEL) == manifest["model"]["sha256"]:
            return manifest, False
    _download(r2, manifest)
    return manifest, True


def fetch_newest(rejection: Callable[[dict], str | None]) -> dict:
    """Download the newest model that `rejection` returns None for; return its manifest."""
    r2 = R2()
    keys = [k for k in r2.list(PREFIX) if k.endswith(f"/{MANIFEST.name}")]
    for key in sorted(keys, reverse=True):
        manifest = json.loads(r2.read(key))
        if reason := rejection(manifest):
            print(f"skipped {manifest['run_id']}: {reason}")
            continue
        _download(r2, manifest)
        return manifest
    raise RuntimeError(f"no compatible model among {len(keys)} published")
