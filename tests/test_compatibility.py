"""An old server must keep working when newer, incompatible models are published."""

import hashlib
import json

import pytest

from mlops_ci import registry, serve
from mlops_ci.contract import requirements

FEATURES = list(serve.Wine.model_fields)


@pytest.fixture
def published(tmp_path, monkeypatch):
    """An in-memory stand-in for R2; returns a function that publishes a model manifest."""
    store: dict[str, bytes] = {}

    class FakeR2:
        def list(self, prefix):
            return [k for k in store if k.startswith(prefix)]

        def read(self, key):
            return store[key]

        def download(self, key, path):
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(store[key])

        def upload(self, path, key):
            store[key] = path.read_bytes()

    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("MODEL_MAX_RUN_ID", raising=False)
    monkeypatch.setattr(registry, "R2", FakeR2)

    def add(run_id, **overrides):
        key = registry.model_key(run_id)
        requires = requirements(FEATURES) | overrides
        content = f"model {run_id}".encode()
        model = {"key": key, "sha256": hashlib.sha256(content).hexdigest()}
        registry.ARTIFACTS.mkdir(exist_ok=True)
        registry.MODEL.write_bytes(content)
        registry.MANIFEST.write_text(
            json.dumps({"run_id": run_id, "model": model, "requires": requires})
        )
        registry.publish(json.loads(registry.MANIFEST.read_text()))

    return add


def selected() -> str:
    registry.fetch_newest(serve.rejection)
    return json.loads(registry.MANIFEST.read_text())["run_id"]


def test_picks_newest_compatible_model(published):
    published("20260101T000000Z-a")
    published("20260102T000000Z-b", features=FEATURES[:5])  # needing fewer features is fine
    assert selected() == "20260102T000000Z-b"


@pytest.mark.parametrize(
    "needs", [{"contract": 2}, {"features": [*FEATURES, "vintage"]}, {"sklearn": "99.0"}]
)
def test_falls_back_when_newest_is_incompatible(published, needs):
    published("20260101T000000Z-a")
    published("20260102T000000Z-b", **needs)
    assert selected() == "20260101T000000Z-a"


def test_version_cap(published, monkeypatch):
    for run_id in ("20260101T000000Z-a", "20260102T000000Z-b", "20260103T000000Z-c"):
        published(run_id)
    monkeypatch.setenv("MODEL_MAX_RUN_ID", "20260102T000000Z-b")
    assert selected() == "20260102T000000Z-b"


def test_fails_clearly_when_nothing_fits(published):
    published("20260101T000000Z-a", contract=2)
    with pytest.raises(RuntimeError, match="no compatible model"):
        selected()


def test_latest_follows_every_publish(published):
    with pytest.raises(RuntimeError, match="does not exist yet"):
        registry.fetch_latest()

    published("20260101T000000Z-a")
    registry.MODEL.unlink()
    manifest, downloaded = registry.fetch_latest()
    assert (manifest["run_id"], downloaded) == ("20260101T000000Z-a", True)
    assert registry.fetch_latest()[1] is False

    published("20260102T000000Z-b", contract=2)
    registry.MODEL.write_bytes(b"stale")
    assert registry.fetch_latest()[0]["run_id"] == "20260102T000000Z-b"
    assert registry.MODEL.read_bytes() == b"model 20260102T000000Z-b"
    assert selected() == "20260101T000000Z-a"  # servers still pick what they can run
