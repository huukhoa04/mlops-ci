"""Publish a dataset version: validate it, upload it to R2, update data/manifest.json.

Pushing the updated manifest to main is what starts the Train workflow.

  uv run --env-file .env python src/cli/push_dataset.py                    # push data/wine.csv
  uv run --env-file .env python src/cli/push_dataset.py --csv new.csv      # push another file
  uv run --env-file .env python src/cli/push_dataset.py --variant 7 --git-push
                                           # make a new test version, upload, commit and push
"""

import argparse
import json
import os
import subprocess
from pathlib import Path

import pandas as pd

from mlops_ci import data
from mlops_ci.storage import sha256

ROOT = Path(__file__).resolve().parents[2]


def validate(df: pd.DataFrame) -> None:
    if data.TARGET not in df.columns:
        raise SystemExit(f"dataset has no '{data.TARGET}' column")
    if df.isna().any().any():
        raise SystemExit("dataset has missing values")
    if text := list(df.select_dtypes(exclude="number").columns):
        raise SystemExit(f"non-numeric columns: {text}")
    if df[data.TARGET].nunique() < 2:
        raise SystemExit("dataset needs at least two classes")


def protect_local_edits() -> None:
    """Refuse to replace a data/wine.csv whose content was never recorded in the manifest."""
    if data.CSV.exists() and sha256(data.CSV) != data.read_manifest().get("sha256"):
        raise SystemExit(f"{data.CSV} has unpublished changes; push or move it first")


def git(*args: str) -> None:
    subprocess.run(["git", *args], check=True)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--csv", type=Path, help="CSV to publish (default: data/wine.csv)")
    source.add_argument(
        "--variant",
        type=int,
        metavar="SEED",
        help="publish a random 90%% of the wine dataset; each seed is a new version",
    )
    parser.add_argument("--commit", action="store_true", help="commit the manifest")
    parser.add_argument("--git-push", action="store_true", help="commit, then git push")
    args = parser.parse_args()

    csv = args.csv.resolve() if args.csv else None
    os.chdir(ROOT)
    if csv == data.CSV.resolve():
        csv = None

    replacement = None
    if csv:
        replacement = pd.read_csv(csv)
    elif args.variant is not None:
        replacement = data.load().sample(frac=0.9, random_state=args.variant)
    elif not data.CSV.exists():
        replacement = data.load()

    validate(pd.read_csv(data.CSV) if replacement is None else replacement)
    if replacement is not None:
        protect_local_edits()
        data.save(replacement)

    before = data.read_manifest()
    manifest = data.push()
    old, new = before.get("features", []), manifest["features"]
    if set(old) != set(new):
        print(f"features changed: added {sorted(set(new) - set(old))}, ", end="")
        print(f"removed {sorted(set(old) - set(new))}")
        print("servers that do not know an added feature will keep using an older model")

    if args.commit or args.git_push:
        path = data.MANIFEST.as_posix()
        status = ["git", "status", "--porcelain", "--", path]
        if subprocess.run(status, check=True, capture_output=True).stdout:
            git("add", "--", path)
            git("commit", "-m", f"data: wine {manifest['sha256'][:12]}", "--", path)
        else:
            print("manifest unchanged, nothing to commit")
    if args.git_push:
        git("push")


if __name__ == "__main__":
    try:
        main()
    except json.JSONDecodeError as error:
        raise SystemExit(f"{data.MANIFEST} is not valid JSON: {error}") from error
