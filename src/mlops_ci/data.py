"""Dataset versioning: the CSV lives in R2, its manifest lives in git.

make: build the CSV and data/manifest.json locally
push: upload the current CSV to R2 and refresh the manifest
pull: download the CSV named by the manifest and verify its checksum
"""

import argparse
import json
from pathlib import Path

import pandas as pd
from sklearn.datasets import load_wine

from mlops_ci.storage import R2, sha256, verify

CSV = Path("data/wine.csv")
MANIFEST = Path("data/manifest.json")
TARGET = "target"


def load() -> pd.DataFrame:
    """The wine dataset bundled with scikit-learn (178 rows, 13 features, 3 classes)."""
    df = load_wine(as_frame=True).frame
    return df.rename(columns=lambda c: c.replace("/", "_"))


def save(df: pd.DataFrame) -> None:
    CSV.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(CSV, index=False, lineterminator="\n")


def make() -> None:
    save(load())
    write_manifest(describe())


def describe() -> dict:
    """Build the manifest for the current CSV."""
    df = pd.read_csv(CSV)
    digest = sha256(CSV)
    return {
        "name": "wine",
        "key": f"datasets/wine/{digest}.csv",  # content-addressed, so versions never collide
        "sha256": digest,
        "rows": len(df),
        "features": [c for c in df.columns if c != TARGET],
        "target": TARGET,
    }


def read_manifest() -> dict:
    return json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else {}


def write_manifest(manifest: dict) -> None:
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {MANIFEST} ({manifest['sha256'][:12]}, {manifest['rows']} rows)")


def push() -> dict:
    r2 = R2()
    if not CSV.exists():
        save(load())
    manifest = describe()
    # Upload first, so the manifest never names a file that is not in R2.
    r2.upload(CSV, manifest["key"])
    write_manifest(manifest)
    return manifest


def pull() -> None:
    manifest = read_manifest()
    R2().download(manifest["key"], CSV)
    verify(CSV, manifest["sha256"])


if __name__ == "__main__":
    commands = {"make": make, "push": push, "pull": pull}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=commands)
    commands[parser.parse_args().command]()
