from pathlib import Path
from queue import Queue
from random import choice

from game import ICommand
from generation import (
    BossLevelGenerator,
    CommonLevelGenerator,
    MonsterAttackGenerator,
    MonsterParamsGenerator,
    MonsterStrategyGenerator,
)
from generation.monster_factory import CouriersMonsterFactory, QueueMonsterFactory
from hero.event_interface import IEvent
from monster_strategies.copying_monster_strategy import CopyingMonsterStrategy
from monster_strategies.cowardly_monster_strategy import CowardlyMonsterStrategy
from monster_strategies.passive_monster_strategy import PassiveMonsterStrategy
from monster_strategies.simple_monster_strategy import SimpleMonsterStrategy
from monster_strategies.stateful_strategy import StatefulStrategy
from play_cycle import GlobalConfig, IModelSubscriber
from play_cycle.game import Game
from serializing import GameLoader


class NewGameCommand(ICommand):
    def __init__(self, events: Queue[IEvent], console: IModelSubscriber):
        self._events = events
        self._console = console

    def execute(self) -> Game:
        """Create a game with the configured generators."""
        config = GlobalConfig.get_instance()
        width, height = config.get_map_size()
        monster_exp = config.get_monster_exp_by_strategy()
        boss_exp = config.get_boss_exp_by_strategy()
        params_gen = MonsterParamsGenerator().withParamsPool(config.get_monster_param_pool())
        params_by_strategy = config.get_monster_params_by_strategy()
        if params_by_strategy is not None:
            params_gen = params_gen.withParamsByStrategy(params_by_strategy)
        generator = (
            CommonLevelGenerator()
            .withMonsterFactory(choice([QueueMonsterFactory(), CouriersMonsterFactory()]))
            .withMapSize(width, height)
            .withHallwayWidthRange((2, 2))
            .withCornerSizeRange((1, 1))
            .withEnemiesRange((2, 3))
            .withParametersGenerator(params_gen)
            .withStrategyGenerator(
                MonsterStrategyGenerator()
                .withStrategiesPool(
                    [
                        SimpleMonsterStrategy(),
                        PassiveMonsterStrategy(),
                        CowardlyMonsterStrategy(),
                        CopyingMonsterStrategy(config.get_copying_probability()),
                        StatefulStrategy(SimpleMonsterStrategy()),
                    ]
                )
                .withExpByStrategy(monster_exp)
            )
        )
        generator.boss_generator = (
            BossLevelGenerator()
            .withMapSize(width, height)
            .withHallwayWidth(2)
            .withParametersGenerator(
                MonsterParamsGenerator().withParamsPool(config.get_boss_param_pool())
            )
            .withStrategyGenerator(
                MonsterStrategyGenerator()
                .withStrategiesPool([SimpleMonsterStrategy()])
                .withExpByStrategy(boss_exp)
            )
            .withAttackGenerator(
                MonsterAttackGenerator().withAttackPool(
                    [
                        config.get_boss_prizes(index).get_attack()
                        for index in range(config.get_boss_prize_pool_size())
                    ]
                )
            )
        )
        return Game.create_new(generator, self._events, self._console)


class LoadGameCommand(ICommand):
    def __init__(self, path: Path, events: Queue[IEvent], console: IModelSubscriber):
        self._path = path
        self._events = events
        self._console = console

    def execute(self) -> Game:
        """Restore a game from a file."""
        return GameLoader.load_from_file(self._path, self._events, self._console)


class SaveGameCommand(ICommand):
    def __init__(self, game: Game, path: Path):
        self._game = game
        self._path = path

    def execute(self) -> None:
        """Save a game to a file."""
        GameLoader.save_to_file(self._game, self._path)


class RunGameCommand(ICommand):
    def __init__(self, game: Game):
        self._game = game

    def execute(self) -> None:
        """Run the game loop."""
        self._game.run_game()
