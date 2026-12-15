from dataclasses import replace
from queue import Queue
from unittest.mock import MagicMock, patch

import pytest

from game import ActorParams, IAreaAttack
from generation import CommonLevelGenerator, MonsterParamsGenerator, MonsterStrategyGenerator
from hero import Hero
from map import MapBuilder
from monster_strategies.copying_monster_strategy import CopyingMonsterStrategy
from monster_strategies.cowardly_monster_strategy import CowardlyMonsterStrategy
from monster_strategies.simple_monster_strategy import SimpleMonsterStrategy
from monster_strategies.stateful_states import CowardlyState, NormalState, PatrollingState
from monster_strategies.stateful_strategy import StatefulStrategy
from monsters import BossMonster, Monster
from monsters.monster_action import MonsterAction
from monsters.monster_strategy_interface import IMonsterStrategy
from play_cycle import IModelSubscriber
from positioning import Direction, IMap, Position
from serializing.actor_loader import IActorLoader
from serializing.generator_loader import RandomLevelGeneratorLoader
from serializing.save_data import StrategyType


def test_stateful_delegates_normal_action_at_health_threshold():
    normal = MagicMock(spec=IMonsterStrategy)
    actions = [MonsterAction(Direction.RIGHT)]
    normal.action.return_value = actions
    game_map = MagicMock(spec=IMap)
    monster_position = Position(1, 1)
    hero_position = Position(2, 1)

    result = StatefulStrategy(normal).action(game_map, monster_position, hero_position, None, 2, 5)

    assert result is actions
    normal.action.assert_called_once_with(game_map, monster_position, hero_position, None, 2, 5)


def test_stateful_patrols_before_resuming_normal_behavior_after_fleeing():
    normal = MagicMock(spec=IMonsterStrategy)
    normal.action.return_value = [MonsterAction(Direction.RIGHT)]
    game_map = MagicMock(spec=IMap)
    game_map.is_free.return_value = False
    strategy = StatefulStrategy(normal)

    actions = [
        strategy.action(game_map, Position(1, 1), Position(2, 1), None, 1, health)
        for health in (5, 4, 5, 8)
    ]

    assert [[action.get_direction() for action in turn] for turn in actions] == [
        [Direction.RIGHT],
        [],
        [],
        [Direction.RIGHT],
    ]
    assert normal.action.call_count == 2


def test_stateful_continues_fleeing_while_health_remains_low():
    normal = MagicMock(spec=IMonsterStrategy)
    game_map = MagicMock(spec=IMap)
    game_map.is_free.return_value = False
    strategy = StatefulStrategy(normal)

    actions = [
        strategy.action(game_map, Position(1, 1), Position(2, 1), None, 1, health)
        for health in (4, 3)
    ]

    assert actions == [[], []]
    normal.action.assert_not_called()


def test_stateful_flees_without_cowardly_random_turn_skip():
    game_map = MagicMock(spec=IMap)
    game_map.is_free.return_value = True
    strategy = StatefulStrategy(SimpleMonsterStrategy())

    with patch("monster_strategies.cowardly_monster_strategy.random.random", return_value=0):
        actions = strategy.action(game_map, Position(1, 1), Position(2, 1), None, 1, 4)

    assert [action.get_direction() for action in actions] == [Direction.DOWN]


def test_monster_step_passes_five_health_to_normal_strategy_on_real_map():
    hero = Hero(ActorParams(20, 0, 1, 1), Position(0, 1), [], Queue(), 0, 100, 1.5)
    builder = MapBuilder(3, 3)
    builder.add_hero(hero)
    game_map = builder.to_map(MagicMock(spec=IModelSubscriber))
    normal = MagicMock(spec=IMonsterStrategy)
    normal.action.return_value = []
    monster = Monster(
        ActorParams(5, 0, 1, 1), Position(1, 1), game_map, StatefulStrategy(normal), 10
    )
    game_map.add_object(monster)

    monster.step()

    normal.action.assert_called_once_with(game_map, Position(1, 1), Position(0, 1), None, 1, 5)
    assert monster.get_position() == Position(1, 1)


