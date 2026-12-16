from datetime import UTC, datetime, timedelta
from queue import Queue
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from area_attacks import CircleAttack
from bonuses import Certificate, IDCard, OneTimeBonus
from game import ActorParams
from generation import ILevelGenerator
from hero import Hero
from map import Cell, Map
from monsters import IEnemy
from play_cycle import GlobalConfig, IModelSubscriber
from play_cycle.game import Game
from positioning import Direction, ICellObject, Position

SAVE_DATE = datetime(2026, 1, 2, tzinfo=UTC)


@pytest.fixture
def dependencies():
    config = MagicMock(spec=GlobalConfig)
    config.is_save_actual.return_value = True
    config.get_initial_hero_params.return_value = ActorParams(20, 1, 5, 1)
    config.get_initial_thing_count.return_value = 2
    config.get_initial_thing_pool_size.return_value = 1
    config.get_special_thing.return_value = OneTimeBonus(ActorParams(1, 0, 0, 0))
    config.get_map_size.return_value = (2, 2)
    config.get_certificate_pool_size.return_value = 1
    config.get_certificate.return_value = Certificate(ActorParams(1, 0, 0, 0))
    cards = [IDCard(CircleAttack(1, 5), 1, Position(0, 0), 0) for _ in range(2)]
    config.get_boss_prize_pool_size.return_value = len(cards)
    config.get_boss_prizes.side_effect = cards.__getitem__
    hero = MagicMock(spec=Hero)
    hero.is_inactive.return_value = False
    hero.get_id_cards.return_value = []
    enemy = MagicMock(spec=IEnemy)
    enemy.is_inactive.return_value = False
    game_map = MagicMock(spec=Map)
    game_map.add_object.return_value = True
    console = MagicMock(spec=IModelSubscriber)
    console.choose_from_cards.return_value = 0
    generator = MagicMock(spec=ILevelGenerator)
    generator.withSectionNumber.return_value = generator
    generator.withHero.return_value = generator
    generator.withConsole.return_value = generator
    generator.build.return_value = (game_map, [enemy], False)
    with patch("play_cycle.game.GlobalConfig.get_instance", return_value=config):
        yield SimpleNamespace(
            config=config,
            hero=hero,
            enemy=enemy,
            game_map=game_map,
            console=console,
            generator=generator,
        )


@pytest.fixture
def build_game(dependencies):
    def build(**overrides):
        args = {
            "section_passed": 0,
            "level_generator": dependencies.generator,
            "map": dependencies.game_map,
            "actors": [dependencies.enemy],
            "ticks": 0,
            "hero": dependencies.hero,
            "console": dependencies.console,
            "enemy_count": 1,
            "thing_got": 1,
            "is_section_end": False,
            "reward_placed": False,
            "save_date": SAVE_DATE,
        }
        args.update(overrides)
        return Game.create_from(**args)

    return build


def test_new_game_registers_save(dependencies):
    game = Game.create_new(dependencies.generator, Queue(), dependencies.console)
    dependencies.config.register_save.assert_called_once_with(game.get_save_date())
    assert game.get_save_date().utcoffset() == timedelta(0)


def test_new_game_generates_first_level(dependencies):
    Game.create_new(dependencies.generator, Queue(), dependencies.console)
    dependencies.generator.build.assert_called_once_with()
    dependencies.generator.withSectionNumber.assert_called_once_with(0)
    dependencies.generator.withConsole.assert_called_once_with(dependencies.console)


def test_new_game_copies_initial_inventory(dependencies):
    Game.create_new(dependencies.generator, Queue(), dependencies.console)
    hero = dependencies.generator.withHero.call_args.args[0]
    bonuses = list(hero.get_one_time_bonuses())
    assert len(bonuses) == 2
    assert (
        len(
            {id(bonuses[0]), id(bonuses[1]), id(dependencies.config.get_special_thing.return_value)}
        )
        == 3
    )


def test_restore_rejects_invalid_save(dependencies, build_game):
    dependencies.config.is_save_actual.return_value = False
    with pytest.raises(ValueError, match="Save is no longer valid or was never registered"):
        build_game()


