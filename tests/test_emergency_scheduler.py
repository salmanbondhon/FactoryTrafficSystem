






from domain.entities.junction import Junction
from domain.enums.traffic_enums import Direction, SignalState
from domain.scheduling.phase_scheduler import PhaseScheduler


def test_normal_phase_resumes_after_emergency():
    junction = Junction("JUNCTION-001")
    scheduler = PhaseScheduler(junction, green_duration=20)

    scheduler.start(now=0)

    scheduler.request_emergency(
        "AMBULANCE-001",
        Direction.NORTH,
        5,
    )

    scheduler.tick(now=20)
    scheduler.tick(now=25)
    scheduler.tick(now=27)

    scheduler.tick(now=47)
    scheduler.tick(now=52)
    scheduler.tick(now=54)

    assert scheduler.active_emergency is None
    assert scheduler.current_stage == "GREEN"

    # The next normal phase should be EAST/WEST.
    assert junction.get_signal(Direction.EAST) == SignalState.GREEN
    assert junction.get_signal(Direction.WEST) == SignalState.GREEN

    assert junction.get_signal(Direction.NORTH) == SignalState.RED
    assert junction.get_signal(Direction.SOUTH) == SignalState.RED
