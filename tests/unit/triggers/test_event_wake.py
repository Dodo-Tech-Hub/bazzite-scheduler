"""Suspend gaps use boot time and wait for a stable wake."""

from datetime import UTC, datetime, timedelta

from bazzite_scheduler.triggers.event_watch import WakeMonitor
from bazzite_scheduler.triggers.probes import ClockPair, sleep_gap

NOW = datetime(2026, 12, 11, tzinfo=UTC)


def test_sleep_gap_ignores_runtime_and_short_gaps() -> None:
    assert sleep_gap(ClockPair(0, 0), ClockPair(5, 14)) == 9
    monitor = WakeMonitor()
    assert not monitor.sample(ClockPair(0, 0), NOW, watch_wake=True)
    assert not monitor.sample(ClockPair(5, 14), NOW, watch_wake=True)
    assert not monitor.ready(NOW, lambda: True)


def test_waits_up_to_ten_seconds_for_network() -> None:
    monitor = WakeMonitor()
    monitor.sample(ClockPair(0, 0), NOW, watch_wake=True)
    assert monitor.sample(ClockPair(5, 35), NOW, watch_wake=True)
    assert not monitor.ready(NOW, lambda: False)
    assert not monitor.ready(NOW + timedelta(seconds=5), lambda: False)
    assert monitor.ready(NOW + timedelta(seconds=10), lambda: False)
    assert not monitor.ready(NOW + timedelta(seconds=11), lambda: True)


def test_second_gap_discards_the_first_wake_and_starts_a_new_wait() -> None:
    monitor = WakeMonitor()
    monitor.sample(ClockPair(0, 0), NOW, watch_wake=True)
    assert monitor.sample(ClockPair(5, 35), NOW, watch_wake=True)
    assert not monitor.ready(NOW, lambda: False)
    later = NOW + timedelta(seconds=35)
    assert monitor.sample(ClockPair(10, 70), later, watch_wake=True)
    assert not monitor.ready(later, lambda: False)
    assert monitor.ready(later + timedelta(seconds=5), lambda: True)
    assert not monitor.ready(later + timedelta(seconds=10), lambda: True)