def test_restore_keeps_counters_and_date(build_game):
    game = build_game(ticks=42)
    assert game.get_ticks() == 42
    assert game.get_save_date() == SAVE_DATE


@pytest.mark.parametrize("overrides", [{"ticks": -1}, {"section_passed": -1}])
def test_rejects_negative_counters(build_game, overrides):
    with pytest.raises(ValueError, match="Section and tick counters cannot be negative"):
        build_game(**overrides)


@pytest.mark.parametrize(
    "enemies, reward_left, expected", [(1, 1, False), (0, 1, False), (1, 0, False), (0, 0, True)]
)
def test_level_victory_requires_enemies_and_reward(build_game, enemies, reward_left, expected):
    assert build_game(enemy_count=enemies, thing_got=reward_left).has_won_level() is expected


@pytest.mark.parametrize(
    "section, is_end, expected", [(3, True, False), (4, False, False), (4, True, True)]
)
def test_total_victory_requires_final_section(build_game, section, is_end, expected):
    game = build_game(section_passed=section, is_section_end=is_end, enemy_count=0, thing_got=0)
    assert game.has_won_totally() is expected


def test_stopped_game_does_not_tick(dependencies, build_game):
    game = build_game()
    game.stop()
    game.run_game()
    assert game.get_ticks() == 0


def test_tick_steps_actors(dependencies, build_game):
    game = build_game()
    dependencies.hero.step.side_effect = game.stop
    game.run_game()
    dependencies.hero.step.assert_called_once_with()
    dependencies.enemy.step.assert_called_once_with()


def test_tick_updates_time_and_draws(dependencies, build_game):
    game = build_game(ticks=7)
    dependencies.hero.step.side_effect = game.stop
    game.run_game()
    assert game.get_ticks() == 8
    dependencies.game_map.draw.assert_called_once_with()


def test_tick_skips_inactive_enemy(dependencies, build_game):
    dependencies.enemy.is_inactive.return_value = True
    game = build_game()
    dependencies.hero.step.side_effect = game.stop
    game.run_game()
    dependencies.enemy.step.assert_not_called()


def test_loss_invalidates_save(dependencies, build_game):
    dependencies.hero.is_inactive.return_value = True
    game = build_game()
    game.run_game()
    dependencies.config.invalidate_save.assert_called_once_with(SAVE_DATE)
    dependencies.console.on_lost.assert_called_once_with()


def test_final_victory_does_not_generate_next_level(dependencies, build_game):
    game = build_game(section_passed=4, is_section_end=True, enemy_count=0, thing_got=0)
    game.run_game()
    dependencies.console.on_total_won.assert_called_once_with()
    dependencies.generator.build.assert_not_called()


@pytest.mark.parametrize("is_section_end, next_section", [(False, 1), (True, 2)])
def test_victory_generates_next_level(dependencies, build_game, is_section_end, next_section):
    game = build_game(section_passed=1, is_section_end=is_section_end, enemy_count=0, thing_got=0)
    dependencies.hero.step.side_effect = game.stop
    game.run_game()
    dependencies.console.on_won.assert_called_once_with()
    dependencies.generator.build.assert_called_once_with()
    dependencies.generator.withSectionNumber.assert_called_once_with(next_section)
    dependencies.generator.withHero.assert_called_once_with(dependencies.hero)
    dependencies.generator.withConsole.assert_called_once_with(dependencies.console)


def test_next_level_replaces_map_and_enemies(dependencies, build_game):
    new_map = MagicMock(spec=Map)
    new_enemy = MagicMock(spec=IEnemy)
    new_enemy.is_inactive.return_value = False
    dependencies.generator.build.return_value = (new_map, [new_enemy], False)
    game = build_game(enemy_count=0, thing_got=0)
    dependencies.hero.step.side_effect = game.stop
    game.run_game()
    dependencies.hero.set_map.assert_called_once_with(new_map)
    new_enemy.step.assert_called_once_with()


