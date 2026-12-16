from abc import ABC, abstractmethod

from hero import Hero
from map import Map
from monsters import IEnemy
from play_cycle import IModelSubscriber


class ILevelGenerator(ABC):
    @abstractmethod
    def build(self) -> tuple[Map, list[IEnemy], bool]:
        """Return the level map, enemies, and whether it ends the section."""
        # Последний элемент результата указывает, завершает ли созданный уровень секцию.
        pass

    def withSectionNumber(self, section_number: int) -> "ILevelGenerator":
        return self

    def withHero(self, hero: Hero) -> "ILevelGenerator":
        return self

    def withConsole(self, console: IModelSubscriber) -> "ILevelGenerator":
        return self
