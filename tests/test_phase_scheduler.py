
from domain.entities.junction import Junction
from domain.enums.traffic_enums import (
    Direction,
    SignalState,
)
from domain.scheduling.phase_scheduler import PhaseScheduler
from domain.enums.traffic_enums import JunctionMode


def test_scheduler_starts_first_phase():
    junction = Junction("JUNCTION-001")
    scheduler = PhaseScheduler(junction, green_duration=20)

    scheduler.start(now=0)

    assert scheduler.current_stage == "GREEN"
    assert junction.get_signal(Direction.NORTH) == SignalState.GREEN
    assert junction.get_signal(Direction.SOUTH) == SignalState.GREEN
    assert junction.get_signal(Direction.EAST) == SignalState.RED
    assert junction.get_signal(Direction.WEST) == SignalState.RED


def test_scheduler_changes_green_to_yellow():
    junction = Junction("JUNCTION-001")
    scheduler = PhaseScheduler(junction, green_duration=20)

    scheduler.start(now=0)
    scheduler.tick(now=20)

    assert scheduler.current_stage == "YELLOW"
    assert junction.get_signal(Direction.NORTH) == SignalState.YELLOW
    assert junction.get_signal(Direction.SOUTH) == SignalState.YELLOW


def test_scheduler_enters_all_red():
    junction = Junction("JUNCTION-001")
    scheduler = PhaseScheduler(junction, green_duration=20)

    scheduler.start(now=0)
    scheduler.tick(now=20)
    scheduler.tick(now=25)

    assert scheduler.current_stage == "ALL_RED"

    for direction in Direction:
        assert junction.get_signal(direction) == SignalState.ALL_RED


def test_scheduler_activates_next_phase():
    junction = Junction("JUNCTION-001")
    scheduler = PhaseScheduler(junction, green_duration=20)

    scheduler.start(now=0)

    scheduler.tick(now=20)  # GREEN -> YELLOW
    scheduler.tick(now=25)  # YELLOW -> ALL_RED
    scheduler.tick(now=27)  # ALL_RED -> next phase

    assert scheduler.current_stage == "GREEN"

    assert junction.get_signal(Direction.EAST) == SignalState.GREEN
    assert junction.get_signal(Direction.WEST) == SignalState.GREEN

    # Inactive directions are reset to RED.
    assert junction.get_signal(Direction.NORTH) == SignalState.RED
    assert junction.get_signal(Direction.SOUTH) == SignalState.RED




def test_scheduler_does_not_run_in_manual_mode():
    junction = Junction("JUNCTION-001")
    scheduler = PhaseScheduler(junction, green_duration=20)

    scheduler.start(now=0)

    original_signals = junction.signals.copy()

    junction.mode = JunctionMode.MANUAL

    scheduler.tick(now=20)

    assert junction.signals == original_signals
    assert scheduler.current_stage == "GREEN"
