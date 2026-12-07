
from domain.entities.junction import Junction
from domain.enums.traffic_enums import (
    Direction,
    SignalState,
    JunctionMode,
)


def test_junction_initial_state():
    junction = Junction("JUNCTION-001")

    assert junction.junction_id == "JUNCTION-001"
    assert junction.mode == JunctionMode.AUTOMATIC

    for direction in Direction:
        assert junction.get_signal(direction) == SignalState.RED


def test_change_signal():
    junction = Junction("JUNCTION-001")

    junction.set_signal(Direction.NORTH, SignalState.GREEN)

    assert junction.get_signal(Direction.NORTH) == SignalState.GREEN
    assert junction.get_signal(Direction.SOUTH) == SignalState.RED
