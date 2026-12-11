# /// script
# dependencies = [
#   "data-designer",
# ]
# ///
"""Data Designer config: fake team-leader rows for the travel-status Sheet.

Sampler columns only (no LLM). Each row of ``data/group_numbers.csv`` is used
exactly once, in order (ORDERED seed sampling); run ``create`` with
``--num-records`` equal to the seed's row count (``scripts/generate_leaders.py``
does this for you).

Run from the project root:
    data-designer validate src/hackpilot/arrival/data_gen/team_leaders.py
"""

import shutil
import tempfile
from pathlib import Path

import data_designer.config as dd

PROJECT_ROOT = Path(__file__).resolve().parents[4]
SEED_PATH = PROJECT_ROOT / "data" / "group_numbers.csv"

# Event arrival window, IST (end is exclusive).
EVENT_WINDOW_START = "2026-12-20 05:00"
EVENT_WINDOW_END = "2026-12-20 14:00"

TRAIN_STATIONS = [
    "Secunderabad Junction",
    "Hyderabad Deccan (Nampally)",
    "Kacheguda",
    "Lingampalli",
    "Vijayawada Junction",
    "Visakhapatnam Junction",
    "Tirupati",
    "Chennai Central",
    "KSR Bengaluru City",
    "Mumbai CSMT",
    "New Delhi",
    "Howrah Junction",
]
BUS_STANDS = [
    "MGBS Hyderabad",
    "Jubilee Bus Station, Secunderabad",
    "Pandit Nehru Bus Station, Vijayawada",
    "Dwaraka Bus Station, Visakhapatnam",
    "Tirupati Central Bus Station",
    "CMBT Koyambedu, Chennai",
    "Kempegowda Bus Station (Majestic), Bengaluru",
    "Swargate Bus Stand, Pune",
    "Kashmere Gate ISBT, Delhi",
]
COORDINATORS = {
    "train": ["Ravi Kumar", "Priya Sharma"],
    "bus": ["Suresh Reddy", "Anitha Rao"],
}


def _readable_seed_path() -> Path:
    """Return a path Data Designer can read.

    Data Designer 1.2.0 embeds the seed path in a DuckDB query without escaping
    quotes, so a path containing an apostrophe (e.g. ``C:\\Benarjee's Documents``)
    fails. In that case, copy the seed byte-for-byte to the temp directory.
    """
    if "'" not in str(SEED_PATH):
        return SEED_PATH
    staged = Path(tempfile.gettempdir()) / "hackpilot_seed" / SEED_PATH.name
    if "'" in str(staged):
        raise RuntimeError(f"No apostrophe-free location for the seed file: {staged}")
    staged.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(SEED_PATH, staged)
    return staged


def load_config_builder() -> dd.DataDesignerConfigBuilder:
    config_builder = dd.DataDesignerConfigBuilder()

    # Seed columns (phone, group_name) are registered automatically.
    config_builder.with_seed_dataset(
        dd.LocalFileSeedSource(path=str(_readable_seed_path())),
        sampling_strategy=dd.SamplingStrategy.ORDERED,
    )

    config_builder.add_column(
        dd.SamplerColumnConfig(
            name="leader",
            sampler_type="person_from_faker",
            params=dd.PersonFromFakerSamplerParams(locale="en_IN", age_range=[22, 60]),
            drop=True,  # helper: only used to derive leader_name
        )
    )
    config_builder.add_column(
        dd.ExpressionColumnConfig(
            name="leader_name",
            expr="{{ leader.first_name }} {{ leader.last_name }}",
            dtype="str",
        )
    )
    config_builder.add_column(
        dd.SamplerColumnConfig(
            name="mode",
            sampler_type="category",
            params=dd.CategorySamplerParams(values=["train", "bus"], weights=[0.6, 0.4]),
        )
    )
    config_builder.add_column(
        dd.SamplerColumnConfig(
            name="station",
            sampler_type="subcategory",
            params=dd.SubcategorySamplerParams(
                category="mode", values={"train": TRAIN_STATIONS, "bus": BUS_STANDS}
            ),
        )
    )
    config_builder.add_column(
        dd.SamplerColumnConfig(
            name="expected_arrival",
            sampler_type="datetime",
            params=dd.DatetimeSamplerParams(
                start=EVENT_WINDOW_START, end=EVENT_WINDOW_END, unit="m"
            ),
            convert_to="%Y-%m-%d %H:%M",
        )
    )
    config_builder.add_column(
        dd.SamplerColumnConfig(
            name="coordinator",
            sampler_type="subcategory",
            params=dd.SubcategorySamplerParams(category="mode", values=COORDINATORS),
        )
    )
    config_builder.add_column(
        dd.SamplerColumnConfig(
            name="status",
            sampler_type="category",
            params=dd.CategorySamplerParams(values=["PENDING"]),
        )
    )
    config_builder.add_column(
        dd.SamplerColumnConfig(
            name="reached",
            sampler_type="category",
            params=dd.CategorySamplerParams(values=["no"]),
        )
    )
    config_builder.add_column(
        dd.SamplerColumnConfig(
            name="attempts",
            sampler_type="category",
            params=dd.CategorySamplerParams(values=[0]),
        )
    )

    return config_builder
