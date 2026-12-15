import random

from game import IAreaAttack
from monsters.monster_action import MonsterAction
from monsters.monster_strategy_interface import IMonsterStrategy
from positioning import Direction, IMap, Position


class CowardlyMonsterStrategy(IMonsterStrategy):
    def action(
        self,
        map: IMap,
        monster_position: Position,
        hero_position: Position,
        special_attack: IAreaAttack | None,
        speed: int,
        health: int,
    ) -> list[MonsterAction]:
        """Move away from the hero while an accessible cell increases the distance."""
        if random.random() < 0.5:
            return []

        return self.flee(map, monster_position, hero_position, speed)

    def flee(
        self, map: IMap, monster_position: Position, hero_position: Position, speed: int
    ) -> list[MonsterAction]:
        """Attempt to move away from the hero without skipping the turn."""

        actions = []
        position = monster_position
        hero_x, hero_y = hero_position.get_x(), hero_position.get_y()

        for _ in range(speed):
            best_distance = position.get_distance(hero_x, hero_y)
            best_direction = None

            for direction in Direction:
                target = position.move(direction)
                distance = target.get_distance(hero_x, hero_y)
                if distance > best_distance and map.is_free(target):
                    best_direction = direction
                    best_distance = distance

            if best_direction is None:
                break

            actions.append(MonsterAction(best_direction))
            position = position.move(best_direction)

        return actions

    def get_name(self) -> str:
        """Return the name used to select this strategy's monster parameters."""
        return "cowardly"
