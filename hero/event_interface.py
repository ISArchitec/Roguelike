from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from hero.hero import Hero


class IEvent(ABC):
    @abstractmethod
    def accept_hero(self, hero: "Hero") -> None:
        """Dispatch this event to the hero to perform its action."""
        pass
