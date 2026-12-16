from queue import Queue
from typing import cast

from bonuses import Certificate, IDCard
from game import IActor
from hero import Hero, IEvent
from monster_strategies.stateful_states.state_interface import NORMAL_HEALTH_THRESHOLD
from monster_strategies.stateful_strategy import StatefulStrategy
from monsters import BossMonster, Monster
from monsters.confusing_decorator import ConfusingDecorator
from monsters.enemy_interface import IEnemy
from positioning import IMap
from serializing.cell_object_loader import ICellObjectLoader
from serializing.generator_loader import RandomLevelGeneratorLoader
from serializing.one_time_bonus_loader import OneTimeBonusLoader
from serializing.position_loader import PositionLoader
from serializing.save_data import (
    ActorData,
    ActorType,
    AttackData,
    InventoryData,
    ParamsData,
    StateType,
)


class IActorLoader:
    """Convert heroes and enemies to and from save data."""

    @staticmethod
    def save_to(actor: IActor) -> ActorData:
        """Capture the state of a supported actor."""
        confusion_turns = None
        if isinstance(actor, ConfusingDecorator):
            confusion_turns = actor.get_remaining_turns()
            actor = actor.unwrap()
        if type(actor) not in (Hero, Monster, BossMonster):
            raise ValueError(f"Unsupported actor type: {type(actor).__name__}")
        actor = cast(Hero | Monster | BossMonster, actor)
        position = PositionLoader.save_to(actor.get_position())
        params = ParamsData.from_params(actor.get_params())
        if isinstance(actor, Hero):
            return ActorData(
                ActorType.HERO,
                params,
                position,
                False,
                actor.get_exp(),
                inventory=IActorLoader._save_inventory(actor),
                level_threshold=actor.get_level_threshold(),
                multiplier=actor.get_multiplier(),
            )
        strategy = actor.get_strategy()
        strategy_type, normal_strategy, copying_probability = (
            RandomLevelGeneratorLoader._save_strategy_details(strategy)
        )
        stateful_state = (
            StateType(strategy.get_state_name()) if isinstance(strategy, StatefulStrategy) else None
        )
        wrapped = confusion_turns is not None
        if isinstance(actor, BossMonster):
            return ActorData(
                ActorType.BOSS,
                params,
                position,
                wrapped,
                actor.get_exp(),
                strategy=strategy_type,
                normal_strategy=normal_strategy,
                stateful_state=stateful_state,
                name=actor.get_name(),
                copying_probability=copying_probability,
                attack=AttackData.from_attack(actor.get_attack()),
            )
        return ActorData(
            ActorType.MONSTER,
            params,
            position,
            wrapped,
            actor.get_exp(),
            strategy=strategy_type,
            normal_strategy=normal_strategy,
            stateful_state=stateful_state,
            name=actor.get_name(),
            copying_probability=copying_probability,
            confusion_turns=confusion_turns,
            max_health=actor.get_max_health(),
            recovery_turns=actor.get_recovery_turns(),
        )

    @staticmethod
    def _wrap(enemy: IEnemy, wrapped: bool, confusion_turns: int | None) -> IEnemy:
        if wrapped:
            return ConfusingDecorator(enemy, 3 if confusion_turns is None else confusion_turns)
        if confusion_turns is not None:
            raise ValueError("Unwrapped enemy cannot have confusion turns")
        return enemy

    @staticmethod
    def load_from(
        data: ActorData, event_queue: Queue[IEvent], game_map: IMap | None = None
    ) -> IActor:
        """Restore an actor, using a map when restoring an enemy."""
        params = data.params.to_params()
        exp = data.exp
        position = PositionLoader.load_from(data.position)
        if data.type is ActorType.HERO:
            if (
                data.inventory is None
                or data.strategy is not None
                or data.normal_strategy is not None
                or data.stateful_state is not None
                or data.max_health is not None
                or data.recovery_turns is not None
                or data.name is not None
                or data.copying_probability is not None
                or data.attack is not None
                or data.wrapped
                or data.confusion_turns is not None
                or data.level_threshold is None
                or data.multiplier is None
            ):
                raise ValueError("Invalid hero data")
            return IActorLoader._load_hero(data, params, position, event_queue)
        if data.inventory is not None or data.strategy is None:
            raise ValueError("Invalid monster data")
        if data.confusion_turns is not None and (not data.wrapped or data.confusion_turns <= 0):
            raise ValueError("Invalid confusion turns")
        if data.type is ActorType.BOSS and (data.wrapped or data.confusion_turns is not None):
            raise ValueError("Boss cannot be confused")
        if data.type is ActorType.BOSS and data.max_health is not None:
            raise ValueError("Boss cannot have monster max health")
        if data.type is ActorType.BOSS and data.recovery_turns is not None:
            raise ValueError("Boss cannot have monster recovery turns")
        if data.max_health is not None and (
            data.max_health <= 0 or data.max_health < params.health
        ):
            raise ValueError("Invalid monster max health")
        if data.recovery_turns is not None and not (
            0 <= data.recovery_turns < Monster.RECOVERY_PERIOD
        ):
            raise ValueError("Invalid monster recovery turns")
        if game_map is None:
            raise ValueError("A map is required to restore an enemy")
        strategy = RandomLevelGeneratorLoader._load_strategy(
            data.strategy, data.copying_probability, data.normal_strategy, data.stateful_state
        )
        if data.type is ActorType.MONSTER and data.attack is None:
            max_health = data.max_health
            if max_health is None:
                max_health = max(params.health, NORMAL_HEALTH_THRESHOLD)
            recovery_turns = 0 if data.recovery_turns is None else data.recovery_turns
            if (max_health is None or max_health == params.health) and recovery_turns == 0:
                monster = Monster(params, position, game_map, strategy, exp, data.name)
            else:
                monster = Monster(
                    params, position, game_map, strategy, exp, data.name, max_health, recovery_turns
                )
            return IActorLoader._wrap(monster, data.wrapped, data.confusion_turns)
        if data.type is ActorType.BOSS and data.attack is not None:
            return BossMonster(
                params, position, game_map, strategy, data.attack.to_attack(), exp, data.name
            )
        raise ValueError("Invalid actor type or attack")

    @staticmethod
    def _save_inventory(hero: Hero) -> InventoryData:
        cards = list(hero.get_id_cards())
        selected = hero.get_current_id_card()
        selected_index = next((index for index, card in enumerate(cards) if card is selected), None)
        if selected is not None and selected_index is None:
            raise ValueError("Current card is not in the inventory")
        return InventoryData(
            [OneTimeBonusLoader.save_to(bonus) for bonus in hero.get_one_time_bonuses()],
            [ICellObjectLoader.save_to(card) for card in cards],
            selected_index,
            [ICellObjectLoader.save_to(item) for item in hero.get_certificates()],
        )

    @staticmethod
    def _load_hero(data, params, position, event_queue):
        inv = data.inventory
        cards = [ICellObjectLoader.load_from(item) for item in inv.id_cards]
        certificates = [ICellObjectLoader.load_from(item) for item in inv.certificates]
        if any(type(card) is not IDCard for card in cards):
            raise ValueError("Invalid card in inventory")
        if any(type(item) is not Certificate for item in certificates):
            raise ValueError("Invalid certificate in inventory")
        cards = cast(list[IDCard], cards)
        certificates = cast(list[Certificate], certificates)
        index = inv.current_id
        if index is not None and not 0 <= index < len(cards):
            raise ValueError("Invalid current card index")
        hero = Hero.construct_from(
            params,
            position,
            [OneTimeBonusLoader.load_from(item) for item in inv.one_timers],
            cards,
            None if index is None else cards[index],
            certificates,
            event_queue,
            data.exp,
            data.level_threshold,
            data.multiplier,
        )
        if hero.is_inactive():
            raise ValueError("Cannot load a game after the hero has died")
        return hero
