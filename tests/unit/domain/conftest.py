from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from hackpilot.arrival.domain import EscalationPolicy, TeamLeader, TravelMode

IST = ZoneInfo("Asia/Kolkata")


@pytest.fixture
def policy() -> EscalationPolicy:
    return EscalationPolicy(max_attempts=2, delay_threshold_min=30)


@pytest.fixture
def leader() -> TeamLeader:
    return TeamLeader(
        row_id="2",
        name="Test Leader",
        phone="9000000001",
        group_name="Group A",
        mode=TravelMode.TRAIN,
        station="Test Junction",
        expected_arrival=datetime(2026, 12, 20, 9, 30, tzinfo=IST),
        coordinator="Coordinator One",
    )
