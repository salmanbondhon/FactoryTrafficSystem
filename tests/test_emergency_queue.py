
from domain.enums.traffic_enums import Direction
from domain.scheduling.emergency_queue import EmergencyQueue


def test_add_emergency_request():
    queue = EmergencyQueue()

    queue.add_request(
        "AMBULANCE-001",
        Direction.EAST,
        10,
    )

    assert len(queue) == 1
    assert queue.has_requests()


def test_get_next_emergency_request():
    queue = EmergencyQueue()

    queue.add_request("AMB-001", Direction.EAST, 10)
    queue.add_request("FIRE-001", Direction.WEST, 11)

    request = queue.get_next()

    assert request.vehicle_id == "AMB-001"
    assert request.direction == Direction.EAST
    assert len(queue) == 1


def test_empty_queue_returns_none():
    queue = EmergencyQueue()

    assert queue.get_next() is None