def test_actor_replacements_follow_latest_object(dependencies, build_game):
    dependencies.hero.get_position.return_value = Position(0, 0)
    dependencies.enemy.get_position.return_value = Position(1, 0)
    game_map = Map.create_from(
        2,
        1,
        [
            Cell.create_from(Position(0, 0), dependencies.hero, False),
            Cell.create_from(Position(1, 0), dependencies.enemy, False),
        ],
        dependencies.hero,
        dependencies.console,
    )
    game = build_game(map=game_map)
    first = MagicMock(spec=IEnemy)
    first.get_position.return_value = Position(1, 0)
    second = MagicMock(spec=IEnemy)
    second.get_position.return_value = Position(1, 0)

    game_map.replace_object(dependencies.enemy, first)
    game_map.replace_object(first, second)
    assert game.get_actors() == (dependencies.hero, second)


def test_next_level_rebuilds_actor_replacement_index(dependencies, build_game):
    dependencies.hero.get_position.return_value = Position(0, 0)
    new_enemy = MagicMock(spec=IEnemy)
    new_enemy.get_position.return_value = Position(1, 0)
    new_enemy.is_inactive.return_value = False
    new_map = Map.create_from(
        2,
        1,
        [
            Cell.create_from(Position(0, 0), dependencies.hero, False),
            Cell.create_from(Position(1, 0), new_enemy, False),
        ],
        dependencies.hero,
        dependencies.console,
    )
    dependencies.generator.build.return_value = (new_map, [new_enemy], False)
    game = build_game(enemy_count=0, thing_got=0)
    dependencies.hero.step.side_effect = game.stop
    game.run_game()
    replacement = MagicMock(spec=IEnemy)
    replacement.get_position.return_value = Position(1, 0)

    assert new_map.replace_object(new_enemy, replacement)
    assert game.get_actors() == (dependencies.hero, replacement)


@pytest.fixture
def game_after_copy(dependencies, build_game):
    dependencies.hero.get_position.return_value = Position(2, 0)
    dependencies.enemy.get_position.return_value = Position(0, 0)
    dependencies.enemy.set_position.side_effect = lambda position: setattr(
        dependencies.enemy.get_position, "return_value", position
    )
    clone = MagicMock(spec=IEnemy)
    clone.get_position.return_value = Position(0, 0)
    clone.is_inactive.return_value = False
    dependencies.enemy.clone.return_value = clone
    game_map = Map.create_from(
        3,
        1,
        [
            Cell.create_from(Position(0, 0), dependencies.enemy, False),
            Cell.create_new(Position(1, 0)),
            Cell.create_from(Position(2, 0), dependencies.hero, False),
        ],
        dependencies.hero,
        dependencies.console,
    )
    game = build_game(map=game_map, thing_got=0)
    dependencies.enemy.step.side_effect = lambda: game_map.move_with_copy(
        dependencies.enemy, Direction.RIGHT
    )
    dependencies.console.draw_object.side_effect = lambda obj: game.stop()
    game.run_game()
    return game, game_map, clone, dependencies


def test_copy_registers_new_enemy(game_after_copy):
    game, _, clone, _ = game_after_copy
    assert game.get_actors()[-1] is clone
    assert game.get_enemy_count() == 2


def test_copy_does_not_act_in_creation_turn(game_after_copy):
    _, _, clone, _ = game_after_copy
    clone.step.assert_not_called()


def test_copy_acts_on_next_turn(dependencies, build_game):
    dependencies.hero.get_position.return_value = Position(2, 0)
    dependencies.enemy.get_position.return_value = Position(0, 0)
    dependencies.enemy.set_position.side_effect = lambda position: setattr(
        dependencies.enemy.get_position, "return_value", position
    )
    clone = MagicMock(spec=IEnemy)
    clone.get_position.return_value = Position(0, 0)
    clone.is_inactive.return_value = False
    dependencies.enemy.clone.return_value = clone
    game_map = Map.create_from(
        3,
        1,
        [
            Cell.create_from(Position(0, 0), dependencies.enemy, False),
            Cell.create_new(Position(1, 0)),
            Cell.create_from(Position(2, 0), dependencies.hero, False),
        ],
        dependencies.hero,
        dependencies.console,
    )
    game = build_game(map=game_map, thing_got=0)
    dependencies.enemy.step.side_effect = lambda: game_map.move_with_copy(
        dependencies.enemy, Direction.RIGHT
    )
    dependencies.hero.step.side_effect = lambda: (
        game.stop() if dependencies.hero.step.call_count == 3 else None
    )
    clone.step.side_effect = game.stop

    game.run_game()

    clone.step.assert_called_once_with()
    assert game.get_ticks() == 2


