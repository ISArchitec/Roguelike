from unittest.mock import MagicMock, call, patch

import pytest

from area_attacks import CircleAttack
from game import ActorParams, IAreaAttack
from generation import (
    BossLevelGenerator,
    CommonLevelGenerator,
    ILevelGenerator,
    MonsterAttackGenerator,
    MonsterParamsGenerator,
    MonsterStrategyGenerator,
)
from hero import Hero
from map import Map
from monster_strategies.passive_monster_strategy import PassiveMonsterStrategy
from monster_strategies.simple_monster_strategy import SimpleMonsterStrategy
from monsters import BossMonster, IMonsterStrategy, Monster
from play_cycle import IModelSubscriber
from positioning import Position
from serializing.generator_loader import RandomLevelGeneratorLoader


def make_hero(position=(5, 5)):
    hero = MagicMock(spec=Hero)
    hero.get_position.return_value = Position(*position)
    hero.set_position.side_effect = lambda pos: setattr(hero.get_position, "return_value", pos)
    return hero


@pytest.mark.parametrize(
    "section_number, base, expected",
    [
        pytest.param(
            0,
            ActorParams(10, 2, 3, 4),
            (10, 2, 3, 4),
            id="initial-section-keeps-base-stats",
        ),
        pytest.param(
            1,
            ActorParams(10, 2, 3, 4),
            (10, 2, 3, 4),
            id="first-section-keeps-base-stats",
        ),
        pytest.param(
            3,
            ActorParams(10, 2, 3, 4),
            (30, 6, 9, 4),
            id="later-section-scales-health-defence-attack",
        ),
    ],
)
def test_monster_params_generator_scales_selected_params(section_number, base, expected):
    generator = MonsterParamsGenerator().withParamsPool([base])

    with patch("generation.monster_params_generator.random.choice", return_value=base):
        params = generator.withSectionNumber(section_number).build()

    assert (params.health, params.defence, params.attack, params.speed) == expected
    assert (base.health, base.defence, base.attack, base.speed) == (10, 2, 3, 4)


def test_monster_params_generator_chooses_from_pool():
    first = ActorParams(10, 1, 1, 1)
    second = ActorParams(20, 2, 2, 2)
    generator = MonsterParamsGenerator().withParamsPool([first, second])

    with patch("generation.monster_params_generator.random.choice", return_value=second) as choice:
        params = generator.withSectionNumber(2).build()

    choice.assert_called_once_with([first, second])
    assert (params.health, params.defence, params.attack, params.speed) == (40, 4, 4, 2)


def test_monster_strategy_generator_returns_selected_strategy():
    strategies = [MagicMock(spec=IMonsterStrategy), MagicMock(spec=IMonsterStrategy)]
    strategies[0].get_name.return_value = "strategy1"
    strategies[1].get_name.return_value = "strategy2"
    generator = (
        MonsterStrategyGenerator()
        .withStrategiesPool(list(strategies))
        .withExpByStrategy({"strategy1": 5, "strategy2": 10})
    )

    with patch("generation.monster_strategy_generator.random.choice", return_value=strategies[1]):
        strategy, exp = generator.build()

    assert strategy is not strategies[1]
    assert (strategy.get_name(), exp) == ("strategy2", 10)


@pytest.mark.parametrize("prototype", [SimpleMonsterStrategy(), PassiveMonsterStrategy()])
def test_monster_strategy_generator_copies_ordinary_strategy(prototype):
    generator = (
        MonsterStrategyGenerator()
        .withStrategiesPool([prototype])
        .withExpByStrategy({prototype.get_name(): 10})
    )

    first, _ = generator.build()
    second, _ = generator.build()

    assert first is not prototype
    assert first is not second


def test_monster_attack_generator_returns_selected_attack():
    attacks = [MagicMock(spec=IAreaAttack), MagicMock(spec=IAreaAttack)]
    generator = MonsterAttackGenerator().withAttackPool(list(attacks))

    with patch(
        "generation.monster_attack_generator.random.choice", return_value=attacks[0]
    ) as choice:
        attack = generator.build()

    choice.assert_called_once_with(attacks)
    assert attack is attacks[0]


