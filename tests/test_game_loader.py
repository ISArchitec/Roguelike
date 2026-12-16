import json
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from queue import Queue
from typing import cast
from unittest.mock import MagicMock, patch

import pytest

from area_attacks import CircleAttack, StraightAttack, WaveAttack
from bonuses import Certificate, IDCard, OneTimeBonus
from game import ActorParams
from generation import (
    BossLevelGenerator,
    CommonLevelGenerator,
    MonsterAttackGenerator,
    MonsterParamsGenerator,
    MonsterStrategyGenerator,
)
from hero import Hero
from map import Cell, Map
from monster_strategies.copying_monster_strategy import CopyingMonsterStrategy
from monster_strategies.simple_monster_strategy import SimpleMonsterStrategy
from monster_strategies.stateful_strategy import StatefulStrategy
from monsters import BossMonster, Monster
from play_cycle import GlobalConfig, IModelSubscriber
from play_cycle.game import Game
from positioning import Direction, Position
from serializing import GameLoader
from serializing.actor_loader import IActorLoader
from serializing.cell_object_loader import ICellObjectLoader
from serializing.save_data import SaveDataCodec


@pytest.fixture
def game():
    hero = Hero(
        ActorParams(20, 1, 4, 1),
        Position(0, 0),
        [OneTimeBonus(ActorParams(2, 0, 0, 0))],
        Queue(),
        0,
        100,
        1.5,
    )
    card = IDCard(CircleAttack(1, 5), 4, Position(0, 0), 8)
    hero.add_id_card(card)
    hero.use_id_card(0)
    hero.add_certificate(Certificate(ActorParams(0, 0, 1, 0)))
    cells = [Cell.create_new(Position(x, y)) for y in range(2) for x in range(3)]
    cells[0].add_cell_object(hero)
    cells[5].make_wall()
    console = MagicMock(spec=IModelSubscriber)
    game_map = Map.create_from(3, 2, cells, hero, console)
    hero.set_map(game_map)
    enemy = Monster(ActorParams(10, 0, 3, 1), Position(1, 0), game_map, SimpleMonsterStrategy(), 10)
    boss = BossMonster(
        ActorParams(15, 1, 3, 1),
        Position(2, 0),
        game_map,
        SimpleMonsterStrategy(),
        WaveAttack([3, 2]),
        10,
    )
    game_map.add_object(enemy)
    game_map.add_object(boss)
    params_gen = MonsterParamsGenerator().withParamsPool([ActorParams(10, 1, 3, 2)])
    strategy_gen = (
        MonsterStrategyGenerator()
        .withStrategiesPool([SimpleMonsterStrategy()])
        .withExpByStrategy({"simple": 10})
    )
    level_gen = (
        CommonLevelGenerator()
        .withMapSize(60, 40)
        .withHallwayWidthRange((3, 3))
        .withCornerSizeRange((2, 2))
        .withEnemiesRange((1, 2))
        .withParametersGenerator(params_gen)
        .withStrategyGenerator(strategy_gen)
    )
    return Game(
        1,
        level_gen,
        game_map,
        [enemy, boss],
        10,
        hero,
        console,
        2,
        1,
        False,
        False,
        datetime(2026, 1, 1, tzinfo=UTC),
    )


def _load(data, game):
    config = MagicMock(spec=GlobalConfig)
    config.is_save_actual.return_value = True
    with patch("play_cycle.game.GlobalConfig.get_instance", return_value=config):
        return GameLoader.load_from(data, Queue(), MagicMock(spec=IModelSubscriber))


