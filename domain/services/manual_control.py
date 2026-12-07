
from dataclasses import dataclass
from typing import Optional

from domain.entities.junction import Junction
from domain.enums.traffic_enums import (
    Direction,
    JunctionMode,
    SignalState,
)
from domain.state_machine.traffic_state_machine import (
    TrafficStateMachine,
)


@dataclass
class ManualOverride:
    direction: Direction
    expires_at: float


class ManualControl:
    DEFAULT_OVERRIDE_DURATION = 60.0

    def __init__(self, junction: Junction):
        self.junction = junction
        self.state_machine = TrafficStateMachine()
        self.active_override: Optional[ManualOverride] = None
        self.pending_direction: Optional[Direction] = None
        self.current_stage = "IDLE"
        self.deadline: Optional[float] = None

    @staticmethod
    def enable_manual_mode(junction: Junction) -> None:
        if junction.mode == JunctionMode.FAIL_SAFE:
            raise RuntimeError(
                "Recover the junction before enabling MANUAL mode."
            )
        junction.mode = JunctionMode.MANUAL

    @staticmethod
    def enable_automatic_mode(junction: Junction) -> None:
        if junction.mode == JunctionMode.FAIL_SAFE:
            raise RuntimeError(
                "Recover the junction before enabling AUTOMATIC mode."
            )
        junction.mode = JunctionMode.AUTOMATIC

    @staticmethod
    def enable_fail_safe_mode(junction: Junction) -> None:
        junction.mode = JunctionMode.FAIL_SAFE

    @staticmethod
    def recover_from_fail_safe(junction: Junction) -> None:
        if junction.mode != JunctionMode.FAIL_SAFE:
            raise RuntimeError("Junction is not in FAIL_SAFE mode.")

        if any(
            junction.get_signal(direction) != SignalState.RED
            for direction in Direction
        ):
            raise RuntimeError("All signals must be RED before recovery.")

        junction.mode = JunctionMode.AUTOMATIC

    def request_manual_green(
        self,
        direction: Direction,
        now: float,
        duration: float = DEFAULT_OVERRIDE_DURATION,
    ) -> None:

        if self.junction.mode != JunctionMode.MANUAL:
            raise RuntimeError("Manual requests require MANUAL mode.")

        if not isinstance(direction, Direction):
            raise ValueError("Invalid direction.")

        if duration <= 0:
            raise ValueError("Duration must be positive.")

        if self.current_stage != "IDLE":
            raise RuntimeError("Another manual transition is in progress.")

        if any(
            self.junction.get_signal(item) != SignalState.RED
            for item in Direction
        ):
            raise RuntimeError(
                "All signals must be RED before a manual green request."
            )

        self.pending_direction = direction
        self.current_stage = "CLEARANCE"
        self.deadline = now + TrafficStateMachine.ALL_RED_DURATION
        self.active_override = ManualOverride(
            direction=direction,
            expires_at=now + TrafficStateMachine.ALL_RED_DURATION + duration,
        )

        # RED -> ALL_RED
        self.state_machine.transition(
            self.junction,
            direction,
            SignalState.ALL_RED,
        )

    def tick(self, now: float) -> None:
        if self.junction.mode != JunctionMode.MANUAL:
            return

        if self.current_stage == "IDLE":
            return

        if self.deadline is not None and now < self.deadline:
            return

        if self.current_stage == "CLEARANCE":
            direction = self.pending_direction

            if direction is None:
                raise RuntimeError("No pending manual direction.")

            # ALL_RED -> GREEN
            self.state_machine.transition(
                self.junction,
                direction,
                SignalState.GREEN,
            )

            self.current_stage = "GREEN"
            self.deadline = self.active_override.expires_at
            return

        if self.current_stage == "GREEN":
            direction = self.pending_direction

            self.state_machine.transition(
                self.junction,
                direction,
                SignalState.YELLOW,
            )

            self.current_stage = "YELLOW"
            self.deadline = now + TrafficStateMachine.YELLOW_DURATION
            return

        if self.current_stage == "YELLOW":
            direction = self.pending_direction

            self.state_machine.transition(
                self.junction,
                direction,
                SignalState.ALL_RED,
            )

            self.current_stage = "ALL_RED"
            self.deadline = now + TrafficStateMachine.ALL_RED_DURATION
            return

        if self.current_stage == "ALL_RED":
            direction = self.pending_direction

            self.state_machine.transition(
                self.junction,
                direction,
                SignalState.RED,
            )

            self.active_override = None
            self.pending_direction = None
            self.current_stage = "IDLE"
            self.deadline = None

    def return_to_automatic(self) -> None:
        if self.junction.mode == JunctionMode.FAIL_SAFE:
            raise RuntimeError("Cannot return to automatic from FAIL_SAFE.")

        if self.current_stage != "IDLE":
            raise RuntimeError(
                "Complete the manual signal transition before returning "
                "to automatic mode."
            )

        self.active_override = None
        self.junction.mode = JunctionMode.AUTOMATIC

    def expire_override(self, now: float) -> bool:
        if self.active_override is None:
            return False

        if now < self.active_override.expires_at:
            return False

        if self.current_stage == "GREEN":
            self.tick(now)
            return True

        return False
