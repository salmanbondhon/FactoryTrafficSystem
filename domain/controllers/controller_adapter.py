
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, Optional
from uuid import uuid4

from domain.enums.traffic_enums import Direction, SignalState


@dataclass
class ControllerResponse:
    command_id: str
    status: str
    message: str
    acknowledged_at: Optional[datetime] = None


@dataclass
class ControllerAdapter:
    """
    Simulates communication with a factory PLC/signal controller.

    Tracks desired and actual states separately.
    Does not bypass the domain safety state machine.
    """

    online: bool = True
    auto_acknowledge: bool = True
    acknowledgement_delay: float = 0.0

    desired_states: Dict[Direction, SignalState] = field(default_factory=dict)
    actual_states: Dict[Direction, SignalState] = field(default_factory=dict)
    pending_commands: Dict[str, dict] = field(default_factory=dict)
    command_history: list = field(default_factory=list)

    def __post_init__(self):
        if self.acknowledgement_delay < 0:
            raise ValueError("Acknowledgement delay cannot be negative.")

        for direction in Direction:
            self.desired_states.setdefault(direction, SignalState.RED)
            self.actual_states.setdefault(direction, SignalState.RED)

    def set_online(self, online: bool) -> None:
        """Update simulated controller connection status."""
        self.online = online

    def send_command(
        self,
        direction: Direction,
        desired_state: SignalState,
        command_id: Optional[str] = None,
    ) -> ControllerResponse:

        if not isinstance(direction, Direction):
            raise ValueError("Invalid direction.")

        if not isinstance(desired_state, SignalState):
            raise ValueError("Invalid signal state.")

        command_id = command_id or str(uuid4())

        if command_id in self.pending_commands:
            raise ValueError("Command is already pending.")

        self.desired_states[direction] = desired_state

        if not self.online:
            return self._record_response(
                command_id,
                "OFFLINE",
                "Controller is offline.",
            )

        self.pending_commands[command_id] = {
            "command_id": command_id,
            "direction": direction,
            "desired_state": desired_state,
            "created_at": datetime.now(timezone.utc),
        }

        if not self.auto_acknowledge or self.acknowledgement_delay > 0:
            return self._record_response(
                command_id,
                "PENDING",
                "Waiting for controller acknowledgement.",
            )

        return self.acknowledge(command_id)

    def acknowledge(
        self,
        command_id: str,
        accepted: bool = True,
        message: str = "",
    ) -> ControllerResponse:

        command = self.pending_commands.get(command_id)

        if command is None:
            raise ValueError("Unknown or completed command.")

        if not self.online:
            return self._record_response(
                command_id,
                "OFFLINE",
                "Controller is offline.",
            )

        if accepted:
            direction = command["direction"]
            self.actual_states[direction] = command["desired_state"]

            self.pending_commands.pop(command_id)

            return self._record_response(
                command_id,
                "ACK",
                message or "Controller acknowledged the command.",
            )

        self.pending_commands.pop(command_id)

        return self._record_response(
            command_id,
            "NACK",
            message or "Controller rejected the command.",
        )

    def check_timeout(self, command_id: str) -> ControllerResponse:
        command = self.pending_commands.pop(command_id, None)

        if command is None:
            raise ValueError("Unknown or completed command.")

        return self._record_response(
            command_id,
            "TIMEOUT",
            "Controller acknowledgement timed out.",
        )

    def get_state(self, direction: Direction) -> dict:
        desired = self.desired_states[direction]
        actual = self.actual_states[direction]

        return {
            "direction": direction.value,
            "desired_state": desired.value,
            "actual_state": actual.value,
            "synchronized": desired == actual,
        }

    def get_all_states(self) -> dict:
        return {
            direction.value: self.get_state(direction)
            for direction in Direction
        }

    def _record_response(
        self,
        command_id: str,
        status: str,
        message: str,
    ) -> ControllerResponse:

        response = ControllerResponse(
            command_id=command_id,
            status=status,
            message=message,
            acknowledged_at=(
                datetime.now(timezone.utc)
                if status in {"ACK", "NACK"}
                else None
            ),
        )

        self.command_history.append(response)
        return response
