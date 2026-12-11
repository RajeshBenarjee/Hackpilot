from hackpilot.arrival.adapters.sheet_schema import SHEET_COLUMNS
from hackpilot.arrival.domain import TravelMode, TravelStatus
from hackpilot.core.sheets.leaders_tab import INITIAL_VALUES, LEADERS_COLUMNS, TRAVEL_MODES


def test_arrival_sheet_layout_matches_the_shared_contract() -> None:
    assert SHEET_COLUMNS == LEADERS_COLUMNS


def test_contract_values_are_ones_arrival_understands() -> None:
    assert set(TRAVEL_MODES) == {m.value for m in TravelMode}
    assert TravelStatus(INITIAL_VALUES["status"]) is TravelStatus.PENDING
