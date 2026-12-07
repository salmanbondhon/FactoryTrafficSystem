
from dataclasses import dataclass, field
from typing import Dict

from domain.enums.traffic_enums import (
    Direction,
    SignalState,
    JunctionMode,
)


@dataclass
class Junction:
    junction_id: str

    mode: JunctionMode = JunctionMode.AUTOMATIC

    signals: Dict[Direction, SignalState] = field(
        default_factory=lambda: {
            direction: SignalState.RED
            for direction in Direction
        }
    )

    def get_signal(self, direction: Direction) -> SignalState:
        return self.signals[direction]

    def set_signal(
        self,
        direction: Direction,
        state: SignalState,
    ) -> None:
        self.signals[direction] = state
