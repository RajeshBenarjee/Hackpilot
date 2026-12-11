"""Generate data/leaders.csv: Data Designer create -> export -> verify.

    uv run --group datagen python -m hackpilot.arrival.data_gen.generate

Needs the ``datagen`` dependency group (Data Designer). No API key needed:
the config uses sampler columns only.
"""

import shutil
import subprocess
import sys
from pathlib import Path

from hackpilot.arrival.data_gen import verify
from hackpilot.arrival.data_gen.export import build_sheet_rows, write_sheet_csv
from hackpilot.core.paths import PROJECT_ROOT
from hackpilot.core.safety import refuse_in_live

CONFIG_PATH = Path(__file__).resolve().parent / "team_leaders.py"
ARTIFACT_DIR = PROJECT_ROOT / "artifacts" / "create"
DATASET_NAME = "team_leaders"


def _data_designer_cli() -> str:
    exe_dir = Path(sys.executable).parent
    for name in ("data-designer.exe", "data-designer"):
        if (exe_dir / name).exists():
            return str(exe_dir / name)
    found = shutil.which("data-designer")
    if found is None:
        raise SystemExit("data-designer CLI not found; run: uv sync --group datagen")
    return found


def main() -> int:
    refuse_in_live("python -m hackpilot.arrival.data_gen.generate")
    import pandas as pd  # datagen-only dependency

    _, seed_rows = verify.read_csv(verify.DEFAULT_SEED)
    if not seed_rows:
        raise SystemExit(f"No rows in {verify.DEFAULT_SEED}")

    if ARTIFACT_DIR.exists():
        shutil.rmtree(ARTIFACT_DIR)
    subprocess.run(
        [
            _data_designer_cli(),
            "create",
            str(CONFIG_PATH),
            "--num-records",
            str(len(seed_rows)),
            "--dataset-name",
            DATASET_NAME,
            "--artifact-path",
            str(ARTIFACT_DIR),
        ],
        check=True,
        cwd=PROJECT_ROOT,
    )

    # Only the main dataset; dropped helper columns live in a sibling folder.
    dataset_files = sorted(ARTIFACT_DIR.rglob("parquet-files/*.parquet"))
    if not dataset_files:
        raise SystemExit(f"No parquet output under {ARTIFACT_DIR}")
    frame = pd.concat([pd.read_parquet(p) for p in dataset_files], ignore_index=True)
    records = [{str(k): v for k, v in rec.items()} for rec in frame.to_dict("records")]

    write_sheet_csv(build_sheet_rows(records), verify.DEFAULT_OUTPUT)
    print(f"Wrote {verify.DEFAULT_OUTPUT}")
    return verify.main([])


if __name__ == "__main__":
    sys.exit(main())
