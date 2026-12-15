from game import IAreaAttack
from monster_strategies.stateful_states import IMonsterState, NormalState
from monsters.monster_action import MonsterAction
from monsters.monster_strategy_interface import IMonsterStrategy
from positioning import IMap, Position


class StatefulStrategy(IMonsterStrategy):
    def __init__(self, normal: IMonsterStrategy):
        """Use normal behavior until the monster's health falls below five."""
        if isinstance(normal, StatefulStrategy):
            raise ValueError("Nested stateful strategies are unsupported")
        self._normal = normal
        self._state: IMonsterState = NormalState(normal)

    def action(
        self,
        map: IMap,
        monster_position: Position,
        hero_position: Position,
        special_attack: IAreaAttack | None,
        speed: int,
        health: int,
    ) -> list[MonsterAction]:
        """Use cowardly behavior at low health and normal behavior otherwise."""
        self._state = self._state.next(health)
        return self._state.action(
            map, monster_position, hero_position, special_attack, speed, health
        )

    def get_normal_strategy(self) -> IMonsterStrategy:
        """Return the strategy used while health is at least five."""
        return self._normal

    def get_name(self) -> str:
        """Return the normal strategy's name for monster generation."""
        return self._normal.get_name()
