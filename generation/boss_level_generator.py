from generation.level_generator_interface import ILevelGenerator
from generation.monster_attack_generator import MonsterAttackGenerator
from generation.monster_factory import IMonsterFactory
from generation.monster_params_generator import MonsterParamsGenerator
from generation.monster_strategy_generator import MonsterStrategyGenerator
from hero import Hero
from map import Map, MapBuilder
from monsters import BossMonster, IEnemy
from play_cycle import IModelSubscriber
from positioning import Position


class BossLevelGenerator(ILevelGenerator):
    def __init__(self) -> None:
        self.monster_factory: IMonsterFactory | None = None
        self.map_width: int
        self.map_height: int
        self.hallway_width: int
        self.params_gen: MonsterParamsGenerator
        self.strategy_gen: MonsterStrategyGenerator
        self.attack_gen: MonsterAttackGenerator
        self.section_number: int
        self.hero: Hero
        self.console: IModelSubscriber

    def withMapSize(self, width: int, height: int) -> "BossLevelGenerator":
        self.map_width = width
        self.map_height = height
        return self

    def withHallwayWidth(self, hallway_width: int) -> "BossLevelGenerator":
        self.hallway_width = hallway_width
        return self

    def withParametersGenerator(self, params_gen: MonsterParamsGenerator) -> "BossLevelGenerator":
        self.params_gen = params_gen
        return self

    def withStrategyGenerator(self, strategy_gen: MonsterStrategyGenerator) -> "BossLevelGenerator":
        self.strategy_gen = strategy_gen
        return self

    def withAttackGenerator(self, attack_gen: MonsterAttackGenerator) -> "BossLevelGenerator":
        self.attack_gen = attack_gen
        return self

    def withSectionNumber(self, section_number: int) -> "BossLevelGenerator":
        self.section_number = section_number
        return self

    def withHero(self, hero: Hero) -> "BossLevelGenerator":
        self.hero = hero
        return self

    def withConsole(self, console: IModelSubscriber) -> "BossLevelGenerator":
        self.console = console
        return self

    def build(self) -> tuple[Map, list[IEnemy], bool]:
        """Create a hallway level with the hero and a boss that ends the section."""
        # For now there will be only one type of map.
        # In the future, there can be randomly generated type of map
        # Simple hallway from top to bottom
        map_builder = MapBuilder(self.map_width, self.map_height, fill_with_walls=True)
        map_builder.fill_rectangle(
            (self.map_width - self.hallway_width) // 2,
            0,
            (self.map_width + self.hallway_width) // 2,
            self.map_height,
            False,
        )
        self.hero.set_position(Position(self.map_width // 2, 0))
        map_builder.add_hero(self.hero)
        map = map_builder.to_map(self.console)
        position = Position(self.map_width // 2, self.map_height - 1)
        if self.monster_factory is not None:
            boss = self.monster_factory.create_boss(
                position,
                map,
                self.section_number,
                self.params_gen,
                self.strategy_gen,
                self.attack_gen,
            )
        else:
            strategy, exp = self.strategy_gen.build()
            boss = BossMonster(
                self.params_gen.withSectionNumber(self.section_number).build(),
                position,
                map,
                strategy,
                self.attack_gen.build(),
                exp,
            )
        enemies = [boss]
        if not map.add_object(enemies[0]):
            raise ValueError("Cannot place boss on the map")
        # I love pyright so i have to copy list for it to be correct type
        return map, list(enemies), True