def test_round_trip_preserves_shared_objects_and_inventory(game, tmp_path):
    path = tmp_path / "save.json"
    GameLoader.save_to_file(game, path)
    data = SaveDataCodec.file_from_dict(json.loads(path.read_text(encoding="utf-8"))).snapshot
    restored = _load(data, game)
    generator = restored.get_level_generator()
    assert isinstance(generator, CommonLevelGenerator)
    assert generator.legacy_progress
    assert generator.level_in_section == 1
    cells = restored.get_map().get_cells()
    hero, enemy, boss = restored.get_actors()
    assert isinstance(hero, Hero)
    assert [cell.get_object() for cell in cells[:3]] == [hero, enemy, boss]
    assert restored.get_map().get_hero() is hero
    assert restored.get_ticks() == 10
    assert restored.get_section_passed() == 1
    assert hero.get_params().attack == 5
    assert len(list(hero.get_one_time_bonuses())) == 1
    assert len(list(hero.get_certificates())) == 1
    assert hero.get_current_id_card() is next(iter(hero.get_id_cards()))
    assert not hero.special_attack()


def test_save_file_restores_level_progress_and_boss_generator(game, tmp_path):
    generator = game.get_level_generator()
    assert isinstance(generator, CommonLevelGenerator)
    params_gen = MonsterParamsGenerator().withParamsPool([ActorParams(30, 2, 6, 1)])
    strategy_gen = (
        MonsterStrategyGenerator()
        .withStrategiesPool([SimpleMonsterStrategy()])
        .withExpByStrategy({"simple": 25})
    )
    attack_gen = MonsterAttackGenerator().withAttackPool([CircleAttack(1, 5)])
    generator.boss_generator = (
        BossLevelGenerator()
        .withMapSize(60, 40)
        .withHallwayWidth(3)
        .withParametersGenerator(params_gen)
        .withStrategyGenerator(strategy_gen)
        .withAttackGenerator(attack_gen)
    )
    generator.level_in_section = 4
    path = tmp_path / "save.json"
    GameLoader.save_to_file(game, path)
    config = MagicMock(spec=GlobalConfig)
    config.is_save_actual.return_value = True
    with patch("play_cycle.game.GlobalConfig.get_instance", return_value=config):
        restored = GameLoader.load_from_file(path, Queue(), MagicMock(spec=IModelSubscriber))

    loaded = restored.get_level_generator()
    assert isinstance(loaded, CommonLevelGenerator)
    assert loaded.level_in_section == 4
    assert not loaded.legacy_progress
    assert isinstance(loaded.boss_generator, BossLevelGenerator)
    hero = Hero(ActorParams(20, 1, 5, 1), Position(0, 0), [], Queue(), 0, 100, 1.5)
    assert (
        loaded.withSectionNumber(1)
        .withHero(hero)
        .withConsole(MagicMock(spec=IModelSubscriber))
        .build()[2]
    )


@pytest.mark.parametrize("probability", [0, 0.6])
def test_copying_actor_restores_probability(game, probability):
    enemy = Monster(
        ActorParams(10, 0, 3, 1),
        Position(1, 0),
        game.get_map(),
        CopyingMonsterStrategy(probability),
        10,
    )
    restored = IActorLoader.load_from(IActorLoader.save_to(enemy), Queue(), game.get_map())
    assert isinstance(restored, Monster)
    strategy = restored.get_strategy()
    assert (
        isinstance(strategy, CopyingMonsterStrategy) and strategy.get_probability() == probability
    )


@pytest.mark.parametrize("probability", [0, 0.6])
def test_copying_probability_survives_game_file_round_trip(game, tmp_path, probability):
    original = next(actor for actor in game.get_actors() if isinstance(actor, Monster))
    copying = Monster(
        original.get_params(),
        original.get_position(),
        game.get_map(),
        CopyingMonsterStrategy(probability),
        original.get_exp(),
    )
    assert game.get_map().replace_object(original, copying)
    path = tmp_path / "save.json"
    GameLoader.save_to_file(game, path)
    config = MagicMock(spec=GlobalConfig)
    config.is_save_actual.return_value = True
    with patch("play_cycle.game.GlobalConfig.get_instance", return_value=config):
        restored = GameLoader.load_from_file(path, Queue(), MagicMock(spec=IModelSubscriber))

    restored_enemy = next(actor for actor in restored.get_actors() if isinstance(actor, Monster))
    strategy = restored_enemy.get_strategy()
    assert (
        isinstance(strategy, CopyingMonsterStrategy) and strategy.get_probability() == probability
    )


