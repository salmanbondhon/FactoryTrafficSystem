
import pytest

from domain.entities.junction import Junction
from domain.enums.traffic_enums import Direction, SignalState
from domain.state_machine.traffic_state_machine import TrafficStateMachine


def test_valid_green_to_yellow_transition():
    junction = Junction("JUNCTION-001")

    TrafficStateMachine.transition(
        junction,
        Direction.NORTH,
        SignalState.GREEN,
    )

    TrafficStateMachine.transition(
        junction,
        Direction.NORTH,
        SignalState.YELLOW,
    )

    assert junction.get_signal(Direction.NORTH) == SignalState.YELLOW


def test_invalid_green_to_red_transition():
    junction = Junction("JUNCTION-001")

    TrafficStateMachine.transition(
        junction,
        Direction.NORTH,
        SignalState.GREEN,
    )

    with pytest.raises(ValueError):
        TrafficStateMachine.transition(
            junction,
            Direction.NORTH,
            SignalState.RED,
        )


def test_yellow_to_all_red_transition():
    junction = Junction("JUNCTION-001")

    TrafficStateMachine.transition(
        junction,
        Direction.NORTH,
        SignalState.GREEN,
    )

    TrafficStateMachine.transition(
        junction,
        Direction.NORTH,
        SignalState.YELLOW,
    )

    TrafficStateMachine.transition(
        junction,
        Direction.NORTH,
        SignalState.ALL_RED,
    )

    assert junction.get_signal(Direction.NORTH) == SignalState.ALL_RED






def test_conflicting_directions_cannot_be_green():
    junction = Junction("JUNCTION-001")

    TrafficStateMachine.transition(
        junction,
        Direction.NORTH,
        SignalState.GREEN,
    )

    with pytest.raises(ValueError):
        TrafficStateMachine.transition(
            junction,
            Direction.EAST,
            SignalState.GREEN,
        )

    assert junction.get_signal(Direction.NORTH) == SignalState.GREEN
    assert junction.get_signal(Direction.EAST) == SignalState.RED


def test_opposite_directions_can_be_green_together():
    junction = Junction("JUNCTION-001")

    TrafficStateMachine.transition(
        junction,
        Direction.NORTH,
        SignalState.GREEN,
    )

    TrafficStateMachine.transition(
        junction,
        Direction.SOUTH,
        SignalState.GREEN,
    )

    assert junction.get_signal(Direction.NORTH) == SignalState.GREEN
    assert junction.get_signal(Direction.SOUTH) == SignalState.GREEN



def test_transition_many_rolls_back_on_failure():
    junction = Junction("JUNCTION-001")

    original_signals = junction.signals.copy()

    with pytest.raises(ValueError):
        TrafficStateMachine.transition_many(
            junction,
            {
                Direction.NORTH: SignalState.GREEN,
                Direction.EAST: SignalState.GREEN,
            },
        )

    assert junction.signals == original_signals