def test_boss_step_passes_health_to_stateful_normal_strategy():
    game_map = MagicMock(spec=IMap)
    game_map.get_hero_position.return_value = Position(0, 1)
    normal = MagicMock(spec=IMonsterStrategy)
    normal.action.return_value = []
    attack = MagicMock(spec=IAreaAttack)
    boss = BossMonster(
        ActorParams(5, 0, 1, 1),
        Position(1, 1),
        game_map,
        StatefulStrategy(normal),
        attack,
        10,
    )

    boss.step()

    normal.action.assert_called_once_with(game_map, Position(1, 1), Position(0, 1), attack, 1, 5)


def test_stateful_rejects_nested_normal_strategy():
    with pytest.raises(ValueError, match="Nested stateful"):
        StatefulStrategy(StatefulStrategy(SimpleMonsterStrategy()))


def test_stateful_rejects_unknown_initial_state():
    with pytest.raises(ValueError, match="Invalid stateful strategy state"):
        StatefulStrategy(SimpleMonsterStrategy(), "unknown")


def test_normal_state_stays_normal_at_health_threshold():
    state = NormalState(SimpleMonsterStrategy())

    assert state.next(5) is state


def test_normal_state_switches_to_cowardly_below_threshold():
    state = NormalState(SimpleMonsterStrategy())

    assert isinstance(state.next(4), CowardlyState)


def test_cowardly_state_stays_cowardly_below_threshold():
    state = CowardlyState(SimpleMonsterStrategy())

    assert state.next(4) is state


def test_cowardly_state_switches_to_patrolling_at_lower_threshold():
    state = CowardlyState(SimpleMonsterStrategy())

    assert isinstance(state.next(5), PatrollingState)


def test_cowardly_state_switches_to_normal_at_upper_threshold():
    state = CowardlyState(SimpleMonsterStrategy())

    assert isinstance(state.next(8), NormalState)


def test_normal_state_passes_health_to_normal_strategy():
    normal = MagicMock(spec=IMonsterStrategy)
    actions = [MonsterAction(Direction.RIGHT)]
    normal.action.return_value = actions
    game_map = MagicMock(spec=IMap)
    monster_position = Position(1, 1)
    hero_position = Position(2, 1)

    result = NormalState(normal).action(game_map, monster_position, hero_position, None, 2, 7)

    assert result is actions
    normal.action.assert_called_once_with(game_map, monster_position, hero_position, None, 2, 7)


def test_cowardly_state_flees_even_when_regular_coward_would_skip():
    game_map = MagicMock(spec=IMap)
    game_map.is_free.return_value = True

    with patch("monster_strategies.cowardly_monster_strategy.random.random", return_value=0):
        actions = CowardlyState(SimpleMonsterStrategy()).action(
            game_map, Position(1, 1), Position(2, 1), None, 1, 4
        )

    assert [action.get_direction() for action in actions] == [Direction.DOWN]


def test_flee_does_not_move_with_zero_speed():
    game_map = MagicMock(spec=IMap)

    assert CowardlyMonsterStrategy().flee(game_map, Position(1, 1), Position(2, 1), 0) == []
    game_map.is_free.assert_not_called()


def test_flee_stops_when_escape_cells_are_blocked():
    game_map = MagicMock(spec=IMap)
    game_map.is_free.return_value = False

    actions = CowardlyMonsterStrategy().flee(game_map, Position(1, 1), Position(2, 1), 2)

    assert actions == []


def test_flee_moves_once_per_speed_point_when_space_is_available():
    game_map = MagicMock(spec=IMap)
    game_map.is_free.return_value = True

    actions = CowardlyMonsterStrategy().flee(game_map, Position(1, 1), Position(2, 1), 2)

    assert [action.get_direction() for action in actions] == [Direction.DOWN, Direction.DOWN]