def test_stateful_copying_actor_and_generator_survive_game_file_round_trip(game, tmp_path):
    original = next(actor for actor in game.get_actors() if isinstance(actor, Monster))
    replacement = Monster(
        original.get_params(),
        original.get_position(),
        game.get_map(),
        StatefulStrategy(CopyingMonsterStrategy(0.7)),
        original.get_exp(),
    )
    assert game.get_map().replace_object(original, replacement)
    generator = game.get_level_generator()
    assert isinstance(generator, CommonLevelGenerator)
    generator.withStrategyGenerator(
        MonsterStrategyGenerator()
        .withStrategiesPool(
            [SimpleMonsterStrategy(), StatefulStrategy(CopyingMonsterStrategy(0.7))]
        )
        .withExpByStrategy({"simple": 10, "copying": 10})
    )
    path = tmp_path / "save.json"
    GameLoader.save_to_file(game, path)
    config = MagicMock(spec=GlobalConfig)
    config.is_save_actual.return_value = True
    with patch("play_cycle.game.GlobalConfig.get_instance", return_value=config):
        restored = GameLoader.load_from_file(path, Queue(), MagicMock(spec=IModelSubscriber))

    restored_actor = next(actor for actor in restored.get_actors() if isinstance(actor, Monster))
    actor_strategy = restored_actor.get_strategy()
    assert isinstance(actor_strategy, StatefulStrategy)
    actor_normal = actor_strategy.get_normal_strategy()
    actor_probability = (
        actor_normal.get_probability() if isinstance(actor_normal, CopyingMonsterStrategy) else None
    )
    assert (type(actor_normal), actor_probability) == (CopyingMonsterStrategy, 0.7)
    restored_generator = restored.get_level_generator()
    assert isinstance(restored_generator, CommonLevelGenerator)
    pool = restored_generator.strategy_gen.strategies_pool
    pool_strategy = pool[1]
    pool_normal = (
        pool_strategy.get_normal_strategy() if isinstance(pool_strategy, StatefulStrategy) else None
    )
    pool_probability = (
        pool_normal.get_probability() if isinstance(pool_normal, CopyingMonsterStrategy) else None
    )
    assert (type(pool[0]), type(pool_normal), pool_probability) == (
        SimpleMonsterStrategy,
        CopyingMonsterStrategy,
        0.7,
    )


def test_patrolling_state_survives_game_file_round_trip(game, tmp_path):
    original = next(actor for actor in game.get_actors() if isinstance(actor, Monster))
    strategy = StatefulStrategy(SimpleMonsterStrategy())
    position = original.get_position()
    hero_position = game.get_hero().get_position()
    strategy.action(game.get_map(), position, hero_position, None, 1, 4)
    strategy.action(game.get_map(), position, hero_position, None, 1, 6)
    replacement = Monster(
        ActorParams(6, 0, 3, 1), position, game.get_map(), strategy, original.get_exp()
    )
    assert game.get_map().replace_object(original, replacement)
    path = tmp_path / "save.json"
    GameLoader.save_to_file(game, path)
    config = MagicMock(spec=GlobalConfig)
    config.is_save_actual.return_value = True
    with patch("play_cycle.game.GlobalConfig.get_instance", return_value=config):
        restored = GameLoader.load_from_file(path, Queue(), MagicMock(spec=IModelSubscriber))

    restored_enemy = next(actor for actor in restored.get_actors() if isinstance(actor, Monster))
    actions = restored_enemy.get_strategy().action(
        restored.get_map(), position, hero_position, None, 1, 6
    )

    assert [action.get_direction() for action in actions] == [Direction.UP]


