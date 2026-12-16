from game import IAreaAttack
from monster_strategies.patrolling_monster_strategy import PatrollingMonsterStrategy
from monster_strategies.stateful_states.state_interface import (
    _COWARDLY_HEALTH_THRESHOLD,
    NORMAL_HEALTH_THRESHOLD,
    IMonsterState,
)
from monsters.monster_action import MonsterAction
from monsters.monster_strategy_interface import IMonsterStrategy
from positioning import IMap, Position


class PatrollingState(IMonsterState):
    name = "patrolling"

    def __init__(self, normal: IMonsterStrategy):
        """Keep normal behavior available while the monster recovers."""
        self._normal = normal
        self._patrolling = PatrollingMonsterStrategy()

    def next(self, health: int) -> IMonsterState:
        """Flee below five, patrol below eight, or resume normal behavior."""
        if health < _COWARDLY_HEALTH_THRESHOLD:
            from monster_strategies.stateful_states.cowardly_state import CowardlyState

            return CowardlyState(self._normal)
        if health < NORMAL_HEALTH_THRESHOLD:
            return self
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
        """Follow the hero without approaching close enough to attack."""
        return self._patrolling.action(
            map, monster_position, hero_position, special_attack, speed, health
        )