def test_replacement_of_copy_updates_actor_index(game_after_copy):
    game, game_map, clone, _ = game_after_copy
    replacement = MagicMock(spec=IEnemy)
    replacement.get_position.return_value = Position(0, 0)
    assert game_map.replace_object(clone, replacement)
    assert game.get_actors()[-1] is replacement


def test_copying_non_enemy_does_not_register_actor(dependencies, build_game):
    obj = MagicMock(spec=ICellObject)
    obj.get_position.return_value = Position(0, 0)
    obj.set_position.side_effect = lambda position: setattr(
        obj.get_position, "return_value", position
    )
    clone = MagicMock(spec=ICellObject)
    clone.get_position.return_value = Position(0, 0)
    obj.clone.return_value = clone
    dependencies.enemy.get_position.return_value = Position(2, 0)
    dependencies.hero.get_position.return_value = Position(3, 0)
    game_map = Map.create_from(
        4,
        1,
        [
            Cell.create_from(Position(0, 0), obj, False),
            Cell.create_new(Position(1, 0)),
            Cell.create_from(Position(2, 0), dependencies.enemy, False),
            Cell.create_from(Position(3, 0), dependencies.hero, False),
        ],
        dependencies.hero,
        dependencies.console,
    )
    game = build_game(map=game_map)
    assert game_map.move_with_copy(obj, Direction.RIGHT)
    assert (game.get_actors(), game.get_enemy_count()) == (
        (dependencies.hero, dependencies.enemy),
        1,
    )


def test_next_level_resets_victory(dependencies, build_game):
    game = build_game(enemy_count=0, thing_got=0)
    dependencies.hero.step.side_effect = game.stop
    game.run_game()
    assert not game.has_won_level()


def test_termination_callback_counts_enemy_then_reward(dependencies, build_game):
    game = build_game()
    terminate = dependencies.game_map.set_on_terminate_object.call_args.args[0]
    terminate(10)
    assert not game.has_won_level()
    terminate(0)
    assert game.has_won_level()


def test_reward_placement_retries_busy_cell(dependencies, build_game):
    dependencies.game_map.add_object.side_effect = [False, True]
    game = build_game(enemy_count=0)
    dependencies.hero.step.side_effect = game.stop
    game.run_game()
    assert dependencies.game_map.add_object.call_count == 2


def test_reward_is_placed_only_once(dependencies, build_game):
    game = build_game(enemy_count=0)

    def stop_after_two_ticks():
        if game.get_ticks() == 1:
            game.stop()

    dependencies.hero.step.side_effect = stop_after_two_ticks
    game.run_game()
    dependencies.game_map.add_object.assert_called_once()


def test_full_map_rejects_reward(dependencies, build_game):
    dependencies.game_map.add_object.return_value = False
    game = build_game(enemy_count=0)
    with pytest.raises(ValueError, match="No free cell is available"):
        game.run_game()
    assert dependencies.game_map.add_object.call_count == 4


def test_hero_gains_experience_and_levels_up():
    """Test that hero gains experience and increases stats when threshold is reached."""
    hero = Hero(
        ActorParams(20, 1, 5, 1),
        Position(0, 0),
        [],
        Queue(),
        0,  # exp
        100,  # exp_to_next_level (start_threshold from config)
        1.5,  # exp_multiplier from config
    )

    # Initially at first threshold
    assert hero.get_exp() == 0
    assert hero.get_level_threshold() == 100

    # Gain some exp but not enough for level up
    hero.add_exp(50)
    assert hero.get_exp() == 50
    assert hero.get_level_threshold() == 100

    # Gain enough exp to reach threshold (50 + 50 = 100)
    hero.add_exp(50)
    assert hero.get_exp() == 0  # exp reset after reaching threshold
    # New threshold: 100 * 1.5 = 150
    assert hero.get_level_threshold() == 150
    # Stats increased - one random stat gets a bonus
    params = hero.get_params()
    assert params.health >= 20  # original health + possible bonus
    assert params.defence >= 1  # original defence + possible bonus
    assert params.attack >= 5  # original attack + possible bonus
    assert params.speed >= 1  # original speed + possible bonus

    # Gain exp for another threshold (150 exp needed)
    hero.add_exp(150)
    assert hero.get_exp() == 0
    # New threshold: 150 * 1.5 = 225
    assert hero.get_level_threshold() == 225
    params = hero.get_params()
    assert params.health >= 20
    assert params.defence >= 1
    assert params.attack >= 5
    assert params.speed >= 1