def test_damaged_stateful_monster_keeps_recovery_phase_after_game_file_round_trip(game, tmp_path):
    original = next(actor for actor in game.get_actors() if isinstance(actor, Monster))
    replacement = Monster(
        ActorParams(8, 0, 3, 1),
        original.get_position(),
        game.get_map(),
        StatefulStrategy(SimpleMonsterStrategy()),
        original.get_exp(),
    )
    with patch("monsters.monster.randint", return_value=8):
        replacement.interact(4)
    assert game.get_map().replace_object(original, replacement)
    replacement.step()
    replacement.step()
    path = tmp_path / "save.json"
    GameLoader.save_to_file(game, path)
    config = MagicMock(spec=GlobalConfig)
    config.is_save_actual.return_value = True
    with patch("play_cycle.game.GlobalConfig.get_instance", return_value=config):
        restored = GameLoader.load_from_file(path, Queue(), MagicMock(spec=IModelSubscriber))

    restored_enemy = next(actor for actor in restored.get_actors() if isinstance(actor, Monster))
    restored_enemy.step()

    assert (restored_enemy.get_params().health, restored_enemy.get_max_health()) == (5, 8)


def test_copying_actor_without_probability_is_rejected(game):
    enemy = Monster(
        ActorParams(10, 0, 3, 1),
        Position(1, 0),
        game.get_map(),
        CopyingMonsterStrategy(0.6),
        10,
    )
    saved = replace(IActorLoader.save_to(enemy), copying_probability=None)
    with pytest.raises(ValueError, match="Missing copying probability"):
        IActorLoader.load_from(saved, Queue(), game.get_map())


def test_save_omits_redundant_coordinates_and_inapplicable_fields(game, tmp_path):
    path = tmp_path / "save.json"
    GameLoader.save_to_file(game, path)
    snapshot = json.loads(path.read_text(encoding="utf-8"))["snapshot"]
    assert snapshot["version"] == 1
    assert "position" not in snapshot["map"]["cells"][0]
    assert snapshot["actors"][0]["position"] == {"x": 0, "y": 0}
    assert "inventory" not in snapshot["actors"][1]
    assert "attack" not in snapshot["actors"][1]
    assert "direction" not in snapshot["actors"][0]["inventory"]["id_cards"][0]["attack"]


def test_restores_actor_no_longer_on_map(game):
    enemy = game.get_actors()[1]
    enemy.interact(100)
    game.get_map().get_cells()[1].remove_cell_object(enemy)
    restored = _load(GameLoader.save_to(game), game)
    restored_enemy = restored.get_actors()[1]
    assert isinstance(restored_enemy, Monster)
    assert restored_enemy.is_inactive()
    assert (restored_enemy.get_position().get_x(), restored_enemy.get_position().get_y()) == (1, 0)
    assert restored.get_map().get_cells()[1].empty()


def test_enemies_are_constructed_with_restored_map(game):
    data = GameLoader.save_to(game)
    monster_init = Monster.__init__
    boss_init = BossMonster.__init__
    maps = []

    def init_monster(self, params, position, game_map, strategy, exp, name=None):
        maps.append(game_map)
        monster_init(self, params, position, game_map, strategy, exp, name)

    def init_boss(self, params, position, game_map, strategy, attack, exp, name=None):
        maps.append(game_map)
        boss_init(self, params, position, game_map, strategy, attack, exp, name)

    with (
        patch.object(Monster, "__init__", init_monster),
        patch.object(BossMonster, "__init__", init_boss),
    ):
        restored = _load(data, game)
    assert maps == [restored.get_map(), restored.get_map()]


def _game_with_reward(game, reward):
    game_map = game.get_map()
    for cell in game_map.get_cells():
        if cell.get_object() in game.get_actors()[1:]:
            cell.remove_cell_object(cell.get_object())
    reward.set_position(Position(0, 1))
    assert game_map.add_object(reward)
    return Game(
        game.get_section_passed(),
        game.get_level_generator(),
        game_map,
        [],
        game.get_ticks(),
        game.get_hero(),
        MagicMock(spec=IModelSubscriber),
        0,
        1,
        False,
        True,
        game.get_save_date(),
    )


