
from domain.enums.traffic_enums import Direction
from domain.safety.conflict_matrix import ConflictMatrix


def test_north_and_south_can_run_together():
    assert ConflictMatrix.can_run_together(
        Direction.NORTH,
        Direction.SOUTH,
    )


def test_east_and_west_can_run_together():
    assert ConflictMatrix.can_run_together(
        Direction.EAST,
        Direction.WEST,
    )


def test_north_and_east_cannot_run_together():
    assert not ConflictMatrix.can_run_together(
        Direction.NORTH,
        Direction.EAST,
    )


def test_south_and_west_cannot_run_together():
    assert not ConflictMatrix.can_run_together(
        Direction.SOUTH,
        Direction.WEST,
    )


def test_same_direction_cannot_run_together():
    assert not ConflictMatrix.can_run_together(
        Direction.NORTH,
        Direction.NORTH,
    )

