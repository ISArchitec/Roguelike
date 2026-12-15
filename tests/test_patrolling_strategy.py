from dataclasses import replace
from queue import Queue
from unittest.mock import MagicMock

import pytest

from game import ActorParams
from generation import CommonLevelGenerator, MonsterParamsGenerator, MonsterStrategyGenerator
from generation.monster_factory import QueueMonsterFactory
from monster_strategies.patrolling_monster_strategy import PatrollingMonsterStrategy
from monster_strategies.simple_monster_strategy import SimpleMonsterStrategy
from monster_strategies.stateful_states import CowardlyState, NormalState, PatrollingState
from monster_strategies.stateful_strategy import StatefulStrategy
from monsters import Monster
from positioning import Direction, IMap, Position
from serializing.actor_loader import IActorLoader
from serializing.generator_loader import RandomLevelGeneratorLoader
from serializing.save_data import StateType


@pytest.mark.parametrize(
    "distance,speed,expected",
    [
        (4, 1, [Direction.LEFT]),
        (4, 2, [Direction.LEFT, Direction.LEFT]),
        (4, 3, [Direction.LEFT, Direction.LEFT]),
        (3, 2, [Direction.LEFT]),
        (2, 2, []),
    ],
)
def test_patrolling_approaches_only_to_two_cells(distance, speed, expected):
    game_map = MagicMock(spec=IMap)
    game_map.is_free.return_value = True
    game_map.find_path_to_hero.return_value = [Direction.LEFT] * distance

    actions = PatrollingMonsterStrategy().action(
        game_map, Position(distance, 1), Position(0, 1), None, speed, 6
    )

    assert [action.get_direction() for action in actions] == expected
    assert all(not action.is_copying() for action in actions)


def test_patrolling_retreats_when_adjacent_to_hero():
    game_map = MagicMock(spec=IMap)
    game_map.is_free.return_value = True

    actions = PatrollingMonsterStrategy().action(
        game_map, Position(1, 1), Position(0, 1), None, 2, 6
    )

    assert [action.get_direction() for action in actions] == [Direction.DOWN]


def test_patrolling_stays_adjacent_when_escape_is_blocked():
    game_map = MagicMock(spec=IMap)
    game_map.is_free.return_value = False

    actions = PatrollingMonsterStrategy().action(
        game_map, Position(1, 1), Position(0, 1), None, 2, 6
    )

    assert actions == []


def test_patrolling_stops_before_a_blocked_cell():
    game_map = MagicMock(spec=IMap)
    game_map.find_path_to_hero.return_value = [Direction.LEFT, Direction.LEFT, Direction.LEFT]
    game_map.is_free.side_effect = [True, False]

    actions = PatrollingMonsterStrategy().action(
        game_map, Position(4, 1), Position(0, 1), None, 3, 6
    )

    assert [action.get_direction() for action in actions] == [Direction.LEFT]


def test_patrolling_does_not_move_without_a_path():
    game_map = MagicMock(spec=IMap)
    game_map.find_path_to_hero.return_value = []

    actions = PatrollingMonsterStrategy().action(
        game_map, Position(4, 1), Position(0, 1), None, 2, 6
    )

    assert actions == []


def test_patrolling_does_not_move_with_zero_speed():
    game_map = MagicMock(spec=IMap)

    actions = PatrollingMonsterStrategy().action(
        game_map, Position(4, 1), Position(0, 1), None, 0, 6
    )

    assert actions == []
    game_map.find_path_to_hero.assert_not_called()


@pytest.mark.parametrize("health", [5, 6, 7])
def test_cowardly_state_enters_patrol_while_recovering(health):
    state = CowardlyState(SimpleMonsterStrategy())

    assert isinstance(state.next(health), PatrollingState)


@pytest.mark.parametrize("health", [5, 7])
def test_patrolling_state_stays_in_patrol_below_upper_barrier(health):
    state = PatrollingState(SimpleMonsterStrategy())

    assert state.next(health) is state


def test_patrolling_state_returns_to_cowardly_below_lower_barrier():
    state = PatrollingState(SimpleMonsterStrategy())

    assert isinstance(state.next(4), CowardlyState)


def test_patrolling_state_returns_to_normal_at_upper_barrier():
    state = PatrollingState(SimpleMonsterStrategy())

    assert isinstance(state.next(8), NormalState)


def test_patrolling_state_moves_without_entering_heros_neighborhood():
    game_map = MagicMock(spec=IMap)
    game_map.find_path_to_hero.return_value = [Direction.LEFT, Direction.LEFT, Direction.LEFT]
    game_map.is_free.return_value = True

    actions = PatrollingState(SimpleMonsterStrategy()).action(
        game_map, Position(3, 1), Position(0, 1), None, 2, 6
    )

    assert [action.get_direction() for action in actions] == [Direction.LEFT]


def test_new_monsters_get_independent_stateful_strategies():
    prototype = StatefulStrategy(SimpleMonsterStrategy())
    strategies = MonsterStrategyGenerator().withStrategiesPool([prototype])
    strategies.withExpByStrategy({"simple": 10})
    params = MonsterParamsGenerator().withParamsPool([ActorParams(10, 0, 1, 1)])
    factory = QueueMonsterFactory()
    game_map = MagicMock(spec=IMap)
    first = factory.create_monster(Position(1, 1), game_map, 1, params, strategies)
    second = factory.create_monster(Position(2, 1), game_map, 1, params, strategies)

    assert first.get_strategy() is not second.get_strategy()