def test_restored_reward_can_be_collected_after_enemies_are_defeated(game):
    reward = Certificate(ActorParams(0, 1, 0, 0))
    game = _game_with_reward(game, reward)
    restored = _load(GameLoader.save_to(game), game)
    restored.get_map().interact_direct(Position(0, 1), 0)
    assert len(list(restored.get_hero().get_certificates())) == 2
    assert restored.get_enemy_count() == 0
    assert restored.get_thing_got() == 0
    assert restored.get_map().get_cells()[3].empty()


@pytest.mark.parametrize(
    "attack", [CircleAttack(2, 4), StraightAttack(3, Direction.LEFT, 5), WaveAttack([1, 3])]
)
def test_attack_round_trip(attack):
    card = IDCard(attack, 3, Position(1, 2), 5)
    data = ICellObjectLoader.save_to(card)
    assert ICellObjectLoader.save_to(ICellObjectLoader.load_from(data)) == data


def test_load_from_file_restores_card_pickup_and_cooldown(game, tmp_path):
    position = Position(0, 1)
    reward = IDCard(CircleAttack(1, 7), 2, position, 9)
    game = _game_with_reward(game, reward)
    path = tmp_path / "save.json"
    GameLoader.save_to_file(game, path)
    config = MagicMock(spec=GlobalConfig)
    config.is_save_actual.return_value = True
    with patch("play_cycle.game.GlobalConfig.get_instance", return_value=config):
        restored = GameLoader.load_from_file(path, Queue(), MagicMock(spec=IModelSubscriber))
    restored.get_map().interact_direct(position, 0)
    hero = restored.get_hero()
    assert len(list(hero.get_id_cards())) == 2
    hero.use_id_card(1)
    assert not hero.special_attack()


def test_corrupted_file_is_rejected(game, tmp_path):
    path = tmp_path / "save.json"
    path.write_text("{broken", encoding="utf-8")
    with pytest.raises(json.JSONDecodeError):
        GameLoader.load_from_file(path, Queue(), MagicMock(spec=IModelSubscriber))


def test_invalid_field_type_is_rejected(game, tmp_path):
    path = tmp_path / "save.json"
    GameLoader.save_to_file(game, path)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["snapshot"]["ticks"] = "ten"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid save value"):
        GameLoader.load_from_file(path, Queue(), MagicMock(spec=IModelSubscriber))


@pytest.mark.parametrize("field", ["snapshot", "checksum"])
def test_checksum_detects_corrupted_save(game, tmp_path, field):
    path = tmp_path / "save.json"
    GameLoader.save_to_file(game, path)
    data = json.loads(path.read_text(encoding="utf-8"))
    if field == "snapshot":
        data["snapshot"]["ticks"] += 1
    else:
        data["checksum"] = "0" * len(data["checksum"])
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="checksum mismatch"):
        GameLoader.load_from_file(path, Queue(), MagicMock(spec=IModelSubscriber))


def test_save_without_checksum_is_rejected(game, tmp_path):
    path = tmp_path / "save.json"
    GameLoader.save_to_file(game, path)
    data = json.loads(path.read_text(encoding="utf-8"))
    del data["checksum"]
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid fields"):
        GameLoader.load_from_file(path, Queue(), MagicMock(spec=IModelSubscriber))


def test_cannot_load_save_after_hero_dies(game, tmp_path):
    config_data = json.loads(Path("configs/config.json").read_text(encoding="utf-8"))
    config_data["actual_saves"] = []
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps(config_data), encoding="utf-8")
    config = GlobalConfig(config_path)
    config.register_save(game.get_save_date())
    save_path = tmp_path / "save.json"
    GameLoader.save_to_file(game, save_path)

    game.get_hero().interact(100)
    with patch("play_cycle.game.GlobalConfig.get_instance", return_value=config):
        game.run_game()

    reloaded_config = GlobalConfig(config_path)
    assert save_path.exists()
    assert not reloaded_config.is_save_actual(game.get_save_date())
    with (
        patch("play_cycle.game.GlobalConfig.get_instance", return_value=reloaded_config),
        pytest.raises(ValueError, match="no longer valid"),
    ):
        GameLoader.load_from_file(save_path, Queue(), MagicMock(spec=IModelSubscriber))


