from game import IAreaAttack
from monster_strategies.stateful_states.state_interface import (
    _COWARDLY_HEALTH_THRESHOLD,
    IMonsterState,
)
from monsters.monster_action import MonsterAction
from monsters.monster_strategy_interface import IMonsterStrategy
from positioning import IMap, Position


class NormalState(IMonsterState):
    name = "normal"

    def __init__(self, normal: IMonsterStrategy):
        """Use the supplied strategy while the monster has enough health."""
        self._normal = normal

    def next(self, health: int) -> IMonsterState:
        """Keep normal behavior until health falls below five."""
        if health >= _COWARDLY_HEALTH_THRESHOLD:
            return self
        from monster_strategies.stateful_states.cowardly_state import CowardlyState

        return CowardlyState(self._normal)

    def action(
        self,
        map: IMap,
        monster_position: Position,
        hero_position: Position,
        special_attack: IAreaAttack | None,
        speed: int,
        health: int,
    ) -> list[MonsterAction]:
        """Delegate the turn to the supplied normal strategy."""
        return self._normal.action(
            map, monster_position, hero_position, special_attack, speed, health
        )