def test_new_monsters_do_not_share_recovery_state():
    strategies = (
        MonsterStrategyGenerator()
        .withStrategiesPool([StatefulStrategy(SimpleMonsterStrategy())])
        .withExpByStrategy({"simple": 10})
    )
    params = MonsterParamsGenerator().withParamsPool([ActorParams(10, 0, 1, 1)])
    factory = QueueMonsterFactory()
    game_map = MagicMock(spec=IMap)
    game_map.find_path_to_hero.return_value = [Direction.LEFT]
    game_map.is_free.return_value = False
    first = factory.create_monster(Position(1, 1), game_map, 1, params, strategies)
    second = factory.create_monster(Position(2, 1), game_map, 1, params, strategies)

    first.get_strategy().action(game_map, Position(1, 1), Position(0, 1), None, 1, 4)
    actions = second.get_strategy().action(game_map, Position(2, 1), Position(0, 1), None, 1, 6)

    assert [action.get_direction() for action in actions] == [Direction.LEFT]


def test_strategy_generator_returns_independent_stateful_strategies():
    strategies = (
        MonsterStrategyGenerator()
        .withStrategiesPool([StatefulStrategy(SimpleMonsterStrategy())])
        .withExpByStrategy({"simple": 10})
    )

    first, _ = strategies.build()
    second, _ = strategies.build()

    assert first is not second


def test_actor_save_restores_patrol_after_recovery():
    game_map = MagicMock(spec=IMap)
    game_map.find_path_to_hero.return_value = [Direction.LEFT]
    game_map.is_free.return_value = True
    strategy = StatefulStrategy(SimpleMonsterStrategy())
    strategy.action(game_map, Position(1, 1), Position(0, 1), None, 1, 4)
    strategy.action(game_map, Position(1, 1), Position(0, 1), None, 1, 6)
    monster = Monster(ActorParams(6, 0, 1, 1), Position(1, 1), game_map, strategy, 10)

    restored = IActorLoader.load_from(IActorLoader.save_to(monster), Queue(), game_map)
    assert isinstance(restored, Monster)
    actions = restored.get_strategy().action(game_map, Position(1, 1), Position(0, 1), None, 1, 6)

    assert [action.get_direction() for action in actions] == [Direction.DOWN]


def test_actor_save_keeps_normal_behavior_without_prior_flight():
    game_map = MagicMock(spec=IMap)
    game_map.find_path_to_hero.return_value = [Direction.LEFT]
    monster = Monster(
        ActorParams(6, 0, 1, 1),
        Position(1, 1),
        game_map,
        StatefulStrategy(SimpleMonsterStrategy()),
        10,
    )

    restored = IActorLoader.load_from(IActorLoader.save_to(monster), Queue(), game_map)
    assert isinstance(restored, Monster)
    actions = restored.get_strategy().action(game_map, Position(1, 1), Position(0, 1), None, 1, 6)

    assert [action.get_direction() for action in actions] == [Direction.LEFT]


def test_standalone_patrolling_strategy_survives_actor_save_and_load():
    game_map = MagicMock(spec=IMap)
    monster = Monster(
        ActorParams(6, 0, 1, 1), Position(1, 1), game_map, PatrollingMonsterStrategy(), 10
    )

    restored = IActorLoader.load_from(IActorLoader.save_to(monster), Queue(), game_map)

    assert isinstance(restored, Monster)
    assert isinstance(restored.get_strategy(), PatrollingMonsterStrategy)


def test_non_stateful_strategy_rejects_saved_state():
    game_map = MagicMock(spec=IMap)
    monster = Monster(
        ActorParams(6, 0, 1, 1), Position(1, 1), game_map, PatrollingMonsterStrategy(), 10
    )
    saved = replace(IActorLoader.save_to(monster), stateful_state=StateType.PATROLLING)

    with pytest.raises(ValueError, match="Unexpected stateful strategy state"):
        IActorLoader.load_from(saved, Queue(), game_map)


def test_standalone_patrolling_strategy_survives_generator_round_trip():
    strategies = (
        MonsterStrategyGenerator()
        .withStrategiesPool([PatrollingMonsterStrategy()])
        .withExpByStrategy({"patrolling": 10})
    )
    generator = (
        CommonLevelGenerator()
        .withMapSize(20, 12)
        .withHallwayWidthRange((2, 3))
        .withCornerSizeRange((1, 2))
        .withEnemiesRange((1, 2))
        .withParametersGenerator(MonsterParamsGenerator().withParamsPool([ActorParams(8, 2, 1, 1)]))
        .withStrategyGenerator(strategies)
    )

    restored = RandomLevelGeneratorLoader.load_from(RandomLevelGeneratorLoader.save_to(generator))

    assert isinstance(restored, CommonLevelGenerator)
    assert isinstance(restored.strategy_gen.strategies_pool[0], PatrollingMonsterStrategy)