def test_hero_multiple_thresholds_at_once():
    """Test that hero can cross multiple thresholds from a single large exp gain."""
    hero = Hero(
        ActorParams(20, 1, 5, 1),
        Position(0, 0),
        [],
        Queue(),
        0,
        100,
        1.5,
    )

    # Gain enough exp for 3 thresholds at once (100 + 150 + 225 = 475)
    hero.add_exp(475)
    assert hero.get_exp() == 0
    # Threshold after 3 increases: 225 * 1.5 = 337 (rounded down to 337)
    assert hero.get_level_threshold() == 337
    params = hero.get_params()
    assert params.health >= 20
    assert params.defence >= 1
    assert params.attack >= 5
    assert params.speed >= 1


def test_game_termination_callback_awards_experience():
    """Test that the game's termination callback correctly awards experience to the hero."""
    from unittest.mock import MagicMock

    # Create a real hero with exp tracking
    hero = Hero(
        ActorParams(20, 1, 5, 1),
        Position(0, 0),
        [],
        Queue(),
        0,
        100,
        1.5,
    )

    # Create a mock map and console
    console = MagicMock(spec=IModelSubscriber)
    cells = [Cell.create_new(Position(0, 0)), Cell.create_new(Position(1, 0))]
    cells[0].add_cell_object(hero)
    game_map = Map.create_from(2, 1, cells, hero, console)
    hero.set_map(game_map)

    # Create mock enemies
    from monster_strategies.simple_monster_strategy import SimpleMonsterStrategy
    from monsters import Monster

    enemy1 = Monster(
        ActorParams(10, 0, 3, 1), Position(1, 0), game_map, SimpleMonsterStrategy(), 10
    )
    enemy2 = Monster(
        ActorParams(10, 0, 3, 1), Position(0, 1), game_map, SimpleMonsterStrategy(), 15
    )

    game_map.add_object(enemy1)
    game_map.add_object(enemy2)

    # Create game with real hero and map
    from generation import CommonLevelGenerator, MonsterParamsGenerator, MonsterStrategyGenerator

    generator = (
        CommonLevelGenerator()
        .withMapSize(60, 40)
        .withHallwayWidthRange((3, 3))
        .withCornerSizeRange((2, 2))
        .withEnemiesRange((1, 1))
        .withParametersGenerator(
            MonsterParamsGenerator().withParamsPool([ActorParams(10, 1, 3, 2)])
        )
        .withStrategyGenerator(
            MonsterStrategyGenerator()
            .withStrategiesPool([SimpleMonsterStrategy()])
            .withExpByStrategy({"simple": 10})
        )
    )

    Game(
        0,
        generator,
        game_map,
        [enemy1, enemy2],
        0,
        hero,
        console,
        2,
        1,
        False,
        False,
        datetime(2026, 1, 1, tzinfo=UTC),
    )

    # Get the termination callback from the map's internal attribute
    terminate = game_map._on_terminate_object

    assert terminate is not None

    # Initially no exp
    assert hero.get_exp() == 0

    # Kill first enemy (10 exp)
    terminate(10)
    assert hero.get_exp() == 10
    assert hero.get_level_threshold() == 100

    # Kill second enemy (15 exp) - total 25 exp
    terminate(15)
    assert hero.get_exp() == 25

    # Kill more enemies to reach threshold (need 75 more exp = 100 total)
    terminate(75)
    assert hero.get_exp() == 0  # Reset after reaching threshold
    assert hero.get_level_threshold() == 150
