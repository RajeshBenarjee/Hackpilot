"""The same contract runs against every StatusRepository (Liskov substitution)."""

from collections.abc import Callable
from dataclasses import replace

import pytest

from hackpilot.arrival.adapters.google_sheet_repository import GoogleSheetRepository
from hackpilot.arrival.adapters.in_memory_repository import InMemoryRepository
from hackpilot.arrival.domain import TeamLeader, TravelStatus
from hackpilot.arrival.ports import LeaderNotFoundError, StatusRepository
from tests.fakes import FIXED_NOW, FakeWorksheet, make_leader

Factory = Callable[[list[TeamLeader]], StatusRepository]


def in_memory(leaders: list[TeamLeader]) -> StatusRepository:
    return InMemoryRepository(leaders)


def google_sheet(leaders: list[TeamLeader]) -> StatusRepository:
    return GoogleSheetRepository(FakeWorksheet.from_leaders(leaders), clock=lambda: FIXED_NOW)


@pytest.fixture(params=[in_memory, google_sheet], ids=["in_memory", "google_sheet"])
def factory(request: pytest.FixtureRequest) -> Factory:
    return request.param  # type: ignore[no-any-return]


@pytest.fixture
def leaders() -> list[TeamLeader]:
    return [
        make_leader("L001"),
        make_leader("L002", status=TravelStatus.CONFIRMED, reached=True, attempts=1),
        make_leader("L003"),
    ]


def test_list_all_preserves_order(factory: Factory, leaders: list[TeamLeader]) -> None:
    assert factory(leaders).list_all() == leaders


def test_get_pending_returns_only_pending(factory: Factory, leaders: list[TeamLeader]) -> None:
    assert [x.row_id for x in factory(leaders).get_pending()] == ["L001", "L003"]


def test_get_returns_the_leader(factory: Factory, leaders: list[TeamLeader]) -> None:
    assert factory(leaders).get("L002") == leaders[1]


def test_get_unknown_raises(factory: Factory, leaders: list[TeamLeader]) -> None:
    with pytest.raises(LeaderNotFoundError):
        factory(leaders).get("NOPE")


def test_update_unknown_raises(factory: Factory, leaders: list[TeamLeader]) -> None:
    with pytest.raises(LeaderNotFoundError):
        factory(leaders).update(make_leader("NOPE"))


def test_update_persists_every_field(factory: Factory, leaders: list[TeamLeader]) -> None:
    repo = factory(leaders)
    changed = replace(
        leaders[0],
        status=TravelStatus.DELAYED,
        reached=True,
        attempts=2,
        eta="10:15",
        delay_minutes=25,
        notes="=SUM(A1) traffic near the station",
        station="Other Station",
        chat_id="123456789",
    )
    repo.update(changed)
    assert repo.get("L001") == changed
    assert repo.list_all()[1:] == leaders[1:]


def test_updated_leader_leaves_pending(factory: Factory, leaders: list[TeamLeader]) -> None:
    repo = factory(leaders)
    repo.update(leaders[0].start_call())
    assert [x.row_id for x in repo.get_pending()] == ["L003"]


def test_empty_repository(factory: Factory) -> None:
    repo = factory([])
    assert repo.list_all() == []
    assert repo.get_pending() == []
