import json
from dataclasses import asdict
from queue import Queue
from typing import cast
from unittest.mock import MagicMock, patch

import pytest

from game import ActorParams
from generation import CommonLevelGenerator, MonsterParamsGenerator, MonsterStrategyGenerator
from hero import Hero
from map import MapBuilder
from monster_strategies.copying_monster_strategy import CopyingMonsterStrategy
from monster_strategies.cowardly_monster_strategy import CowardlyMonsterStrategy
from monster_strategies.passive_monster_strategy import PassiveMonsterStrategy
from monsters import Monster
from monsters.confusing_decorator import ConfusingDecorator
from monsters.monster_action import MonsterAction
from play_cycle import IModelSubscriber
from positioning import Direction, IMap, Position
from serializing.actor_loader import IActorLoader
from serializing.generator_loader import RandomLevelGeneratorLoader
from serializing.save_data import SaveDataCodec


def make_map():
    hero = Hero(ActorParams(20, 0, 1, 1), Position(0, 1), [], Queue(), 0, 100, 1.5)
    builder = MapBuilder(3, 3)
    builder.add_hero(hero)
    game_map = builder.to_map(MagicMock(spec=IModelSubscriber))
    return game_map, hero


def test_passive_monster_remains_in_place():
    game_map, hero = make_map()
    monster = Monster(
        ActorParams(10, 0, 1, 2), Position(1, 1), game_map, PassiveMonsterStrategy(), 8
    )
    game_map.add_object(monster)
    with patch("monster_strategies.passive_monster_strategy.random.choice", return_value=None):
        monster.step()
    assert monster.get_position() == Position(1, 1)
    assert hero.get_params().health == 20


def test_coward_moves_away_and_stops_at_boundary():
    game_map, hero = make_map()
    monster = Monster(
        ActorParams(10, 0, 1, 3), Position(1, 1), game_map, CowardlyMonsterStrategy(), 12
    )
    game_map.add_object(monster)
    with patch("monster_strategies.cowardly_monster_strategy.random.random", return_value=0.5):
        monster.step()
    assert monster.get_position() == Position(2, 0)
    assert hero.get_params().health == 20


def test_coward_stays_when_escape_is_blocked():
    game_map, _ = make_map()
    monster = Monster(
        ActorParams(10, 0, 1, 1), Position(2, 1), game_map, CowardlyMonsterStrategy(), 12
    )
    game_map.add_object(monster)
    game_map.get_cells()[2].make_wall()
    game_map.get_cells()[8].make_wall()
    with patch("monster_strategies.cowardly_monster_strategy.random.random", return_value=0.5):
        monster.step()
    assert monster.get_position() == Position(2, 1)


@pytest.mark.parametrize("strategy", [PassiveMonsterStrategy(), CowardlyMonsterStrategy()])
def test_strategy_and_confusion_survive_actor_save(strategy):
    game_map, _ = make_map()
    monster = Monster(ActorParams(10, 0, 1, 1), Position(1, 1), game_map, strategy, 12)
    restored = IActorLoader.load_from(
        IActorLoader.save_to(ConfusingDecorator(monster, 2)), Queue(), game_map
    )
    assert isinstance(restored, ConfusingDecorator)
    assert restored.get_remaining_turns() == 2
    assert type(restored.get_strategy()) is type(strategy)
    assert type(
        RandomLevelGeneratorLoader._load_strategy(
            RandomLevelGeneratorLoader._save_strategy(strategy)
        )
    ) is type(strategy)


def test_parameters_are_selected_by_strategy_and_scaled():
    generator = (
        MonsterParamsGenerator()
        .withParamsPool([])
        .withParamsByStrategy({"passive": ActorParams(8, 2, 1, 2)})
        .withSectionNumber(2)
        .withStrategyName("passive")
    )
    params = generator.build()
    assert (params.health, params.defence, params.attack, params.speed) == (16, 4, 2, 2)


def test_generator_mapping_and_strategies_survive_save():
    params = (
        MonsterParamsGenerator()
        .withParamsPool([ActorParams(8, 2, 1, 1), ActorParams(6, 0, 1, 2)])
        .withParamsByStrategy(
            {"passive": ActorParams(8, 2, 1, 1), "cowardly": ActorParams(6, 0, 1, 2)}
        )
    )
    strategies = (
        MonsterStrategyGenerator()
        .withStrategiesPool([PassiveMonsterStrategy(), CowardlyMonsterStrategy()])
        .withExpByStrategy({"passive": 8, "cowardly": 12})
    )
    generator = (
        CommonLevelGenerator()
        .withMapSize(20, 12)
        .withHallwayWidthRange((2, 3))
        .withCornerSizeRange((1, 2))
        .withEnemiesRange((1, 2))
        .withParametersGenerator(params)
        .withStrategyGenerator(strategies)
    )
    saved = RandomLevelGeneratorLoader.save_to(generator)
    decoded = SaveDataCodec._generator(
        json.loads(json.dumps(SaveDataCodec._omit_none(asdict(saved))))
    )
    restored = RandomLevelGeneratorLoader.load_from(decoded)
    assert isinstance(restored, CommonLevelGenerator)
    params_gen = cast(MonsterParamsGenerator, restored.params_gen)
    strategy_gen = cast(MonsterStrategyGenerator, restored.strategy_gen)
    mapping = params_gen.params_by_strategy
    assert mapping is not None
    assert (mapping["passive"].health, mapping["cowardly"].speed) == (8, 2)
    assert strategy_gen.strategies_pool is not None
    assert [type(strategy) for strategy in strategy_gen.strategies_pool] == [
        PassiveMonsterStrategy,
        CowardlyMonsterStrategy,
    ]


