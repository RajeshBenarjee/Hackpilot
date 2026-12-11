import pytest

from hackpilot.core.config import CoreSettings, Mode
from hackpilot.core.safety import refuse_in_live


def test_live_mode_refuses_with_the_way_out() -> None:
    live = CoreSettings(_env_file=None, mode=Mode.LIVE)  # type: ignore[call-arg]
    with pytest.raises(SystemExit, match="set MODE=fake"):
        refuse_in_live("python -m hackpilot.seed", live)
    refuse_in_live("python -m hackpilot.seed", CoreSettings(_env_file=None))  # type: ignore[call-arg]


@pytest.mark.parametrize(
    ("module", "argv"),
    [("hackpilot.seed", ["--reset"]), ("hackpilot.demo", [])],
)
def test_seed_and_demo_refuse_when_the_environment_says_live(
    monkeypatch: pytest.MonkeyPatch, module: str, argv: list[str]
) -> None:
    import importlib

    monkeypatch.setenv("MODE", "live")
    main = importlib.import_module(module).main
    with pytest.raises(SystemExit, match="does not run while MODE=live"):
        main(argv)


def test_arrival_data_generator_refuses_when_live(monkeypatch: pytest.MonkeyPatch) -> None:
    from hackpilot.arrival.data_gen import generate

    monkeypatch.setenv("MODE", "live")
    with pytest.raises(SystemExit, match="does not run while MODE=live"):
        generate.main()
