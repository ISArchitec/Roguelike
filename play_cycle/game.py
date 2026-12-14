from collections.abc import Sequence
from copy import deepcopy
from datetime import UTC, datetime
from queue import Queue
from random import randrange, sample
from typing import cast

from bonuses import OneTimeBonus
from game import IActor
from generation import ILevelGenerator
from hero import Hero, IEvent
from map import Map
from monsters import IEnemy
from play_cycle import GlobalConfig, IModelSubscriber
from positioning import ICellObject, Position

_MAX_SECTION_PASSED = 5


class Game:
    def __init__(
        self,
        section_passed: int,
        level_generator: ILevelGenerator,
        map: Map,
        actors: Sequence[IActor],
        ticks: int,
        hero: Hero,
        console: IModelSubscriber,
        enemy_count: int,
        thing_got: int,
        is_section_end: bool,
        reward_placed: bool,
        save_date: datetime,
    ):
        if section_passed < 0 or ticks < 0:
            raise ValueError("Section and tick counters cannot be negative")
        self._section_passed = section_passed
        self._level_generator = level_generator
        self._map = map
        self._hero = hero
        self._actors: list[IActor] = [hero, *actors]
        self._actor_indices: dict[int, int] = {}
        for index, actor in enumerate(self._actors):
            self._actor_indices.setdefault(id(actor), index)
        self._ticks = ticks
        self._is_stopped = False
        self._console = console
        self._enemy_count = enemy_count
        self._thing_got = thing_got
        self._is_section_end = is_section_end
        self._reward_placed = reward_placed
        self._save_date = save_date
        self._map.set_on_terminate_object(self._count_down_on_terminate)
        self._map.set_on_replace_object(self._replace_actor)
        self._map.set_on_copy_object(self._register_copy)
        for card in self._hero.get_id_cards():
            card.set_tick_getter(self.get_ticks)

    @staticmethod
    def create_new(
        level_generator: ILevelGenerator, event_queue: Queue[IEvent], console: IModelSubscriber
    ) -> "Game":
        """Create a game with a new level, hero, and registered save date."""
        config = GlobalConfig.get_instance()
        params = config.get_initial_hero_params()
        one_timers = Game._create_initial_inventory(config)
        hero = Hero(
            params,
            Position(0, 0),
            one_timers,
            event_queue,
            0,
            config.get_start_threshold(),
            config.get_multiplier(),
        )
        map, enemies, is_section_end = (
            level_generator.withSectionNumber(0).withHero(hero).withConsole(console).build()
        )
        hero.set_map(map)
        save_date = datetime.now(UTC)
        game = Game(
            0,
            level_generator,
            map,
            enemies,
            0,
            hero,
            console,
            len(enemies),
            1,
            is_section_end,
            False,
            save_date,
        )
        config.register_save(save_date)
        return game

    @staticmethod
    def create_from(
        section_passed: int,
        level_generator: ILevelGenerator,
        map: Map,
        actors: Sequence[IActor],
        ticks: int,
        hero: Hero,
        console: IModelSubscriber,
        enemy_count: int,
        thing_got: int,
        is_section_end: bool,
        reward_placed: bool,
        save_date: datetime,
    ) -> "Game":
        """Restore a game from state if its save date is still valid."""
        if not GlobalConfig.get_instance().is_save_actual(save_date):
            raise ValueError("Save is no longer valid or was never registered")
        return Game(
            section_passed,
            level_generator,
            map,
            actors,
            ticks,
            hero,
            console,
            enemy_count,
            thing_got,
            is_section_end,
            reward_placed,
            save_date,
        )

    def run_game(self) -> None:
        """Run turns until stopped, victorious, or the hero dies."""
        while not self._is_stopped:
            if self.has_lost_level():
                GlobalConfig.get_instance().invalidate_save(self._save_date)
                self._console.on_lost()
                return
            if self.has_won_level():
                if self.has_won_totally():
                    self._console.on_total_won()
                    return
                self._console.on_won()
                self._advance_level()
            elif self._enemy_count == 0 and not self._reward_placed:
                self._place_level_reward()
            self._tick()

    def has_won_level(self) -> bool:
        """Return whether all enemies are defeated and all level items collected."""
        return self._enemy_count == 0 and self._thing_got == 0

    def has_lost_level(self) -> bool:
        """Return whether the hero has died on this level."""
        return self._hero.is_inactive()

    def has_won_totally(self) -> bool:
        """Return whether winning this level completes the final section."""
        return (
            self.has_won_level()
            and self._is_section_end
            and self._section_passed + 1 >= _MAX_SECTION_PASSED
        )

    def stop(self) -> None:
        """Stop the game loop after the current step."""
        self._is_stopped = True

    def get_ticks(self) -> int:
        """Return the number of completed game turns."""
        return self._ticks

    def get_save_date(self) -> datetime:
        """Return the date used to validate this game's save."""
        return self._save_date

    def _tick(self) -> None:
        for index in range(len(self._actors)):
            actor = self._actors[index]
            if isinstance(actor, ICellObject) and actor.is_inactive():
                continue
            cast(IActor, actor).step()
        self._ticks += 1
        self._map.draw()

    def get_section_passed(self) -> int:
        """Return the number of completed sections."""
        return self._section_passed

    def get_level_generator(self) -> ILevelGenerator:
        """Return this game's level generator."""
        return self._level_generator

    def get_map(self) -> Map:
        """Return the current level's map."""
        return self._map

    def get_actors(self) -> tuple[IActor, ...]:
        """Return current actors, starting with the hero."""
        return tuple(self._actors)

    def get_hero(self) -> Hero:
        """Return this game's hero."""
        return self._hero

    def get_enemy_count(self) -> int:
        """Return the number of enemies still alive."""
        return self._enemy_count

    def get_thing_got(self) -> int:
        """Return the number of items still to be collected."""
        return self._thing_got

    def get_is_section_end(self) -> bool:
        """Return whether the current level ends its section."""
        return self._is_section_end

    def get_reward_placed(self) -> bool:
        """Return whether a reward has been placed on this level."""
        return self._reward_placed

    def _count_down_on_terminate(self, exp: int) -> None:
        if self._enemy_count == 0:
            if self._thing_got == 0:
                raise ValueError("nothing to count")
            self._thing_got -= 1
        else:
            self._enemy_count -= 1
        if exp > 0:
            self._hero.add_exp(exp)

    def _replace_actor(self, old: IActor, new: IActor) -> None:
        index = self._actor_indices.get(id(old))
        if index is None or self._actors[index] is not old:
            return
        self._actors[index] = new
        del self._actor_indices[id(old)]
        self._actor_indices[id(new)] = index

    def _register_copy(self, obj: ICellObject) -> None:
        if not isinstance(obj, IEnemy):
            return
        self._actor_indices[id(obj)] = len(self._actors)
        self._actors.append(obj)
        self._enemy_count += 1

    @staticmethod
    def _create_initial_inventory(config: GlobalConfig) -> list[OneTimeBonus]:
        pool_size = config.get_initial_thing_pool_size()
        return [
            deepcopy(config.get_special_thing(randrange(pool_size)))
            for _ in range(config.get_initial_thing_count())
        ]

    def _place_level_reward(self) -> None:
        config = GlobalConfig.get_instance()
        if self._is_section_end:
            pool_size = config.get_boss_prize_pool_size()
            if pool_size < 2:
                raise ValueError("At least two boss prizes are required")
            cards = [
                deepcopy(config.get_boss_prizes(index)) for index in sample(range(pool_size), 2)
            ]
            selected_index = self._console.choose_from_cards(cards)
            if not 0 <= selected_index < len(cards):
                raise ValueError("Selected card index is outside the offered choices")
            reward = cards[selected_index]
            reward.set_tick_getter(self.get_ticks)
            reward.set_on_pickup(lambda: self._hero.add_id_card(reward))
        else:
            pool_size = config.get_certificate_pool_size()
            if pool_size == 0:
                raise ValueError("Certificate pool cannot be empty")
            reward = deepcopy(config.get_certificate(randrange(pool_size)))
            reward.set_on_pickup(lambda: self._hero.add_certificate(reward))
        self._place_randomly(reward)
        self._reward_placed = True

    def _place_randomly(self, obj: ICellObject) -> None:
        width, height = GlobalConfig.get_instance().get_map_size()
        for index in sample(range(width * height), width * height):
            obj.set_position(Position(index % width, index // width))
            if self._map.add_object(obj):
                return
        raise ValueError("No free cell is available for the level reward")

    def _advance_level(self) -> None:
        section_passed = self._section_passed
        if self._is_section_end:
            section_passed += 1
        new_map, enemies, is_section_end = (
            self._level_generator.withSectionNumber(section_passed)
            .withHero(self._hero)
            .withConsole(self._console)
            .build()
        )
        new_map.set_on_terminate_object(self._count_down_on_terminate)
        new_map.set_on_replace_object(self._replace_actor)
        new_map.set_on_copy_object(self._register_copy)
        self._hero.reset_id_card()
        self._hero.set_map(new_map)
        self._section_passed = section_passed
        self._is_section_end = is_section_end
        self._map = new_map
        self._actors = [self._hero, *enemies]
        self._actor_indices = {}
        for index, actor in enumerate(self._actors):
            self._actor_indices.setdefault(id(actor), index)
        self._enemy_count = len(enemies)
        self._thing_got = 1
        self._reward_placed = False
