import random

from game import ActorParams


class MonsterParamsGenerator:
    def __init__(self) -> None:
        self.params_pool: list[ActorParams] | None = None
        self.params_by_strategy: dict[str, ActorParams] | None = None
        self.section_number: int | None = None
        self.strategy_name: str | None = None

    def withParamsPool(self, params_pool: list[ActorParams]) -> "MonsterParamsGenerator":
        self.params_pool = params_pool
        return self

    def withParamsByStrategy(
        self, params_by_strategy: dict[str, ActorParams]
    ) -> "MonsterParamsGenerator":
        self.params_by_strategy = params_by_strategy
        return self

    def withSectionNumber(self, section_number: int) -> "MonsterParamsGenerator":
        self.section_number = section_number
        return self

    def withStrategyName(self, strategy_name: str) -> "MonsterParamsGenerator":
        self.strategy_name = strategy_name
        return self

    def build(self) -> ActorParams:
        """Select parameters for the strategy and scale them for the section."""
        assert self.section_number is not None
        if self.params_by_strategy is None:
            assert self.params_pool is not None
            params = random.choice(self.params_pool)
        else:
            if self.strategy_name is None:
                raise ValueError("A strategy name is required to select monster parameters")
            assert self.strategy_name is not None
            params = self.params_by_strategy[self.strategy_name]
        multiplier = max(1, self.section_number)
        return ActorParams(
            params.health * multiplier,
            params.defence * multiplier,
            params.attack * multiplier,
            params.speed,
        )