def test_common_level_generator_builds_map_places_hero_and_spawns_enemies():
    console = MagicMock(spec=IModelSubscriber)
    hero = make_hero()
    params = ActorParams(5, 1, 2, 3)
    strategy = MagicMock(spec=IMonsterStrategy)
    params_gen = MagicMock(spec=MonsterParamsGenerator)
    params_gen.withSectionNumber.return_value = params_gen
    params_gen.withStrategyName.return_value = params_gen
    params_gen.build.return_value = params
    strategy_gen = MagicMock(spec=MonsterStrategyGenerator)
    strategy_gen.build.return_value = (strategy, 10)
    generator = (
        CommonLevelGenerator()
        .withMapSize(60, 40)
        .withHallwayWidthRange((3, 3))
        .withCornerSizeRange((2, 2))
        .withEnemiesRange((2, 2))
        .withParametersGenerator(params_gen)
        .withStrategyGenerator(strategy_gen)
    )

    with patch(
        "generation.common_level_generator.random.randint",
        side_effect=[3, 2, 2, 15, 6, 10, 1, 12, 1, 13],
    ):
        game_map, enemies, section_finished = (
            generator.withSectionNumber(4).withHero(hero).withConsole(console).build()
        )

    assert isinstance(generator, ILevelGenerator)
    assert isinstance(game_map, Map)
    assert section_finished is False
    assert len(enemies) == 2
    assert all(isinstance(enemy, Monster) for enemy in enemies)
    hero.set_position.assert_called_once()
    assert (
        hero.set_position.call_args.args[0].get_x(),
        hero.set_position.call_args.args[0].get_y(),
    ) == (0, 0)
    assert params_gen.build.call_args_list == [call(), call()]
    assert params_gen.withSectionNumber.call_args_list == [call(4), call(4)]
    assert params_gen.withStrategyName.call_args_list == [
        call(strategy.get_name()),
        call(strategy.get_name()),
    ]
    assert strategy_gen.build.call_count == 2
    assert {enemy.get_params() for enemy in enemies} == {params}
    assert {enemy.get_strategy() for enemy in enemies} == {strategy}
    actual_positions = [e.get_position() for e in enemies]
    reference_positions = [Position(1, 12), Position(1, 13)]
    assert all(actual_positions[i] == reference_positions[i] for i in range(2))
    for enemy in enemies:
        position = enemy.get_position()
        assert position is not None
        cell = game_map.get_cells()[position.get_y() * game_map.get_width() + position.get_x()]
        assert not cell.is_wall()
        assert cell.get_object() is enemy
        assert not enemy.is_inactive()


def test_boss_level_generator_builds_map_places_hero_and_spawns_boss():
    console = MagicMock(spec=IModelSubscriber)
    hero = make_hero()
    params = ActorParams(30, 4, 7, 2)
    strategy = MagicMock(spec=IMonsterStrategy)
    attack = MagicMock(spec=IAreaAttack)
    params_gen = MagicMock(spec=MonsterParamsGenerator)
    params_gen.withSectionNumber.return_value = params_gen
    params_gen.build.return_value = params
    strategy_gen = MagicMock(spec=MonsterStrategyGenerator)
    strategy_gen.build.return_value = (strategy, 25)
    attack_gen = MagicMock(spec=MonsterAttackGenerator)
    attack_gen.build.return_value = attack
    generator = (
        BossLevelGenerator()
        .withMapSize(11, 9)
        .withHallwayWidth(3)
        .withParametersGenerator(params_gen)
        .withStrategyGenerator(strategy_gen)
        .withAttackGenerator(attack_gen)
    )

    game_map, enemies, section_finished = (
        generator.withSectionNumber(2).withHero(hero).withConsole(console).build()
    )

    assert isinstance(generator, ILevelGenerator)
    assert isinstance(game_map, Map)
    assert section_finished is True
    assert len(enemies) == 1
    boss = enemies[0]
    assert isinstance(boss, BossMonster)
    assert (boss.get_position().get_x(), boss.get_position().get_y()) == (5, 8)
    assert boss.get_params() is params
    assert boss.get_strategy() is strategy
    assert boss.get_attack() is attack
    position = boss.get_position()
    cell = game_map.get_cells()[position.get_y() * game_map.get_width() + position.get_x()]
    assert not cell.is_wall()
    assert cell.get_object() is boss
    assert not boss.is_inactive()
    hero.set_position.assert_called_once()
    assert (
        hero.set_position.call_args.args[0].get_x(),
        hero.set_position.call_args.args[0].get_y(),
    ) == (5, 0)
    params_gen.build.assert_called_once_with()
    params_gen.withSectionNumber.assert_called_once_with(2)
    strategy_gen.build.assert_called_once_with()
    attack_gen.build.assert_called_once_with()


