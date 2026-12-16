from abc import ABC, abstractmethod
from copy import deepcopy
from random import choice

from game import ActorParams
from generation.monster_attack_generator import MonsterAttackGenerator
from generation.monster_params_generator import MonsterParamsGenerator
from generation.monster_strategy_generator import MonsterStrategyGenerator
from monsters import BossMonster, Monster
from positioning import IMap, Position


class IMonsterFactory(ABC):
    name: str

    @abstractmethod
    def create_monster(
        self,
        position: Position,
        game_map: IMap,
        section: int,
        params_gen: MonsterParamsGenerator,
        strategy_gen: MonsterStrategyGenerator,
    ) -> Monster:
        pass

    @abstractmethod
    def create_boss(
        self,
        position: Position,
        game_map: IMap,
        section: int,
        params_gen: MonsterParamsGenerator,
        strategy_gen: MonsterStrategyGenerator,
        attack_gen: MonsterAttackGenerator,
    ) -> BossMonster:
        pass


class BaseMonsterFactory(IMonsterFactory):
    boss_name: str
    types: tuple[tuple[str, str], ...]

    def create_monster(self, position, game_map, section, params_gen, strategy_gen):
        available = [
            (name, strategy)
            for name, kind in self.types
            for strategy in strategy_gen.strategies_pool
            if strategy.get_name() == kind
        ]
        if not available:
            raise ValueError("No strategies available for monster family")
        name, strategy = choice(available)
        params = params_gen.withSectionNumber(section).withStrategyName(strategy.get_name()).build()
        params = self.adjust_params(params, strategy.get_name())
        strategy = deepcopy(strategy)
        return Monster(
            params,
            position,
            game_map,
            strategy,
            strategy_gen.exp_by_strategy.get(strategy.get_name(), 0),
            name,
        )

    @abstractmethod
    def adjust_params(self, params: ActorParams, strategy: str) -> ActorParams:
        pass

    def create_boss(self, position, game_map, section, params_gen, strategy_gen, attack_gen):
        strategy, exp = strategy_gen.build()
        params = params_gen.withSectionNumber(section).withStrategyName(strategy.get_name()).build()
        return BossMonster(
            params, position, game_map, strategy, attack_gen.build(), exp, self.boss_name
        )


class QueueMonsterFactory(BaseMonsterFactory):
    name = "queue"
    boss_name = "Староста очереди"
    types = (
        ("Спорщик", "simple"),
        ("Растерянный посетитель", "passive"),
        ("Осторожный заявитель", "cowardly"),
    )

    def adjust_params(self, params: ActorParams, strategy: str) -> ActorParams:
        return params


class CouriersMonsterFactory(BaseMonsterFactory):
    name = "couriers"
    boss_name = "Главный ходок"
    types = (
        ("Настойчивый ходок", "simple"),
        ("Представитель по доверенности", "copying"),
        ("Опытный посредник", "cowardly"),
    )

    def adjust_params(self, params: ActorParams, strategy: str) -> ActorParams:
        if strategy == "simple":
            return ActorParams(params.health + 2, params.defence, params.attack + 1, params.speed)
        if strategy == "cowardly":
            return ActorParams(params.health, params.defence, params.attack, params.speed + 1)
        return params


def monster_factory_from_name(name: str) -> IMonsterFactory:
    factories = {factory.name: factory for factory in (QueueMonsterFactory, CouriersMonsterFactory)}
    try:
        return factories[name]()
    except KeyError as error:
        raise ValueError(f"Unknown monster family: {name}") from error
