import socket

import pytest

from hackpilot import __main__ as entry


def test_refuses_to_start_on_a_busy_port(capsys: pytest.CaptureFixture[str]) -> None:
    """A second server on a taken port must not "start" and leave requests going to
    whatever already listens there (that is how a fresh fake server seemed to
    answer ``"new": 0``)."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        port = busy.getsockname()[1]
        assert entry.port_in_use("127.0.0.1", port)
        assert entry.main(["--port", str(port)]) == 1
    assert f"Port {port} is already in use" in capsys.readouterr().err


def test_starts_on_a_free_port(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, int]] = []
    monkeypatch.setattr(entry, "port_in_use", lambda host, port: False)
    monkeypatch.setattr(
        "hackpilot.__main__.uvicorn.run",
        lambda app, host, port, log_config: calls.append((host, port)),
    )
    monkeypatch.setenv("MODE", "fake")
    assert entry.main(["--port", "8010"]) == 0
    assert calls == [("127.0.0.1", 8010)]
