
from dataclasses import dataclass
from collections import defaultdict, deque

from domain.enums.traffic_enums import Direction, VehicleType


VEHICLE_PRIORITY = {
    VehicleType.EMERGENCY: 100,
    VehicleType.TRUCK: 60,
    VehicleType.FORKLIFT: 40,
    VehicleType.NORMAL: 20,
}


@dataclass(frozen=True)
class VehicleRequest:
    vehicle_id: str
    vehicle_type: VehicleType
    direction: Direction
    requested_at: float
    sequence_no: int = 0


@dataclass(frozen=True)
class EmergencyRequest:
    vehicle_id: str
    direction: Direction
    requested_at: float


class VehicleQueue:
    """
    FIFO vehicle queues maintained separately for each direction.

    A vehicle can be removed by its ID without disturbing
    the order of the other vehicles.
    """

    def __init__(self):
        self._queues = defaultdict(list)

    def add_request(
        self,
        vehicle_id: str,
        vehicle_type: VehicleType,
        direction: Direction,
        requested_at: float,
        sequence_no: int = 0,
    ) -> VehicleRequest:

        if not vehicle_id or not vehicle_id.strip():
            raise ValueError("Vehicle ID is required.")

        if not isinstance(vehicle_type, VehicleType):
            raise ValueError("Invalid vehicle type.")

        if not isinstance(direction, Direction):
            raise ValueError("Invalid direction.")

        if requested_at < 0:
            raise ValueError("Requested time cannot be negative.")

        if sequence_no < 0:
            raise ValueError("Sequence number cannot be negative.")

        request = VehicleRequest(
            vehicle_id=vehicle_id.strip(),
            vehicle_type=vehicle_type,
            direction=direction,
            requested_at=float(requested_at),
            sequence_no=sequence_no,
        )

        self._queues[direction].append(request)
        return request

    def get_queue(self, direction: Direction):
        """Return a copy of the queue for the requested direction."""
        return list(self._queues[direction])

    def get_next(self, direction: Direction):
        """Remove and return the oldest vehicle in a direction."""
        queue = self._queues[direction]

        if not queue:
            return None

        return queue.pop(0)

    def peek(self, direction: Direction):
        """Return the oldest vehicle without removing it."""
        queue = self._queues[direction]

        if not queue:
            return None

        return queue[0]

    def remove_vehicle(
        self,
        direction: Direction,
        vehicle_id: str,
    ):
        """
        Remove a specific vehicle from a direction.

        Returns the removed VehicleRequest, or None if it
        does not exist. Other vehicles retain their FIFO order.
        """
        if not isinstance(direction, Direction):
            raise ValueError("Invalid direction.")

        if not vehicle_id or not vehicle_id.strip():
            raise ValueError("Vehicle ID is required.")

        queue = self._queues[direction]

        for index, request in enumerate(queue):
            if request.vehicle_id == vehicle_id:
                return queue.pop(index)

        return None

    def queue_size(self, direction: Direction) -> int:
        return len(self._queues[direction])

    def total_size(self) -> int:
        return sum(len(queue) for queue in self._queues.values())

    def oldest_wait(self, direction: Direction, now: float) -> float:
        queue = self._queues[direction]

        if not queue:
            return 0.0

        return max(
            0.0,
            now - queue[0].requested_at,
        )

    def get_all(self):
        """Return all queued vehicles grouped by direction."""
        return {
            direction: list(queue)
            for direction, queue in self._queues.items()
        }

    def clear(self, direction=None):
        """Clear one direction or all direction queues."""
        if direction is None:
            self._queues.clear()
            return

        if not isinstance(direction, Direction):
            raise ValueError("Invalid direction.")

        self._queues[direction].clear()

    def __len__(self):
        return self.total_size()


class EmergencyQueue:
    """FIFO queue for emergency vehicle requests."""

    def __init__(self):
        self._requests = deque()

    def add_request(
        self,
        vehicle_id: str,
        direction: Direction,
        requested_at: float,
    ) -> EmergencyRequest:

        if not vehicle_id or not vehicle_id.strip():
            raise ValueError("Vehicle ID is required.")

        if not isinstance(direction, Direction):
            raise ValueError("Invalid direction.")

        if requested_at < 0:
            raise ValueError("Requested time cannot be negative.")

        request = EmergencyRequest(
            vehicle_id=vehicle_id.strip(),
            direction=direction,
            requested_at=float(requested_at),
        )

        self._requests.append(request)
        return request

    def get_next(self):
        if not self._requests:
            return None

        return self._requests.popleft()

    def has_requests(self) -> bool:
        return bool(self._requests)

    def get_all(self):
        return list(self._requests)

    def clear(self):
        self._requests.clear()

    def __len__(self):
        return len(self._requests)
