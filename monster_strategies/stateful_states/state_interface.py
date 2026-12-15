from abc import ABC, abstractmethod

from game import IAreaAttack
from monsters.monster_action import MonsterAction
from positioning import IMap, Position

_COWARDLY_HEALTH_THRESHOLD = 5


class IMonsterState(ABC):
    @abstractmethod
    def next(self, health: int) -> "IMonsterState":
        """Return the state that should handle the current health."""
        pass

    @abstractmethod
    def action(
        self,
        map: IMap,
        monster_position: Position,
        hero_position: Position,
        special_attack: IAreaAttack | None,
        speed: int,
        health: int,
    ) -> list[MonsterAction]:
        """Return the actions selected by this state for the monster's turn."""
        pass
