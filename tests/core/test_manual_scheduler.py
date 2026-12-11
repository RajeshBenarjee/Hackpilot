from hackpilot.core.manual_scheduler import ManualScheduler


def test_jobs_run_in_time_order_and_may_reschedule() -> None:
    scheduler = ManualScheduler()
    seen: list[tuple[str, float]] = []

    def job(key: str) -> None:
        seen.append((key, scheduler.now))
        if key == "a":
            scheduler.schedule_retry("c", 5, job)

    scheduler.schedule_retry("b", 20, job)
    scheduler.schedule_retry("a", 10, job)
    scheduler.schedule_retry("late", -3, job)
    assert scheduler.advance(16) == 3 and scheduler.pending() == 1
    assert seen == [("late", 0.0), ("a", 10.0), ("c", 15.0)]
    assert scheduler.advance(10) == 1 and scheduler.now == 26
    scheduler.schedule_retry("x", 1, job)
    scheduler.shutdown()
    assert scheduler.advance(5) == 0
