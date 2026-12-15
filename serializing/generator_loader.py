from typing import cast

from generation import (
    BossLevelGenerator,
    CommonLevelGenerator,
    ILevelGenerator,
    MonsterAttackGenerator,
    MonsterParamsGenerator,
    MonsterStrategyGenerator,
)
from generation.monster_factory import monster_factory_from_name
from monster_strategies.copying_monster_strategy import CopyingMonsterStrategy
from monster_strategies.cowardly_monster_strategy import CowardlyMonsterStrategy
from monster_strategies.passive_monster_strategy import PassiveMonsterStrategy
from monster_strategies.patrolling_monster_strategy import PatrollingMonsterStrategy
from monster_strategies.simple_monster_strategy import SimpleMonsterStrategy
from monster_strategies.stateful_strategy import StatefulStrategy
from monsters import IMonsterStrategy
from play_cycle import GlobalConfig
from serializing.save_data import (
    AttackData,
    GeneratorData,
    LevelGeneratorType,
    ParamsData,
    RangeData,
    StateType,
    StrategyType,
)

_STRATEGIES = {
    StrategyType.SIMPLE: SimpleMonsterStrategy,
    StrategyType.PASSIVE: PassiveMonsterStrategy,
    StrategyType.COWARDLY: CowardlyMonsterStrategy,
    StrategyType.COPYING: CopyingMonsterStrategy,
    StrategyType.PATROLLING: PatrollingMonsterStrategy,
    StrategyType.STATEFUL: StatefulStrategy,
}


