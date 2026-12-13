from generation.level_generator_interface import ILevelGenerator
from generation.monster_attack_generator import MonsterAttackGenerator
from generation.monster_params_generator import MonsterParamsGenerator
from generation.monster_strategy_generator import MonsterStrategyGenerator
from hero import Hero
from map import Map, MapBuilder
from monsters import BossMonster, IEnemy
from play_cycle import IModelSubscriber
from positioning import Position


class BossLevelGenerator(ILevelGenerator):
    def __init__(self) -> None:
        self.map_width: int | None = None
        self.map_height: int | None = None
        self.hallway_width: int | None = None
        self.params_gen: MonsterParamsGenerator | None = None
        self.strategy_gen: MonsterStrategyGenerator | None = None
        self.attack_gen: MonsterAttackGenerator | None = None
        self.section_number: int | None = None
        self.hero: Hero | None = None
        self.console: IModelSubscriber | None = None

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
        assert self.map_width is not None
        assert self.map_height is not None
        assert self.hallway_width is not None
        assert self.params_gen is not None
        assert self.strategy_gen is not None
        assert self.attack_gen is not None
        assert self.section_number is not None
        assert self.hero is not None
        assert self.console is not None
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
        strategy, exp = self.strategy_gen.build()
        enemies = [
            BossMonster(
                self.params_gen.withSectionNumber(self.section_number).build(),
                Position(self.map_width // 2, self.map_height - 1),
                map,
                strategy,
                self.attack_gen.build(),
                exp,
            )
        ]
        if not map.add_object(enemies[0]):
            raise ValueError("Cannot place boss on the map")
        # I love pyright so i have to copy list for it to be correct type
        return map, list(enemies), True