def test_invalidated_save_cannot_be_loaded(game):
    data = GameLoader.save_to(game)
    config = MagicMock(spec=GlobalConfig)
    config.is_save_actual.return_value = False
    with (
        patch("play_cycle.game.GlobalConfig.get_instance", return_value=config),
        pytest.raises(ValueError, match="no longer valid"),
    ):
        GameLoader.load_from(data, Queue(), MagicMock(spec=IModelSubscriber))


def test_invalid_reference_and_version_rejected(game):
    data = GameLoader.save_to(game)
    data.map.cells[0].actor_index = -1
    with pytest.raises(ValueError, match="actor reference"):
        _load(data, game)
    data.version = -1
    with pytest.raises(ValueError, match="version"):
        _load(data, game)


def test_failed_replace_preserves_previous_save(game, tmp_path):
    path = tmp_path / "save.json"
    path.write_text("previous", encoding="utf-8")
    with (
        patch("serializing.game_loader.os.replace", side_effect=OSError("write failed")),
        pytest.raises(OSError, match="write failed"),
    ):
        GameLoader.save_to_file(game, path)
    assert path.read_text(encoding="utf-8") == "previous"
    assert list(tmp_path.iterdir()) == [path]


@pytest.fixture(params=["common", "boss"])
def level_generator(request):
    params = MonsterParamsGenerator().withParamsPool(
        [ActorParams(5, 1, 2, 3), ActorParams(8, 2, 4, 1)]
    )
    strategy = (
        MonsterStrategyGenerator()
        .withStrategiesPool([SimpleMonsterStrategy()])
        .withExpByStrategy({"simple": 10})
    )
    if request.param == "common":
        return (
            CommonLevelGenerator()
            .withMapSize(60, 40)
            .withHallwayWidthRange((3, 3))
            .withCornerSizeRange((2, 2))
            .withEnemiesRange((2, 2))
            .withParametersGenerator(params)
            .withStrategyGenerator(strategy)
        )
    attacks = MonsterAttackGenerator().withAttackPool(
        [CircleAttack(1, 5), StraightAttack(3, Direction.LEFT, 2), WaveAttack([4, 2])]
    )
    return (
        BossLevelGenerator()
        .withMapSize(11, 9)
        .withHallwayWidth(3)
        .withParametersGenerator(params)
        .withStrategyGenerator(strategy)
        .withAttackGenerator(attacks)
    )


def _create_game(generator):
    console = MagicMock(spec=IModelSubscriber)
    hero = Hero(ActorParams(20, 1, 5, 1), Position(0, 0), [], Queue(), 0, 100, 1.5)
    cell = Cell.create_new(hero.get_position())
    cell.add_cell_object(hero)
    game_map = Map.create_from(1, 1, [cell], hero, console)
    hero.set_map(game_map)
    return Game(
        1,
        generator,
        game_map,
        [],
        2,
        hero,
        console,
        0,
        1,
        False,
        False,
        datetime(2026, 1, 1, tzinfo=UTC),
    )


def _generate_level(generator):
    hero = Hero(ActorParams(20, 1, 5, 1), Position(0, 0), [], Queue(), 0, 100, 1.5)
    console = MagicMock(spec=IModelSubscriber)
    with (
        patch("random.randint", side_effect=[3, 2, 2, 15, 6, 10, 1, 2, 1, 3]),
        patch("random.choice", side_effect=lambda pool: pool[0]),
    ):
        game_map, enemies, is_section_end = (
            generator.withSectionNumber(2).withHero(hero).withConsole(console).build()
        )
    return (
        [cell.is_wall() for cell in game_map.get_cells()],
        [(enemy.get_position(), enemy.get_params().health, type(enemy)) for enemy in enemies],
        hero.get_position(),
        is_section_end,
    )