class RandomLevelGeneratorLoader:
    """Save and restore the configuration of supported level generators."""

    @staticmethod
    def save_to(generator: ILevelGenerator) -> GeneratorData:
        """Capture the concrete generator and its configuration."""
        if type(generator) not in (CommonLevelGenerator, BossLevelGenerator):
            raise ValueError(f"Unsupported level generator: {type(generator).__name__}")
        generator = cast(CommonLevelGenerator | BossLevelGenerator, generator)

        params_gen = generator.params_gen
        strategy_gen = generator.strategy_gen
        map_width = generator.map_width
        map_height = generator.map_height
        params = [ParamsData.from_params(item) for item in params_gen.params_pool]
        details = [
            RandomLevelGeneratorLoader._save_strategy_details(item)
            for item in strategy_gen.strategies_pool
        ]
        strategies = [item[0] for item in details]
        normals = [item[1] for item in details]
        normal_strategies = normals if any(item is not None for item in normals) else None
        probabilities = [item[2] for item in details]
        copying_probabilities = probabilities if any(p is not None for p in probabilities) else None
        if isinstance(generator, CommonLevelGenerator):
            hallway_width_range = generator.hallway_width_range
            corner_size_range = generator.corner_size_range
            enemies_range = generator.enemies_range
            result = GeneratorData(
                type=LevelGeneratorType.COMMON,
                monster_factory=generator.monster_factory.name
                if generator.monster_factory
                else None,
                width=map_width,
                height=map_height,
                params_pool=params,
                strategies_pool=strategies,
                normal_strategies=normal_strategies,
                copying_probabilities=copying_probabilities,
                params_by_strategy={
                    name: ParamsData.from_params(params)
                    for name, params in params_gen.params_by_strategy.items()
                }
                if params_gen.params_by_strategy is not None
                else None,
                hallway_width_range=RangeData(*hallway_width_range),
                corner_size_range=RangeData(*corner_size_range),
                enemies_range=RangeData(*enemies_range),
            )
            if generator.boss_generator is not None:
                vars(result)["level_in_section"] = generator.level_in_section
                vars(result)["boss"] = RandomLevelGeneratorLoader.save_to(generator.boss_generator)
            return result
        hallway_width = generator.hallway_width
        attack_gen = generator.attack_gen
        return GeneratorData(
            type=LevelGeneratorType.BOSS,
            monster_factory=generator.monster_factory.name if generator.monster_factory else None,
            width=map_width,
            height=map_height,
            params_pool=params,
            strategies_pool=strategies,
            normal_strategies=normal_strategies,
            copying_probabilities=copying_probabilities,
            hallway_width=hallway_width,
            attacks_pool=[AttackData.from_attack(item) for item in attack_gen.attack_pool],
        )

    @staticmethod
    def load_from(data: GeneratorData) -> ILevelGenerator:
        """Recreate a supported generator from its saved configuration."""
        config = GlobalConfig.get_instance()

        params_pool = [item.to_params() for item in data.params_pool]
        params_by_strategy = None
        if data.params_by_strategy is not None:
            params_by_strategy = {}
            for name, params in data.params_by_strategy.items():
                if isinstance(params, int):
                    if not 0 <= params < len(params_pool):
                        raise ValueError("Invalid monster parameter index")
                    params_by_strategy[name] = params_pool[params]
                else:
                    params_by_strategy[name] = params.to_params()
        params_gen = MonsterParamsGenerator().withParamsPool(params_pool)
        if params_by_strategy is not None:
            params_gen = params_gen.withParamsByStrategy(params_by_strategy)
        monster_exp = config.get_monster_exp_by_strategy()
        boss_exp = config.get_boss_exp_by_strategy()
        probabilities = data.copying_probabilities
        if probabilities is not None and len(probabilities) != len(data.strategies_pool):
            raise ValueError("Invalid copying probabilities")
        normals = data.normal_strategies
        if normals is not None and len(normals) != len(data.strategies_pool):
            raise ValueError("Invalid normal strategies")
        strategy_gen = (
            MonsterStrategyGenerator()
            .withStrategiesPool(
                [
                    RandomLevelGeneratorLoader._load_strategy(
                        item,
                        None if probabilities is None else probabilities[index],
                        None if normals is None else normals[index],
                    )
                    for index, item in enumerate(data.strategies_pool)
                ]
            )
            .withExpByStrategy(monster_exp)
        )
        if data.type is LevelGeneratorType.COMMON:
            if (
                data.hallway_width_range is None
                or data.corner_size_range is None
                or data.enemies_range is None
                or data.hallway_width is not None
                or data.attacks_pool is not None
            ):
                raise ValueError("Invalid common level generator data")
            saved_boss = getattr(data, "boss", None)
            saved_level = getattr(data, "level_in_section", None)
            if saved_boss is None:
                if saved_level is not None:
                    raise ValueError("Invalid level in section")
                boss_params_gen = MonsterParamsGenerator().withParamsPool(
                    config.get_boss_param_pool()
                )
                boss_strategy_gen = (
                    MonsterStrategyGenerator()
                    .withStrategiesPool([SimpleMonsterStrategy()])
                    .withExpByStrategy(boss_exp)
                )
                boss_attack_gen = MonsterAttackGenerator().withAttackPool(
                    [
                        config.get_boss_prizes(index).get_attack()
                        for index in range(config.get_boss_prize_pool_size())
                    ]
                )

                boss_generator = (
                    BossLevelGenerator()
                    .withMapSize(data.width, data.height)
                    .withHallwayWidth(data.hallway_width_range.minimum)
                    .withParametersGenerator(boss_params_gen)
                    .withStrategyGenerator(boss_strategy_gen)
                    .withAttackGenerator(boss_attack_gen)
                )
                level_in_section = 1
            else:
                if saved_level is None or not 0 <= saved_level < 5:
                    raise ValueError("Missing level in section")
                restored_boss = RandomLevelGeneratorLoader.load_from(saved_boss)
                if not isinstance(restored_boss, BossLevelGenerator):
                    raise ValueError("Invalid boss generator data")
                boss_generator = restored_boss
                level_in_section = saved_level
            generator = (
                CommonLevelGenerator()
                .withMapSize(data.width, data.height)
                .withHallwayWidthRange(
                    (data.hallway_width_range.minimum, data.hallway_width_range.maximum)
                )
                .withCornerSizeRange(
                    (data.corner_size_range.minimum, data.corner_size_range.maximum)
                )
                .withEnemiesRange((data.enemies_range.minimum, data.enemies_range.maximum))
                .withParametersGenerator(params_gen)
                .withStrategyGenerator(strategy_gen)
                .withBossLevelGenerator(boss_generator)
                .withLevelInSection(level_in_section)
                .withLegacyProgress(saved_boss is None)
            )
            if data.monster_factory is not None:
                generator.withMonsterFactory(monster_factory_from_name(data.monster_factory))
            return generator
        if data.type is LevelGeneratorType.BOSS:
            if (
                data.hallway_width is None
                or data.attacks_pool is None
                or data.hallway_width_range is not None
                or data.corner_size_range is not None
                or data.enemies_range is not None
            ):
                raise ValueError("Invalid boss level generator data")
            boss_strategy_gen = (
                MonsterStrategyGenerator()
                .withStrategiesPool([SimpleMonsterStrategy()])
                .withExpByStrategy(boss_exp)
            )
            boss_attack_gen = MonsterAttackGenerator().withAttackPool(
                [item.to_attack() for item in data.attacks_pool]
            )
            boss_generator = (
                BossLevelGenerator()
                .withMapSize(data.width, data.height)
                .withHallwayWidth(data.hallway_width)
                .withParametersGenerator(params_gen)
                .withStrategyGenerator(boss_strategy_gen)
                .withAttackGenerator(boss_attack_gen)
            )
            if data.monster_factory is not None:
                boss_generator.monster_factory = monster_factory_from_name(data.monster_factory)
            return boss_generator
        raise ValueError(f"Unsupported level generator: {data.type!r}")

    @staticmethod
    def _save_strategy(strategy: IMonsterStrategy) -> StrategyType:
        for kind, constructor in _STRATEGIES.items():
            if type(strategy) is constructor:
                return kind
        raise ValueError(f"Unsupported monster strategy: {type(strategy).__name__}")

    @staticmethod
    def _save_strategy_details(
        strategy: IMonsterStrategy,
    ) -> tuple[StrategyType, StrategyType | None, float | None]:
        normal = strategy.get_normal_strategy() if isinstance(strategy, StatefulStrategy) else None
        normal_type = (
            RandomLevelGeneratorLoader._save_strategy(normal) if normal is not None else None
        )
        copying = normal if normal is not None else strategy
        probability = (
            copying.get_probability() if isinstance(copying, CopyingMonsterStrategy) else None
        )
        return RandomLevelGeneratorLoader._save_strategy(strategy), normal_type, probability

    @staticmethod
    def _load_strategy(
        strategy: StrategyType,
        copying_probability: float | None = None,
        normal_strategy: StrategyType | None = None,
        stateful_state: StateType | None = None,
    ) -> IMonsterStrategy:
        if strategy is StrategyType.STATEFUL:
            if normal_strategy is None or normal_strategy is StrategyType.STATEFUL:
                raise ValueError("Invalid normal strategy")
            return StatefulStrategy(
                RandomLevelGeneratorLoader._load_strategy(normal_strategy, copying_probability),
                "normal" if stateful_state is None else stateful_state,
            )
        if stateful_state is not None:
            raise ValueError("Unexpected stateful strategy state")
        if normal_strategy is not None:
            raise ValueError("Unexpected normal strategy")
        if strategy is StrategyType.COPYING:
            if copying_probability is None:
                raise ValueError("Missing copying probability")
            return CopyingMonsterStrategy(copying_probability)
        if copying_probability is not None:
            raise ValueError("Unexpected copying probability")
        try:
            return _STRATEGIES[strategy]()
        except KeyError as error:
            raise ValueError(f"Unsupported monster strategy: {strategy!r}") from error
