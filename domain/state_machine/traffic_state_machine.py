
from domain.enums.traffic_enums import (
    Direction,
    SignalState,
)
from domain.entities.junction import Junction
from domain.safety.conflict_matrix import ConflictMatrix


class TrafficStateMachine:

    YELLOW_DURATION = 5
    ALL_RED_DURATION = 2

    MOVEMENT_GROUPS = [
        {Direction.NORTH, Direction.SOUTH},
        {Direction.EAST, Direction.WEST},
    ]

    @staticmethod
    def validate_transition(
        current_state: SignalState,
        next_state: SignalState,
    ) -> bool:

        allowed_transitions = {
    SignalState.RED: [
        SignalState.GREEN,
        SignalState.ALL_RED,
    ],
    SignalState.GREEN: [SignalState.YELLOW],
    SignalState.YELLOW: [SignalState.ALL_RED],
    SignalState.ALL_RED: [
        SignalState.RED,
        SignalState.GREEN,
    ],
}

        return next_state in allowed_transitions[current_state]

    @classmethod
    def validate_junction_safety(cls, junction):
        green_directions = [
            direction
        for direction in Direction
        if junction.get_signal(direction) == SignalState.GREEN
    ]

        for index, direction_a in enumerate(green_directions):
            for direction_b in green_directions[index + 1:]:
                if not ConflictMatrix.can_run_together(
                direction_a,
                direction_b,
            ):
                 return False

        return True

    @classmethod
    def transition(
        cls,
        junction: Junction,
        direction: Direction,
        next_state: SignalState,
    ) -> None:

        current_state = junction.get_signal(direction)

        if not cls.validate_transition(current_state, next_state):
            raise ValueError(
                f"Invalid transition: {current_state} -> {next_state}"
            )

        previous_state = current_state

        junction.set_signal(direction, next_state)

        if not cls.validate_junction_safety(junction):
            junction.set_signal(direction, previous_state)

            raise ValueError(
                "Safety violation: conflicting directions cannot be GREEN simultaneously."
            )

     
    @classmethod
    def transition_many(cls, junction, transitions):
        """
         Apply multiple signal transitions atomically.

        If any transition fails, restore all original signal states.
        """

        original_signals = junction.signals.copy()

        try:
            for direction, next_state in transitions.items():
                cls.transition(junction, direction, next_state)

        except Exception:
            junction.signals.clear()
            junction.signals.update(original_signals)
            raise
   
