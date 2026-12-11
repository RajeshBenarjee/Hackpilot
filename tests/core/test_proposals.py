from collections.abc import Callable, Iterator, Mapping
from datetime import UTC, datetime
from itertools import count
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr

from hackpilot.core.api_auth import OrganizerVerifier
from hackpilot.core.ports import RepositoryError
from hackpilot.core.proposals import (
    AuditOutcome,
    Proposal,
    ProposalNotFoundError,
    ProposalRepository,
    ProposalService,
    ProposalStateError,
    ProposalStatus,
    UnknownProposalKindError,
)
from hackpilot.core.proposals.api import router
from hackpilot.core.proposals.memory import InMemoryAuditLog, InMemoryProposalRepository
from hackpilot.core.proposals.sheet import SheetAuditLog, SheetProposalRepository
from hackpilot.core.sheets.worksheet import InMemoryWorksheet

NOW = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)


def sheet_repo() -> ProposalRepository:
    return SheetProposalRepository(InMemoryWorksheet())


@pytest.fixture(params=[InMemoryProposalRepository, sheet_repo], ids=["memory", "sheet"])
def repo(request: pytest.FixtureRequest) -> ProposalRepository:
    factory: Callable[[], ProposalRepository] = request.param
    return factory()


def make(pid: str = "PR-1", **kw: Any) -> Proposal:
    fields: dict[str, Any] = {
        "id": pid,
        "kind": "demo.send",
        "title": "Send",
        "summary": "s",
        "payload": {"n": 1, "names": ["a"]},
        "created_at": NOW,
    }
    return Proposal(**(fields | kw))


def test_repository_contract(repo: ProposalRepository) -> None:
    repo.add(make("PR-1"))
    repo.add(make("PR-2", status=ProposalStatus.REJECTED))
    assert repo.get("PR-1") == make("PR-1")
    done = make("PR-1", status=ProposalStatus.EXECUTED, decided_at=NOW, decided_by="o", result="ok")
    repo.update(done)
    assert repo.get("PR-1") == done
    assert [p.id for p in repo.find()] == ["PR-1", "PR-2"]
    assert [p.id for p in repo.find(ProposalStatus.REJECTED)] == ["PR-2"]
    with pytest.raises(ProposalNotFoundError):
        repo.get("nope")
    with pytest.raises(ProposalNotFoundError):
        repo.update(make("nope"))


def test_sheet_repository_rejects_malformed_rows() -> None:
    ws = InMemoryWorksheet([["id", "kind", "created_at"], ["PR-1", "x", "yesterday"]])
    with pytest.raises(RepositoryError, match="Malformed proposal"):
        SheetProposalRepository(ws).find()


def test_sheet_repository_tolerates_non_object_payload() -> None:
    ws = InMemoryWorksheet(
        [["id", "kind", "created_at", "payload"], ["P", "k", NOW.isoformat(), "[1]"]]
    )
    assert SheetProposalRepository(ws).get("P").payload == {}


@pytest.mark.parametrize(
    "log_factory", [InMemoryAuditLog, lambda: SheetAuditLog(InMemoryWorksheet())]
)
def test_audit_logs_keep_entries_in_order(log_factory: Callable[[], Any]) -> None:
    service = ProposalService(InMemoryProposalRepository(), log_factory(), clock=lambda: NOW)
    service.register("demo.send", lambda payload: "sent")
    service.reject(service.propose("demo.send", "A", {}).id, "org", "no")
    service.approve(service.propose("demo.send", "B", {}).id, "org")
    outcomes = [(e.title, e.outcome, e.actor) for e in service.audit_entries()]
    assert outcomes == [("A", AuditOutcome.REJECTED, "org"), ("B", AuditOutcome.EXECUTED, "org")]


def test_sheet_audit_log_rejects_malformed_rows() -> None:
    ws = InMemoryWorksheet([["at", "proposal_id", "outcome"], ["x", "P", "EXECUTED"]])
    with pytest.raises(RepositoryError, match="Malformed audit"):
        SheetAuditLog(ws).entries()


class Rig:
    def __init__(self, auto: bool = False) -> None:
        ids = count(1)
        self.audit = InMemoryAuditLog()
        self.service = ProposalService(
            InMemoryProposalRepository(),
            self.audit,
            auto_approve=auto,
            clock=lambda: NOW,
            new_id=lambda: f"PR-{next(ids)}",
        )
        self.executed: list[Mapping[str, Any]] = []
        self.service.register("demo.send", self.send)
        self.service.register("demo.fail", self.fail)

    def send(self, payload: Mapping[str, Any]) -> str:
        self.executed.append(payload)
        return f"sent {payload['n']}"

    @staticmethod
    def fail(payload: Mapping[str, Any]) -> str:
        raise RuntimeError("smtp down")


