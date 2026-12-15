from dataclasses import replace
from queue import Queue
from unittest.mock import MagicMock, patch

import pytest

from game import ActorParams
from monster_strategies.passive_monster_strategy import PassiveMonsterStrategy
from monster_strategies.simple_monster_strategy import SimpleMonsterStrategy
from monster_strategies.stateful_strategy import StatefulStrategy
from monsters import Monster
from monsters.confusing_decorator import ConfusingDecorator
from positioning import IMap, Position
from serializing.actor_loader import IActorLoader


def make_damaged_monster(strategy=None):
    game_map = MagicMock(spec=IMap)
    game_map.get_hero_position.return_value = Position(0, 1)
    game_map.is_free.return_value = False
    game_map.find_path_to_hero.return_value = []
    monster = Monster(
        ActorParams(8, 0, 1, 1),
        Position(1, 1),
        game_map,
        strategy or StatefulStrategy(SimpleMonsterStrategy()),
        10,
    )
    with patch("monsters.monster.randint", return_value=8):
        monster.interact(4)
    return monster, game_map


@pytest.mark.parametrize(
    "strategy",
    [SimpleMonsterStrategy(), PassiveMonsterStrategy(), StatefulStrategy(SimpleMonsterStrategy())],
)
def test_monster_recovers_on_every_third_turn_for_any_strategy(strategy):
    monster, _ = make_damaged_monster(strategy)

    health = []
    for _ in range(7):
        monster.step()
        health.append(monster.get_params().health)

    assert health == [4, 4, 5, 5, 5, 6, 6]


def test_stateful_monster_enters_patrol_after_third_turn_recovery():
    monster, _ = make_damaged_monster()
    strategy = monster.get_strategy()
    assert isinstance(strategy, StatefulStrategy)

    for _ in range(4):
        monster.step()

    assert (monster.get_params().health, strategy.get_state_name()) == (5, "patrolling")


def test_recovery_never_exceeds_initial_health():
    monster, _ = make_damaged_monster(SimpleMonsterStrategy())

    for _ in range(15):
        monster.step()

    assert monster.get_params().health == 8


def test_full_health_does_not_reset_turn_counter():
    game_map = MagicMock(spec=IMap)
    game_map.get_hero_position.return_value = Position(0, 1)
    game_map.find_path_to_hero.return_value = []
    monster = Monster(
        ActorParams(8, 0, 1, 1), Position(1, 1), game_map, SimpleMonsterStrategy(), 10
    )
    monster.step()
    monster.step()
    with patch("monsters.monster.randint", return_value=8):
        monster.interact(4)

    monster.step()

    assert monster.get_params().health == 5


def test_damage_does_not_reset_turn_counter():
    monster, _ = make_damaged_monster(SimpleMonsterStrategy())
    monster.step()
    monster.step()
    with patch("monsters.monster.randint", return_value=4):
        monster.interact(1)

    monster.step()

    assert monster.get_params().health == 4


def test_confusion_pauses_recovery_turn_counter():
    monster, _ = make_damaged_monster(SimpleMonsterStrategy())
    confused = ConfusingDecorator(monster, 2)

    confused.step()
    confused.step()
    monster.step()

    assert monster.get_params().health == 4


def test_monster_clone_keeps_health_ceiling_and_recovery_phase():
    monster, _ = make_damaged_monster(SimpleMonsterStrategy())
    monster.step()
    monster.step()

    clone = monster.clone()
    assert isinstance(clone, Monster)
    clone.step()

    assert (clone.get_params().health, clone.get_max_health()) == (5, 8)


def test_actor_round_trip_keeps_recovery_phase_and_health_ceiling():
    monster, game_map = make_damaged_monster(SimpleMonsterStrategy())
    monster.step()
    monster.step()

    restored = IActorLoader.load_from(IActorLoader.save_to(monster), Queue(), game_map)
    assert isinstance(restored, Monster)
    restored.step()

    assert (restored.get_params().health, restored.get_max_health()) == (5, 8)


def test_legacy_actor_without_recovery_phase_starts_counter_at_zero():
    monster, game_map = make_damaged_monster(SimpleMonsterStrategy())
    monster.step()
    monster.step()
    saved = replace(IActorLoader.save_to(monster), recovery_turns=None)

    restored = IActorLoader.load_from(saved, Queue(), game_map)
    assert isinstance(restored, Monster)
    health = []
    for _ in range(3):
        restored.step()
        health.append(restored.get_params().health)

    assert health == [4, 4, 5]


def test_legacy_stateful_actor_without_max_health_recovers_to_upper_barrier():
    monster, game_map = make_damaged_monster()
    saved = replace(IActorLoader.save_to(monster), max_health=None)

    restored = IActorLoader.load_from(saved, Queue(), game_map)
    assert isinstance(restored, Monster)
    for _ in range(12):
        restored.step()

    assert (restored.get_params().health, restored.get_max_health()) == (8, 8)


def test_legacy_ordinary_actor_without_max_health_recovers_toward_eight_hp():
    monster, game_map = make_damaged_monster(SimpleMonsterStrategy())
    saved = replace(IActorLoader.save_to(monster), max_health=None)

    restored = IActorLoader.load_from(saved, Queue(), game_map)
    assert isinstance(restored, Monster)
    for _ in range(3):
        restored.step()

    assert (restored.get_params().health, restored.get_max_health()) == (5, 8)


@pytest.mark.parametrize("recovery_turns", [-1, 3])
def test_actor_loader_rejects_invalid_recovery_phase(recovery_turns):
    monster, game_map = make_damaged_monster()
    saved = replace(IActorLoader.save_to(monster), recovery_turns=recovery_turns)

    with pytest.raises(ValueError, match="Invalid monster recovery turns"):
        IActorLoader.load_from(saved, Queue(), game_map)


@pytest.mark.parametrize("max_health", [0, 3])
def test_actor_loader_rejects_invalid_max_health(max_health):
    monster, game_map = make_damaged_monster()
    saved = replace(IActorLoader.save_to(monster), max_health=max_health)

    with pytest.raises(ValueError, match="Invalid monster max health"):
        IActorLoader.load_from(saved, Queue(), game_map)


@pytest.mark.parametrize("recovery_turns", [-1, 3])
def test_monster_rejects_invalid_initial_recovery_phase(recovery_turns):
    with pytest.raises(ValueError, match="Invalid monster recovery turns"):
        Monster(
            ActorParams(8, 0, 1, 1),
            Position(1, 1),
            MagicMock(spec=IMap),
            SimpleMonsterStrategy(),
            10,
            recovery_turns=recovery_turns,
        )


@pytest.mark.parametrize("max_health", [0, 7])
def test_monster_rejects_initial_max_health_below_current_health(max_health):
    with pytest.raises(ValueError, match="Invalid monster max health"):
        Monster(
            ActorParams(8, 0, 1, 1),
            Position(1, 1),
            MagicMock(spec=IMap),
            SimpleMonsterStrategy(),
            10,
            max_health=max_health,
        )