def test_generator_restores_progress_before_boss():
    from generation.monster_factory import QueueMonsterFactory

    params_gen = MonsterParamsGenerator().withParamsPool([ActorParams(10, 0, 3, 1)])
    strategy_gen = (
        MonsterStrategyGenerator()
        .withStrategiesPool([SimpleMonsterStrategy()])
        .withExpByStrategy({"simple": 10})
    )
    attack_gen = MonsterAttackGenerator().withAttackPool([CircleAttack(1, 5)])
    boss = (
        BossLevelGenerator()
        .withMapSize(60, 40)
        .withHallwayWidth(3)
        .withParametersGenerator(params_gen)
        .withStrategyGenerator(strategy_gen)
        .withAttackGenerator(attack_gen)
    )
    generator = (
        CommonLevelGenerator()
        .withMonsterFactory(QueueMonsterFactory())
        .withMapSize(60, 40)
        .withHallwayWidthRange((3, 3))
        .withCornerSizeRange((2, 2))
        .withEnemiesRange((1, 1))
        .withParametersGenerator(params_gen)
        .withStrategyGenerator(strategy_gen)
        .withBossLevelGenerator(boss)
    )
    hero = make_hero()
    console = MagicMock(spec=IModelSubscriber)

    for _ in range(4):
        assert not generator.withSectionNumber(0).withHero(hero).withConsole(console).build()[2]
    restored = RandomLevelGeneratorLoader.load_from(RandomLevelGeneratorLoader.save_to(generator))
    _, enemies, section_end = (
        restored.withSectionNumber(0).withHero(hero).withConsole(console).build()
    )
    assert section_end
    assert isinstance(enemies[0], BossMonster)
    assert enemies[0].get_name() == "Староста очереди"
    assert not restored.withSectionNumber(1).withHero(hero).withConsole(console).build()[2]


@pytest.mark.parametrize(
    "factory_type, expected",
    [
        (
            "queue",
            {
                "Спорщик": "simple",
                "Растерянный посетитель": "passive",
                "Осторожный заявитель": "cowardly",
            },
        ),
        (
            "couriers",
            {
                "Настойчивый ходок": "simple",
                "Представитель по доверенности": "copying",
                "Опытный посредник": "cowardly",
            },
        ),
    ],
)
def test_factories_create_named_monsters_with_matching_strategies(factory_type, expected):
    from generation.monster_factory import monster_factory_from_name
    from monster_strategies.copying_monster_strategy import CopyingMonsterStrategy
    from monster_strategies.cowardly_monster_strategy import CowardlyMonsterStrategy
    from monster_strategies.passive_monster_strategy import PassiveMonsterStrategy
    from positioning import IMap

    factory = monster_factory_from_name(factory_type)
    strategies = [
        SimpleMonsterStrategy(),
        PassiveMonsterStrategy(),
        CowardlyMonsterStrategy(),
        CopyingMonsterStrategy(0.7),
    ]
    strategy_gen = (
        MonsterStrategyGenerator()
        .withStrategiesPool(strategies)
        .withExpByStrategy({s.get_name(): 9 for s in strategies})
    )
    params_gen = MonsterParamsGenerator().withParamsPool([ActorParams(10, 1, 3, 1)])
    for index, (name, strategy) in enumerate(expected.items()):
        with patch(
            "generation.monster_factory.choice",
            side_effect=lambda values, selected=index: values[selected],
        ):
            enemy = factory.create_monster(
                Position(1, 1), MagicMock(spec=IMap), 1, params_gen, strategy_gen
            )
        assert enemy.get_name() == name
        assert enemy.get_strategy().get_name() == strategy
        assert enemy.get_exp() == 9
        clone = enemy.clone()
        assert isinstance(clone, Monster)
        assert clone.get_name() == name