def test_proposal_waits_for_approval_then_executes_once() -> None:
    rig = Rig()
    p = rig.service.propose("demo.send", "Send 3", {"n": 3}, summary="three messages")
    assert (p.status, rig.executed) == (ProposalStatus.PENDING, [])
    done = rig.service.approve(p.id, "organizer")
    assert (done.status, done.result, done.decided_by) == (
        ProposalStatus.EXECUTED,
        "sent 3",
        "organizer",
    )
    assert rig.executed == [{"n": 3}]
    with pytest.raises(ProposalStateError):
        rig.service.approve(p.id, "organizer")
    with pytest.raises(ProposalStateError):
        rig.service.reject(p.id, "organizer")
    assert rig.executed == [{"n": 3}]
    assert [e.outcome for e in rig.audit.entries()] == [AuditOutcome.EXECUTED]
    assert rig.service.get(p.id) == done
    assert rig.service.kinds() == ["demo.fail", "demo.send"]
    assert rig.service.auto_approve is False


def test_auto_approve_executes_immediately_as_auto() -> None:
    rig = Rig(auto=True)
    p = rig.service.propose("demo.send", "Send", {"n": 1})
    assert (p.status, p.decided_by) == (ProposalStatus.EXECUTED, "auto")
    assert rig.audit.entries()[0].actor == "auto"


def test_failed_execution_is_recorded_not_raised() -> None:
    rig = Rig()
    p = rig.service.approve(rig.service.propose("demo.fail", "Fail", {}).id, "org")
    assert (p.status, p.error) == (ProposalStatus.FAILED, "smtp down")
    entry = rig.audit.entries()[0]
    assert (entry.outcome, entry.detail) == (AuditOutcome.FAILED, "smtp down")


def test_unknown_kind_and_non_json_payload_are_refused() -> None:
    rig = Rig()
    with pytest.raises(UnknownProposalKindError):
        rig.service.propose("demo.nope", "x", {})
    with pytest.raises(TypeError):
        rig.service.propose("demo.send", "x", {"when": NOW})
    assert rig.service.find() == []


def test_approving_a_kind_whose_executor_disappeared_is_refused() -> None:
    repo = InMemoryProposalRepository()
    repo.add(make("PR-9", kind="gone.kind"))
    service = ProposalService(repo, InMemoryAuditLog())
    with pytest.raises(UnknownProposalKindError):
        service.approve("PR-9", "org")


def make_client(rig: Rig, key: str | None = None, allow: bool = True) -> TestClient:
    app = FastAPI()
    app.state.proposals = rig.service
    app.state.organizer_verifier = OrganizerVerifier(
        SecretStr(key) if key else None, allow_without_key=allow
    )
    app.include_router(router)
    return TestClient(app)


@pytest.fixture
def api() -> Iterator[tuple[Rig, TestClient]]:
    rig = Rig()
    with make_client(rig) as client:
        yield rig, client


def test_api_lists_approves_and_rejects(api: tuple[Rig, TestClient]) -> None:
    rig, client = api
    a = rig.service.propose("demo.send", "A", {"n": 1})
    b = rig.service.propose("demo.send", "B", {"n": 2})
    assert [p["id"] for p in client.get("/proposals", params={"status": "PENDING"}).json()] == [
        a.id,
        b.id,
    ]
    approved = client.post(f"/proposals/{a.id}/approve", json={"by": "Priya"}).json()
    assert (approved["status"], approved["result"]) == ("EXECUTED", "sent 1")
    rejected = client.post(f"/proposals/{b.id}/reject", json={"by": "Priya", "reason": "later"})
    assert rejected.json()["status"] == "REJECTED"
    assert client.get(f"/proposals/{b.id}").json()["result"] == "later"
    assert client.post(f"/proposals/{a.id}/approve", json={"by": "x"}).status_code == 409
    assert client.get("/proposals/nope").status_code == 404
    assert client.post("/proposals/x/approve", json={"by": ""}).status_code == 422
    assert [e["outcome"] for e in client.get("/audit-log").json()] == ["EXECUTED", "REJECTED"]


def test_api_requires_the_organizer_key_when_set() -> None:
    rig = Rig()
    with make_client(rig, key="organizer-key-1") as client:
        assert client.get("/proposals").status_code == 401
        assert client.get("/proposals", headers={"X-Organizer-Key": "wrong"}).status_code == 401
        assert (
            client.get("/proposals", headers={"X-Organizer-Key": "organizer-key-1"}).status_code
            == 200
        )
        bearer = {"Authorization": "Bearer organizer-key-1"}
        assert client.get("/proposals", headers=bearer).status_code == 200


def test_live_mode_without_a_key_fails_closed() -> None:
    with make_client(Rig(), key=None, allow=False) as client:
        assert client.get("/proposals").status_code == 401
