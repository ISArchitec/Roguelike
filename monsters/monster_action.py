from positioning import Direction


class MonsterAction:
    def __init__(self, direction: Direction | None, copying: bool = False):
        """Create a movement, copying movement, or special attack action."""
        if copying and direction is None:
            raise ValueError("Copying requires a movement direction")
        self._direciton = direction
        self._copying = copying

    def is_moving(self) -> bool:
        """Return whether this action specifies a movement direction."""
        return self._direciton is not None

    def is_using_special_attack(self) -> bool:
        """Return whether this action specifies a special attack without movement."""
        return self._direciton is None

    def is_copying(self) -> bool:
        """Return whether movement should leave a copy behind."""
        return self._copying

    def get_direction(self) -> Direction | None:
        """Return the movement direction, or None for a special attack."""
        return self._direciton
