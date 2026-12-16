from game import IAreaAttack
from monsters.monster_action import MonsterAction
from monsters.monster_strategy_interface import IMonsterStrategy
from positioning import Direction, IMap, Position


class PatrollingMonsterStrategy(IMonsterStrategy):
    def action(
        self,
        map: IMap,
        monster_position: Position,
        hero_position: Position,
        special_attack: IAreaAttack | None,
        speed: int,
        health: int,
    ) -> list[MonsterAction]:
        """Approach the hero without moving within two cells of them."""
        if speed <= 0:
            return []

        hero_x, hero_y = hero_position.get_x(), hero_position.get_y()
        distance = monster_position.get_distance(hero_x, hero_y)
        if distance < 2:
            for direction in Direction:
                target = monster_position.move(direction)
                if target.get_distance(hero_x, hero_y) >= 2 and map.is_free(target):
                    return [MonsterAction(direction)]
            return []

        if distance == 2:
            return []

        actions = []
        position = monster_position
        for direction in map.find_path_to_hero(monster_position)[:speed]:
            target = position.move(direction)
            if target.get_distance(hero_x, hero_y) < 2 or not map.is_free(target):
                break
            actions.append(MonsterAction(direction))
            position = target
        return actions

    def get_name(self) -> str:
        """Return the name used to select this strategy's monster parameters."""
        return "patrolling"
