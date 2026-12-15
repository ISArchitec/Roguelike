from game import IAreaAttack
from monster_strategies.cowardly_monster_strategy import CowardlyMonsterStrategy
from monster_strategies.stateful_states.state_interface import (
    _COWARDLY_HEALTH_THRESHOLD,
    NORMAL_HEALTH_THRESHOLD,
    IMonsterState,
)
from monsters.monster_action import MonsterAction
from monsters.monster_strategy_interface import IMonsterStrategy
from positioning import IMap, Position


class CowardlyState(IMonsterState):
    name = "cowardly"

    def __init__(self, normal: IMonsterStrategy):
        """Keep the normal strategy for recovery and prepare fleeing behavior."""
        self._normal = normal
        self._cowardly = CowardlyMonsterStrategy()

    def next(self, health: int) -> IMonsterState:
        """Flee below five, patrol during recovery, or resume normal behavior at eight."""
        if health < _COWARDLY_HEALTH_THRESHOLD:
            return self
        if health < NORMAL_HEALTH_THRESHOLD:
            from monster_strategies.stateful_states.patrolling_state import PatrollingState

            return PatrollingState(self._normal)
        from monster_strategies.stateful_states.normal_state import NormalState

        return NormalState(self._normal)

    def action(
        self,
        map: IMap,
        monster_position: Position,
        hero_position: Position,
        special_attack: IAreaAttack | None,
        speed: int,
        health: int,
    ) -> list[MonsterAction]:
        """Attempt to flee without the ordinary cowardly turn skip."""
        return self._cowardly.flee(map, monster_position, hero_position, speed)
