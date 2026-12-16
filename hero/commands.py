from collections.abc import Callable

from hero.event_interface import IEvent
from hero.hero import Hero
from positioning import Direction


class MoveCommand(IEvent):
    def __init__(
        self,
        direction: Direction,
        on_result: Callable[[bool, str | None], None] | None = None,
    ):
        self._direction = direction
        self._on_result = on_result

    def accept_hero(self, hero: Hero) -> None:
        """Move or interact in the selected direction."""
        succeeded = hero.try_move(self._direction)
        hero.set_action_succeeded(succeeded)
        if self._on_result is not None:
            self._on_result(succeeded, None if succeeded else "Движение невозможно.")


class SpecialAttackCommand(IEvent):
    def __init__(
        self,
        ticks: int | None = None,
        on_result: Callable[[bool, str | None], None] | None = None,
    ):
        self._ticks = ticks
        self._on_result = on_result

    def accept_hero(self, hero: Hero) -> None:
        """Use the equipped special attack when available."""
        card = hero.get_current_id_card()
        if card is None:
            succeeded = False
            message = "Удостоверение не выбрано."
        elif self._ticks is not None and self._ticks - card.get_tick_since() < card.get_timeout():
            succeeded = False
            message = "Специальная атака ещё восстанавливается."
        else:
            succeeded = hero.special_attack()
            message = None
        hero.set_action_succeeded(succeeded)
        if self._on_result is not None:
            self._on_result(succeeded, message)


class UseItemCommand(IEvent):
    def __init__(self, index: int):
        self._index = index

    def accept_hero(self, hero: Hero) -> None:
        """Apply the selected consumable."""
        hero.use_one_timer(self._index)


class PassCommand(IEvent):
    def accept_hero(self, hero: Hero) -> None:
        """Finish one action without changing the hero."""


class SelectCardCommand(IEvent):
    def __init__(self, index: int, on_result: Callable[[bool, str | None], None]):
        self._index = index
        self._on_result = on_result

    def accept_hero(self, hero: Hero) -> None:
        """Select a card without spending an action."""
        if hero.chose_id_card():
            message = "Удостоверение уже выбрано."
        else:
            hero.use_id_card(self._index)
            message = "Удостоверение выбрано."
        hero.set_action_succeeded(False)
        self._on_result(False, message)
