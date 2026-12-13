import random

from monsters import IMonsterStrategy


class MonsterStrategyGenerator:
    def __init__(self) -> None:
        self.strategies_pool: list[IMonsterStrategy] | None = None
        self.exp_by_strategy: dict[str, int] | None = None

    def withStrategiesPool(
        self, strategies_pool: list[IMonsterStrategy]
    ) -> "MonsterStrategyGenerator":
        self.strategies_pool = strategies_pool
        return self

    def withExpByStrategy(self, exp_by_strategy: dict[str, int]) -> "MonsterStrategyGenerator":
        self.exp_by_strategy = exp_by_strategy
        return self

    def build(self) -> tuple[IMonsterStrategy, int]:
        """Choose a monster strategy at random from the pool and return it with its exp value."""
        assert self.strategies_pool is not None
        assert self.exp_by_strategy is not None
        strategy = random.choice(self.strategies_pool)
        exp = self.exp_by_strategy.get(strategy.get_name(), 0)
        return strategy, exp
