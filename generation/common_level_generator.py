import random

from generation.boss_level_generator import BossLevelGenerator
from generation.level_generator_interface import ILevelGenerator
from generation.monster_params_generator import MonsterParamsGenerator
from generation.monster_strategy_generator import MonsterStrategyGenerator
from hero import Hero
from map import Map, MapBuilder
from monsters import IEnemy, Monster
from play_cycle import IModelSubscriber
from positioning import Position


class CommonLevelGenerator(ILevelGenerator):
    def __init__(self) -> None:
        self.map_width: int | None = None
        self.map_height: int | None = None
        self.hallway_width_range: tuple[int, int] | None = None
        self.corner_size_range: tuple[int, int] | None = None
        self.enemies_range: tuple[int, int] | None = None
        self.params_gen: MonsterParamsGenerator | None = None
        self.strategy_gen: MonsterStrategyGenerator | None = None
        self.boss_generator: BossLevelGenerator | None = None
        self.section_number: int | None = None
        self.hero: Hero | None = None
        self.console: IModelSubscriber | None = None
        self.level_in_section: int = 0
        self.legacy_progress: bool = False

    def withMapSize(self, width: int, height: int) -> "CommonLevelGenerator":
        self.map_width = width
        self.map_height = height
        return self

    def withHallwayWidthRange(self, hallway_width_range: tuple[int, int]) -> "CommonLevelGenerator":
        self.hallway_width_range = hallway_width_range
        return self

    def withCornerSizeRange(self, corner_size_range: tuple[int, int]) -> "CommonLevelGenerator":
        self.corner_size_range = corner_size_range
        return self

    def withEnemiesRange(self, enemies_range: tuple[int, int]) -> "CommonLevelGenerator":
        self.enemies_range = enemies_range
        return self

    def withParametersGenerator(self, params_gen: MonsterParamsGenerator) -> "CommonLevelGenerator":
        self.params_gen = params_gen
        return self

    def withStrategyGenerator(
        self, strategy_gen: MonsterStrategyGenerator
    ) -> "CommonLevelGenerator":
        self.strategy_gen = strategy_gen
        return self

    def withBossLevelGenerator(self, boss_generator: BossLevelGenerator) -> "CommonLevelGenerator":
        self.boss_generator = boss_generator
        return self

    def withSectionNumber(self, section_number: int) -> "CommonLevelGenerator":
        self.section_number = section_number
        return self

    def withHero(self, hero: Hero) -> "CommonLevelGenerator":
        self.hero = hero
        return self

    def withConsole(self, console: IModelSubscriber) -> "CommonLevelGenerator":
        self.console = console
        return self

    def withLevelInSection(self, level_in_section: int) -> "CommonLevelGenerator":
        self.level_in_section = level_in_section
        return self

    def withLegacyProgress(self, legacy_progress: bool) -> "CommonLevelGenerator":
        self.legacy_progress = legacy_progress
        return self

    def build(self) -> tuple[Map, list[IEnemy], bool]:
        """Generate the next regular level or the section's boss level."""
        levels_per_section = 5
        assert self.section_number is not None
        assert self.hero is not None
        assert self.console is not None
        if self.boss_generator is not None and self.level_in_section == levels_per_section - 1:
            boss_generator = self.boss_generator
            assert boss_generator is not None
            level = (
                boss_generator.withSectionNumber(self.section_number)
                .withHero(self.hero)
                .withConsole(self.console)
                .build()
            )
            self.level_in_section = 0
            return level
        assert self.hallway_width_range is not None
        assert self.corner_size_range is not None
        assert self.enemies_range is not None
        assert self.map_height is not None
        assert self.map_width is not None
        assert self.params_gen is not None
        assert self.strategy_gen is not None
        hallway_width = random.randint(self.hallway_width_range[0], self.hallway_width_range[1])
        corner_size = random.randint(self.corner_size_range[0], self.corner_size_range[1])
        enemies_count = random.randint(self.enemies_range[0], self.enemies_range[1])

        # For now there will be only one type of map.
        # In the future, there can be randomly generated type of map
        # Simple 2 corners hallway with side corners
        corner_y = random.randint(self.map_height // 3, self.map_height // 3 * 2)
        map_builder = MapBuilder(self.map_width, self.map_height, fill_with_walls=True)
        map_builder.fill_rectangle(0, 0, hallway_width, corner_y, False)
        map_builder.fill_rectangle(
            hallway_width, corner_y - hallway_width, self.map_width, corner_y, False
        )
        map_builder.fill_rectangle(
            self.map_width - hallway_width, corner_y, self.map_width, self.map_height, False
        )

        # Side corners
        up_start_corner_x = random.randint(
            2 * corner_size, self.map_width - hallway_width - 2 * corner_size
        )
        down_start_corner_x = random.randint(
            hallway_width + 2 * corner_size, self.map_width - 2 * corner_size
        )

        map_builder.fill_rectangle(
            up_start_corner_x,
            corner_y,
            up_start_corner_x + corner_size,
            corner_y + corner_size,
            False,
        )
        map_builder.fill_rectangle(
            down_start_corner_x,
            corner_y - hallway_width - 1 - corner_size,
            down_start_corner_x + corner_size,
            corner_y - hallway_width - 1,
            False,
        )

        self.hero.set_position(Position(0, 0))
        map_builder.add_hero(self.hero)
        map = map_builder.to_map(self.console)

        enemies = []
        occupied_positions = {(0, 0)}
        for _ in range(enemies_count):
            x = 0
            y = 0
            while (x, y) in occupied_positions:
                x = random.randint(0, self.map_width - 1)
                y = random.randint(corner_y - hallway_width, corner_y - 1)
            strategy, exp = self.strategy_gen.build()
            params = (
                self.params_gen.withSectionNumber(self.section_number)
                .withStrategyName(strategy.get_name())
                .build()
            )
            enemy = Monster(
                params,
                Position(x, y),
                map,
                strategy,
                exp,
            )
            if not map.add_object(enemy):
                raise ValueError("Cannot place enemy on the map")
            enemies.append(enemy)
            occupied_positions.add((x, y))

        self.level_in_section = (self.level_in_section + 1) % levels_per_section
        return map, list(enemies), False
