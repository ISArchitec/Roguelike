import random

from game import IAreaAttack
from monsters import IMonsterStrategy
from monsters.monster_action import MonsterAction
from positioning import Direction, IMap, Position


class PassiveMonsterStrategy(IMonsterStrategy):
    def action(
        self,
        map: IMap,
        monster_position: Position,
        hero_position: Position,
        special_attack: IAreaAttack | None,
        speed: int,
        health: int,
    ) -> list[MonsterAction]:
        """Stay still or move to a randomly chosen free neighboring cell."""
        if speed <= 0:
            return []
        directions = [
            direction for direction in Direction if map.is_free(monster_position.move(direction))
        ]
        direction = random.choice([None, *directions])
        return [] if direction is None else [MonsterAction(direction)]

    def get_name(self) -> str:
        """Return the name used to select this strategy's monster parameters."""
        return "passive"
