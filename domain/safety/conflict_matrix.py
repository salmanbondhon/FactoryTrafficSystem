
from domain.enums.traffic_enums import Direction


class ConflictMatrix:
    """
    Defines which traffic directions can operate simultaneously.

    This is a simplified educational model.
    Actual industrial movement conflicts must be verified
    against the physical factory layout.
    """

    CONFLICTS = {
        Direction.NORTH: {
            Direction.EAST,
            Direction.WEST,
        },
        Direction.SOUTH: {
            Direction.EAST,
            Direction.WEST,
        },
        Direction.EAST: {
            Direction.NORTH,
            Direction.SOUTH,
        },
        Direction.WEST: {
            Direction.NORTH,
            Direction.SOUTH,
        },
    }

    @classmethod
    def conflicts_with(cls, direction: Direction) -> set[Direction]:
        return cls.CONFLICTS[direction]

    @classmethod
    def can_run_together(
        cls,
        direction_a: Direction,
        direction_b: Direction,
    ) -> bool:

        if direction_a == direction_b:
            return False

        return direction_b not in cls.conflicts_with(direction_a)