@pytest.mark.parametrize("probability", [0, 0.6, 1])
def test_stateful_copying_actor_survives_save_and_load(probability):
    game_map = MagicMock(spec=IMap)
    monster = Monster(
        ActorParams(10, 0, 1, 1),
        Position(1, 1),
        game_map,
        StatefulStrategy(CopyingMonsterStrategy(probability)),
        10,
    )

    restored = IActorLoader.load_from(IActorLoader.save_to(monster), Queue(), game_map)

    assert isinstance(restored, Monster)
    strategy = restored.get_strategy()
    normal = strategy.get_normal_strategy() if isinstance(strategy, StatefulStrategy) else None
    assert isinstance(normal, CopyingMonsterStrategy) and normal.get_probability() == probability


@pytest.mark.parametrize(
    "normal, probability", [(SimpleMonsterStrategy(), None), (CopyingMonsterStrategy(0.6), 0.6)]
)
def test_stateful_generator_pool_survives_save_and_load(normal, probability):
    strategies = (
        MonsterStrategyGenerator()
        .withStrategiesPool([StatefulStrategy(normal)])
        .withExpByStrategy({normal.get_name(): 10})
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
    restored_strategy = restored.strategy_gen.strategies_pool[0]
    restored_normal = (
        restored_strategy.get_normal_strategy()
        if isinstance(restored_strategy, StatefulStrategy)
        else None
    )
    actual_probability = (
        restored_normal.get_probability()
        if isinstance(restored_normal, CopyingMonsterStrategy)
        else None
    )
    assert (type(restored_normal), actual_probability) == (type(normal), probability)


def test_stateful_generator_mixed_pool_preserves_strategy_parameters():
    strategies = (
        MonsterStrategyGenerator()
        .withStrategiesPool(
            [SimpleMonsterStrategy(), StatefulStrategy(CopyingMonsterStrategy(0.7))]
        )
        .withExpByStrategy({"simple": 10, "copying": 10})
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
    pool = restored.strategy_gen.strategies_pool
    second = pool[1]
    normal = second.get_normal_strategy() if isinstance(second, StatefulStrategy) else None

    probability = normal.get_probability() if isinstance(normal, CopyingMonsterStrategy) else None
    assert (type(pool[0]), type(normal), probability) == (
        SimpleMonsterStrategy,
        CopyingMonsterStrategy,
        0.7,
    )


def test_generator_rejects_mismatched_normal_strategy_list():
    strategies = MonsterStrategyGenerator().withStrategiesPool([SimpleMonsterStrategy()])
    generator = (
        CommonLevelGenerator()
        .withMapSize(20, 12)
        .withHallwayWidthRange((2, 3))
        .withCornerSizeRange((1, 2))
        .withEnemiesRange((1, 2))
        .withParametersGenerator(MonsterParamsGenerator().withParamsPool([ActorParams(8, 2, 1, 1)]))
        .withStrategyGenerator(strategies)
    )
    saved = replace(RandomLevelGeneratorLoader.save_to(generator), normal_strategies=[])

    with pytest.raises(ValueError, match="Invalid normal strategies"):
        RandomLevelGeneratorLoader.load_from(saved)


def test_generator_rejects_stateful_strategy_without_normal_strategy():
    strategies = MonsterStrategyGenerator().withStrategiesPool([SimpleMonsterStrategy()])
    generator = (
        CommonLevelGenerator()
        .withMapSize(20, 12)
        .withHallwayWidthRange((2, 3))
        .withCornerSizeRange((1, 2))
        .withEnemiesRange((1, 2))
        .withParametersGenerator(MonsterParamsGenerator().withParamsPool([ActorParams(8, 2, 1, 1)]))
        .withStrategyGenerator(strategies)
    )
    saved = replace(
        RandomLevelGeneratorLoader.save_to(generator), strategies_pool=[StrategyType.STATEFUL]
    )

    with pytest.raises(ValueError, match="normal strategy"):
        RandomLevelGeneratorLoader.load_from(saved)
