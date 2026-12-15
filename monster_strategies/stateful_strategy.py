from game import IAreaAttack
from monster_strategies.stateful_states import (
    CowardlyState,
    IMonsterState,
    NormalState,
    PatrollingState,
)
from monsters.monster_action import MonsterAction
from monsters.monster_strategy_interface import IMonsterStrategy
from positioning import IMap, Position


class StatefulStrategy(IMonsterStrategy):
    def __init__(self, normal: IMonsterStrategy, state_name: str = "normal"):
        """Restore a saved state or begin with normal behavior."""
        if isinstance(normal, StatefulStrategy):
            raise ValueError("Nested stateful strategies are unsupported")
        states = {
            "normal": NormalState,
            "cowardly": CowardlyState,
            "patrolling": PatrollingState,
        }
        if state_name not in states:
            raise ValueError("Invalid stateful strategy state")
        self._normal = normal
        self._state: IMonsterState = states[state_name](normal)

    def action(
        self,
        map: IMap,
        monster_position: Position,
        hero_position: Position,
        special_attack: IAreaAttack | None,
        speed: int,
        health: int,
    ) -> list[MonsterAction]:
        """Choose normal, fleeing, or patrolling behavior from current health and state."""
        self._state = self._state.next(health)
        return self._state.action(
            map, monster_position, hero_position, special_attack, speed, health
        )

    def get_normal_strategy(self) -> IMonsterStrategy:
        """Return the strategy used before fleeing and after full recovery."""
        return self._normal

    def get_state_name(self) -> str:
        """Return the current state name for saving this monster."""
        return self._state.name

    def get_name(self) -> str:
        """Return the normal strategy's name for monster generation."""
        return self._normal.get_name()