def test_save_restores_generator_and_its_future_level(level_generator, tmp_path):
    path = tmp_path / "save.json"
    GameLoader.save_to_file(_create_game(level_generator), path)
    config = MagicMock(spec=GlobalConfig)
    config.is_save_actual.return_value = True
    with patch("play_cycle.game.GlobalConfig.get_instance", return_value=config):
        restored = GameLoader.load_from_file(path, Queue(), MagicMock(spec=IModelSubscriber))
    restored_generator = restored.get_level_generator()

    assert type(restored_generator) is type(level_generator)
    assert restored_generator is not level_generator
    assert isinstance(restored_generator, (CommonLevelGenerator, BossLevelGenerator))
    params_gen = cast(MonsterParamsGenerator, restored_generator.params_gen)
    strategy_gen = cast(MonsterStrategyGenerator, restored_generator.strategy_gen)
    assert params_gen.params_pool is not None
    assert strategy_gen.strategies_pool is not None
    assert [
        (params.health, params.defence, params.attack, params.speed)
        for params in params_gen.params_pool
    ] == [(5, 1, 2, 3), (8, 2, 4, 1)]
    assert len(strategy_gen.strategies_pool) == 1
    assert isinstance(strategy_gen.strategies_pool[0], SimpleMonsterStrategy)
    if isinstance(restored_generator, CommonLevelGenerator):
        assert restored_generator.map_width is not None
        assert restored_generator.map_height is not None
        assert restored_generator.hallway_width_range is not None
        assert restored_generator.corner_size_range is not None
        assert restored_generator.enemies_range is not None
        assert (restored_generator.map_width, restored_generator.map_height) == (60, 40)
        assert restored_generator.hallway_width_range == (3, 3)
        assert restored_generator.corner_size_range == (2, 2)
        assert restored_generator.enemies_range == (2, 2)
    else:
        assert restored_generator.map_width is not None
        assert restored_generator.map_height is not None
        assert restored_generator.hallway_width is not None
        assert restored_generator.attack_gen is not None
        attack_gen = restored_generator.attack_gen
        assert (restored_generator.map_width, restored_generator.map_height) == (11, 9)
        assert restored_generator.hallway_width == 3
        circle, straight, wave = attack_gen.attack_pool
        assert isinstance(circle, CircleAttack)
        assert (circle.get_radius(), circle.get_force()) == (1, 5)
        assert isinstance(straight, StraightAttack)
        assert (straight.get_length(), straight.get_direction(), straight.get_force()) == (
            3,
            Direction.LEFT,
            2,
        )
        assert isinstance(wave, WaveAttack)
        assert wave.get_forces() == (4, 2)
    assert _generate_level(restored_generator) == _generate_level(level_generator)


def test_named_enemies_and_factory_survive_file_round_trip(game, tmp_path):
    from generation.monster_factory import CouriersMonsterFactory

    game.get_level_generator().withMonsterFactory(CouriersMonsterFactory())
    enemy, boss = game.get_actors()[1:]
    enemy._name = "Представитель по доверенности"
    boss._name = "Главный ходок"
    path = tmp_path / "family.json"
    GameLoader.save_to_file(game, path)
    data = SaveDataCodec.file_from_dict(json.loads(path.read_text(encoding="utf-8"))).snapshot
    restored = _load(data, game)
    generator = restored.get_level_generator()
    assert isinstance(generator, CommonLevelGenerator)
    assert generator.monster_factory is not None
    assert generator.monster_factory.name == "couriers"
    restored_enemy, restored_boss = restored.get_actors()[1:]
    assert isinstance(restored_enemy, Monster)
    assert isinstance(restored_boss, BossMonster)
    assert restored_enemy.get_name() == "Представитель по доверенности"
    assert restored_boss.get_name() == "Главный ходок"