def test_factory_rejects_empty_matching_strategy_pool():
    from generation.monster_factory import CouriersMonsterFactory
    from monster_strategies.passive_monster_strategy import PassiveMonsterStrategy

    strategy_gen = (
        MonsterStrategyGenerator()
        .withStrategiesPool([PassiveMonsterStrategy()])
        .withExpByStrategy({})
    )
    with pytest.raises(ValueError, match="No strategies"):
        CouriersMonsterFactory().create_monster(
            Position(0, 0), MagicMock(), 1, MonsterParamsGenerator(), strategy_gen
        )


@pytest.mark.parametrize("prototype", [SimpleMonsterStrategy(), PassiveMonsterStrategy()])
def test_factory_gives_ordinary_monsters_independent_strategies(prototype):
    from generation.monster_factory import QueueMonsterFactory
    from positioning import IMap

    factory = QueueMonsterFactory()
    params_gen = MonsterParamsGenerator().withParamsPool([ActorParams(10, 0, 1, 1)])
    strategy_gen = (
        MonsterStrategyGenerator()
        .withStrategiesPool([prototype])
        .withExpByStrategy({prototype.get_name(): 10})
    )
    game_map = MagicMock(spec=IMap)

    first = factory.create_monster(Position(1, 1), game_map, 1, params_gen, strategy_gen)
    second = factory.create_monster(Position(2, 1), game_map, 1, params_gen, strategy_gen)

    assert first.get_strategy() is not prototype
    assert first.get_strategy() is not second.get_strategy()


def test_families_apply_distinct_stats_to_the_same_strategy():
    from generation.monster_factory import CouriersMonsterFactory, QueueMonsterFactory
    from positioning import IMap

    params_gen = MonsterParamsGenerator().withParamsPool([ActorParams(10, 1, 3, 1)])
    strategy_gen = (
        MonsterStrategyGenerator()
        .withStrategiesPool([SimpleMonsterStrategy()])
        .withExpByStrategy({"simple": 10})
    )
    game_map = MagicMock(spec=IMap)
    queue_enemy = QueueMonsterFactory().create_monster(
        Position(1, 1), game_map, 1, params_gen, strategy_gen
    )
    courier_enemy = CouriersMonsterFactory().create_monster(
        Position(1, 1), game_map, 1, params_gen, strategy_gen
    )
    assert queue_enemy.get_strategy().get_name() == courier_enemy.get_strategy().get_name()
    assert (queue_enemy.get_params().health, queue_enemy.get_params().attack) == (10, 3)
    assert (courier_enemy.get_params().health, courier_enemy.get_params().attack) == (12, 4)


@pytest.mark.parametrize(
    "factory_type, expected", [("queue", "Староста очереди"), ("couriers", "Главный ходок")]
)
def test_factory_creates_matching_boss(factory_type, expected):
    from generation.monster_factory import monster_factory_from_name

    factory = monster_factory_from_name(factory_type)
    params_gen = MonsterParamsGenerator().withParamsPool([ActorParams(20, 2, 5, 1)])
    strategy_gen = (
        MonsterStrategyGenerator()
        .withStrategiesPool([SimpleMonsterStrategy()])
        .withExpByStrategy({"simple": 100})
    )
    attack_gen = MonsterAttackGenerator().withAttackPool([CircleAttack(1, 5)])
    boss = factory.create_boss(Position(1, 1), MagicMock(), 1, params_gen, strategy_gen, attack_gen)
    assert boss.get_name() == expected
    clone = boss.clone()
    assert isinstance(clone, BossMonster)
    assert clone.get_name() == expected
    assert boss.get_exp() == 100
