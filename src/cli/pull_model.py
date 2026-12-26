"""Download the latest published model into artifacts/, replacing what is there.

Reads models/wine/latest.json in R2 and does nothing if that model is already here.

  uv run --env-file .env python src/cli/pull_model.py
"""

import os
from pathlib import Path

from mlops_ci import registry
from mlops_ci.serve import rejection

if __name__ == "__main__":
    os.chdir(Path(__file__).resolve().parents[2])
    manifest, downloaded = registry.fetch_latest()
    state = "downloaded" if downloaded else "already up to date"
    print(f"{state}: {manifest['run_id']} {manifest['metrics']}")
    if reason := rejection(manifest):
        print(f"warning: this version of the API cannot serve it: {reason}")
