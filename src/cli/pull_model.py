"""Download a published model into artifacts/, replacing what is there.

  uv run --env-file .env python src/cli/pull_model.py                # the one in latest.json
  uv run --env-file .env python src/cli/pull_model.py --compatible   # newest this API can serve

--compatible honours MODEL_MAX_RUN_ID, like the API itself.
"""

import argparse
import os
from pathlib import Path

from mlops_ci import registry
from mlops_ci.serve import rejection


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--compatible", action="store_true", help="skip models it cannot serve")
    args = parser.parse_args()

    os.chdir(Path(__file__).resolve().parents[2])
    if args.compatible:
        manifest, downloaded = registry.fetch_newest(rejection), True
    else:
        manifest, downloaded = registry.fetch_latest()
    state = "downloaded" if downloaded else "already up to date"
    print(f"{state}: {manifest['run_id']} {manifest['metrics']}")
    if reason := rejection(manifest):
        print(f"warning: this version of the API cannot serve it: {reason}")


if __name__ == "__main__":
    main()
