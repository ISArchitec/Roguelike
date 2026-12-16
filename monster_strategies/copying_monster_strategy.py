import random

from game import IAreaAttack
from monster_strategies.simple_monster_strategy import SimpleMonsterStrategy
from monsters import IMonsterStrategy
from monsters.monster_action import MonsterAction
from positioning import IMap, Position


class CopyingMonsterStrategy(IMonsterStrategy):
    def __init__(self, p: float = 0.25):
        """Create a simple strategy with copying probability p per movement."""
        if not 0 <= p <= 1:
            raise ValueError("Copying probability must be between 0 and 1")
        self._p = float(p)
        self._simple_strategy = SimpleMonsterStrategy()

    def action(
        self,
        map: IMap,
        monster_position: Position,
        hero_position: Position,
        special_attack: IAreaAttack | None,
        speed: int,
        health: int,
    ) -> list[MonsterAction]:
        """Follow the simple path, copying on each movement with probability p."""
        return [
            MonsterAction(action.get_direction(), copying=random.random() < self._p)
            for action in self._simple_strategy.action(
                map, monster_position, hero_position, special_attack, speed, health
            )
        ]

    def get_probability(self) -> float:
        """Return the probability of copying on a movement action."""
        return self._p

    def get_name(self) -> str:
        """Return the name used to select this strategy's monster parameters."""
        return "copying"
