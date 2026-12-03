import random
from collections.abc import Callable

from monsters import IMonsterStrategy


class MonsterStrategyGenerator:
    def __init__(
        self,
        strategies_pool: list[IMonsterStrategy],
        exp_by_strategy: dict[str, int],
        strategy_constructor: Callable[[], IMonsterStrategy] | None = None,
    ):
        self.strategies_pool = strategies_pool
        self.exp_by_strategy = exp_by_strategy
        self._strategy_constructor = strategy_constructor

    def generate_monster_strategy(self) -> tuple[IMonsterStrategy, int]:
        """Choose a monster strategy at random from the pool and return it with its exp value."""
        strategy = random.choice(self.strategies_pool)
        exp = self.exp_by_strategy.get(strategy.get_name(), 0)
        return strategy, exp
