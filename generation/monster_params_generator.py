import random

from game import ActorParams


class MonsterParamsGenerator:
    def __init__(
        self,
        params_pool: list[ActorParams],
        params_by_strategy: dict[str, ActorParams] | None = None,
    ):
        self.params_pool = params_pool
        self.params_by_strategy = params_by_strategy

    def generate_monster_params(
        self, section_number: int, strategy_name: str | None = None
    ) -> ActorParams:
        """Select parameters for the strategy and scale them for the section."""
        if self.params_by_strategy is None:
            params = random.choice(self.params_pool)
        else:
            if strategy_name is None:
                raise ValueError("A strategy name is required to select monster parameters")
            params = self.params_by_strategy[strategy_name]
        multiplier = max(1, section_number)
        return ActorParams(
            params.health * multiplier,
            params.defence * multiplier,
            params.attack * multiplier,
            params.speed,
        )