def test_legacy_index_mapping_is_loaded():
    from serializing.save_data import GeneratorData, LevelGeneratorType, ParamsData, RangeData

    data = GeneratorData(
        type=LevelGeneratorType.COMMON,
        width=20,
        height=12,
        params_pool=[ParamsData(8, 2, 1, 1)],
        strategies_pool=[],
        params_by_strategy={"passive": 0},
        hallway_width_range=RangeData(2, 3),
        corner_size_range=RangeData(1, 2),
        enemies_range=RangeData(1, 2),
    )
    restored = RandomLevelGeneratorLoader.load_from(data)
    assert isinstance(restored, CommonLevelGenerator)
    assert restored.params_gen is not None
    assert restored.params_gen.withSectionNumber(1).withStrategyName("passive").build().health == 8


def test_strategy_name_is_required_when_parameters_are_mapped():
    generator = (
        MonsterParamsGenerator()
        .withParamsByStrategy({"passive": ActorParams(8, 2, 1, 1)})
        .withSectionNumber(1)
    )
    with pytest.raises(ValueError, match="strategy name"):
        generator.build()


def test_passive_monster_moves_to_a_free_cell_without_attacking():
    from positioning import Direction

    game_map, hero = make_map()
    monster = Monster(
        ActorParams(10, 0, 5, 1), Position(1, 1), game_map, PassiveMonsterStrategy(), 8
    )
    game_map.add_object(monster)

    def choose_direction(options):
        assert Direction.LEFT not in options
        return Direction.RIGHT

    with patch(
        "monster_strategies.passive_monster_strategy.random.choice", side_effect=choose_direction
    ):
        monster.step()
    assert monster.get_position() == Position(2, 1)
    assert hero.get_params().health == 20


def test_coward_can_skip_turn_even_when_escape_is_available():
    game_map, _ = make_map()
    monster = Monster(
        ActorParams(10, 0, 1, 2), Position(1, 1), game_map, CowardlyMonsterStrategy(), 12
    )
    game_map.add_object(monster)
    with patch("monster_strategies.cowardly_monster_strategy.random.random", return_value=0.49):
        monster.step()
    assert monster.get_position() == Position(1, 1)


@pytest.mark.parametrize("probability", [-0.1, 1.1, float("nan")])
def test_copying_strategy_rejects_invalid_probability(probability):
    with pytest.raises(ValueError, match="Copying probability"):
        CopyingMonsterStrategy(probability)


@pytest.mark.parametrize(
    "probability,random_value,expected",
    [(0, 0, False), (1, 0.999, True), (0.4, 0.39, True), (0.4, 0.4, False)],
)
def test_copying_strategy_marks_each_movement_with_probability(probability, random_value, expected):
    game_map = MagicMock(spec=IMap)
    game_map.find_path_to_hero.return_value = [Direction.RIGHT]
    with patch(
        "monster_strategies.copying_monster_strategy.random.random", return_value=random_value
    ):
        actions = CopyingMonsterStrategy(probability).action(
            game_map, Position(0, 0), Position(2, 0), None, 1, 10
        )

    assert [action.is_copying() for action in actions] == [expected]


def test_copying_strategy_follows_simple_path():
    game_map = MagicMock(spec=IMap)
    game_map.find_path_to_hero.return_value = [Direction.RIGHT, Direction.UP]
    with patch("monster_strategies.copying_monster_strategy.random.random", return_value=0.5):
        actions = CopyingMonsterStrategy(0).action(
            game_map, Position(0, 0), Position(1, 1), None, 2, 10
        )

    assert [action.get_direction() for action in actions] == [Direction.RIGHT, Direction.UP]
    game_map.find_path_to_hero.assert_called_once_with(Position(0, 0))


def test_copying_strategy_draws_independently_for_each_movement():
    game_map = MagicMock(spec=IMap)
    game_map.find_path_to_hero.return_value = [Direction.RIGHT, Direction.UP]
    with patch("monster_strategies.copying_monster_strategy.random.random", side_effect=[0.2, 0.8]):
        actions = CopyingMonsterStrategy(0.5).action(
            game_map, Position(0, 0), Position(1, 1), None, 2, 10
        )

    assert [action.is_copying() for action in actions] == [True, False]


def test_copying_strategy_returns_no_actions_without_a_path():
    game_map = MagicMock(spec=IMap)
    game_map.find_path_to_hero.return_value = []
    with patch("monster_strategies.copying_monster_strategy.random.random") as random_value:
        actions = CopyingMonsterStrategy(1).action(
            game_map, Position(0, 0), Position(2, 0), None, 1, 10
        )

    assert actions == []
    random_value.assert_not_called()


def test_copying_action_requires_a_movement_direction():
    with pytest.raises(ValueError, match="movement direction"):
        MonsterAction(None, copying=True)
