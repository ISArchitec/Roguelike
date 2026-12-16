from dataclasses import asdict, dataclass
from enum import StrEnum

from area_attacks import CircleAttack, StraightAttack, WaveAttack
from game import ActorParams, IAreaAttack
from positioning import Direction


class ActorType(StrEnum):
    """Supported actor types in a save."""

    HERO = "hero"
    MONSTER = "monster"
    BOSS = "boss"


class ObjectType(StrEnum):
    """Supported collectible types in a save."""

    CERTIFICATE = "certificate"
    ID_CARD = "id_card"


class AttackType(StrEnum):
    """Supported attack types in a save."""

    CIRCLE = "circle"
    STRAIGHT = "straight"
    WAVE = "wave"


class StrategyType(StrEnum):
    """Supported enemy strategies in a save."""

    SIMPLE = "simple"
    PASSIVE = "passive"
    COWARDLY = "cowardly"
    COPYING = "copying"
    PATROLLING = "patrolling"
    STATEFUL = "stateful"


class StateType(StrEnum):
    """Supported states of a stateful enemy in a save."""

    NORMAL = "normal"
    COWARDLY = "cowardly"
    PATROLLING = "patrolling"


class LevelGeneratorType(StrEnum):
    """Supported level generators in a save."""

    COMMON = "common"
    BOSS = "boss"


@dataclass
class PositionData:
    """A position on the map."""

    x: int
    y: int


@dataclass
class ParamsData:
    """Actor statistics or item modifiers."""

    health: int
    defence: int
    attack: int
    speed: int

    @classmethod
    def from_params(cls, params: ActorParams) -> "ParamsData":
        """Capture actor parameters."""
        return cls(params.health, params.defence, params.attack, params.speed)

    def to_params(self) -> ActorParams:
        """Restore actor parameters."""
        return ActorParams(self.health, self.defence, self.attack, self.speed)


@dataclass
class AttackData:
    """Configuration of an area attack."""

    type: AttackType
    radius: int | None = None
    force: int | None = None
    length: int | None = None
    direction: str | None = None
    forces: list[int] | None = None

    @classmethod
    def from_attack(cls, attack: IAreaAttack) -> "AttackData":
        """Capture the configuration of a supported attack."""
        if type(attack) is CircleAttack:
            return cls(AttackType.CIRCLE, radius=attack.get_radius(), force=attack.get_force())
        if type(attack) is StraightAttack:
            return cls(
                AttackType.STRAIGHT,
                length=attack.get_length(),
                force=attack.get_force(),
                direction=attack.get_direction().name,
            )
        if type(attack) is WaveAttack:
            return cls(AttackType.WAVE, forces=list(attack.get_forces()))
        raise ValueError(f"Unsupported attack type: {type(attack).__name__}")

    def to_attack(self) -> IAreaAttack:
        """Restore a supported attack from its configuration."""
        if self.type is AttackType.CIRCLE:
            if self.radius is None or self.force is None or self.radius < 0 or self.force < 0:
                raise ValueError("Invalid circle attack")
            return CircleAttack(self.radius, self.force)
        if self.type is AttackType.STRAIGHT:
            if (
                self.length is None
                or self.force is None
                or self.direction is None
                or self.length < 0
                or self.force < 0
            ):
                raise ValueError("Invalid straight attack")
            try:
                return StraightAttack(self.length, Direction[self.direction], self.force)
            except KeyError as error:
                raise ValueError("Invalid attack direction") from error
        if self.type is AttackType.WAVE:
            if self.forces is None or any(force < 0 for force in self.forces):
                raise ValueError("Invalid wave attack")
            return WaveAttack(self.forces)
        raise ValueError(f"Unsupported attack type: {self.type!r}")


@dataclass
class ObjectData:
    """State of a collectible map object."""

    type: ObjectType
    position: PositionData | None
    params: ParamsData | None = None
    attack: AttackData | None = None
    timeout: int | None = None
    tick_since: int | None = None


@dataclass
class BonusData:
    """State of a one-time bonus."""

    modifier: ParamsData


@dataclass
class InventoryData:
    """Hero inventory and selected ID card."""

    one_timers: list[BonusData]
    id_cards: list[ObjectData]
    current_id: int | None
    certificates: list[ObjectData]


@dataclass
class ActorData:
    """State of a hero or an enemy."""

    type: ActorType
    params: ParamsData
    position: PositionData
    wrapped: bool
    exp: int = 0
    inventory: InventoryData | None = None
    strategy: StrategyType | None = None
    attack: AttackData | None = None
    confusion_turns: int | None = None
    level_threshold: int | None = None
    multiplier: float | None = None
    copying_probability: float | None = None
    name: str | None = None
    normal_strategy: StrategyType | None = None
    stateful_state: StateType | None = None
    max_health: int | None = None
    recovery_turns: int | None = None


@dataclass
class CellData:
    """A map cell and its contents."""

    wall: bool
    actor_index: int | None = None
    object: ObjectData | None = None


@dataclass
class MapData:
    """Map dimensions and ordered cells."""

    width: int
    height: int
    cells: list[CellData]


@dataclass
class RangeData:
    """Inclusive bounds used by a level generator."""

    minimum: int
    maximum: int


@dataclass
class GeneratorData:
    """Configuration needed to restore a level generator."""

    type: LevelGeneratorType
    width: int
    height: int
    params_pool: list[ParamsData]
    strategies_pool: list[StrategyType]
    hallway_width: int | None = None
    hallway_width_range: RangeData | None = None
    corner_size_range: RangeData | None = None
    enemies_range: RangeData | None = None
    attacks_pool: list[AttackData] | None = None
    params_by_strategy: dict[str, ParamsData | int] | None = None
    copying_probabilities: list[float | None] | None = None
    monster_factory: str | None = None
    normal_strategies: list[StrategyType | None] | None = None


@dataclass
class GameData:
    """Complete versioned game snapshot."""

    version: int
    generator: GeneratorData
    section_passed: int
    ticks: int
    enemy_count: int
    thing_got: int
    is_section_end: bool
    reward_placed: bool
    save_date: str
    actors: list[ActorData]
    map: MapData


@dataclass
class SaveFileData:
    """A game snapshot and its checksum."""

    snapshot: GameData
    checksum: str


class SaveDataCodec:
    """Convert typed snapshots to and from JSON-compatible values."""

    @staticmethod
    def to_dict(data: GameData | SaveFileData) -> dict:
        """Convert a snapshot into JSON-compatible data."""
        result = SaveDataCodec._omit_none(asdict(data))
        snapshot = data.snapshot if isinstance(data, SaveFileData) else data
        generator = snapshot.generator
        boss = getattr(generator, "boss", None)
        if boss is not None:
            serialized = (
                result["snapshot"]["generator"]
                if isinstance(data, SaveFileData)
                else result["generator"]
            )
            serialized["level_in_section"] = vars(generator)["level_in_section"]
            serialized["boss"] = SaveDataCodec._omit_none(asdict(boss))
        return result

    @staticmethod
    def file_from_dict(data: dict) -> SaveFileData:
        """Validate and decode a save file envelope."""
        try:
            SaveDataCodec._fields(data, {"snapshot", "checksum"})
            return SaveFileData(
                SaveDataCodec._game(data["snapshot"]), SaveDataCodec._string(data["checksum"])
            )
        except (KeyError, TypeError, AttributeError) as error:
            raise ValueError("Invalid save data") from error

    @staticmethod
    def _omit_none(value):
        if isinstance(value, dict):
            return {
                key: SaveDataCodec._omit_none(item)
                for key, item in value.items()
                if item is not None
            }
        if isinstance(value, list):
            return [SaveDataCodec._omit_none(item) for item in value]
        return value

    @staticmethod
    def _fields(data, required: set[str], optional: frozenset[str] = frozenset()) -> None:
        if (
            not isinstance(data, dict)
            or not required <= data.keys()
            or data.keys() - required - optional
        ):
            raise ValueError("Invalid fields in save data")

    @staticmethod
    def _integer(value) -> int:
        if type(value) is not int:
            raise ValueError("Invalid save value")
        return value

    @staticmethod
    def _float(value) -> float:
        if type(value) not in (int, float):
            raise ValueError("Invalid save value")
        return float(value)

    @staticmethod
    def _boolean(value) -> bool:
        if type(value) is not bool:
            raise ValueError("Invalid save value")
        return value

    @staticmethod
    def _string(value) -> str:
        if type(value) is not str:
            raise ValueError("Invalid save value")
        return value

    @staticmethod
    def _list(value, loader) -> list:
        if not isinstance(value, list):
            raise ValueError("Invalid save list")
        return [loader(item) for item in value]

    @staticmethod
    def _position(data) -> PositionData:
        SaveDataCodec._fields(data, {"x", "y"})
        return PositionData(SaveDataCodec._integer(data["x"]), SaveDataCodec._integer(data["y"]))

    @staticmethod
    def _params(data) -> ParamsData:
        names = ("health", "defence", "attack", "speed")
        SaveDataCodec._fields(data, set(names))
        return ParamsData(*(SaveDataCodec._integer(data[name]) for name in names))

    @staticmethod
    def _attack(data) -> AttackData:
        SaveDataCodec._fields(
            data, {"type"}, frozenset({"radius", "force", "length", "direction", "forces"})
        )
        attack_type = AttackType(SaveDataCodec._string(data["type"]))
        required = {
            AttackType.CIRCLE: {"type", "radius", "force"},
            AttackType.STRAIGHT: {"type", "length", "direction", "force"},
            AttackType.WAVE: {"type", "forces"},
        }
        SaveDataCodec._fields(data, required[attack_type])
        return AttackData(
            attack_type,
            radius=SaveDataCodec._integer(data["radius"]) if "radius" in data else None,
            force=SaveDataCodec._integer(data["force"]) if "force" in data else None,
            length=SaveDataCodec._integer(data["length"]) if "length" in data else None,
            direction=SaveDataCodec._string(data["direction"]) if "direction" in data else None,
            forces=SaveDataCodec._list(data["forces"], SaveDataCodec._integer)
            if "forces" in data
            else None,
        )

    @staticmethod
    def _item(data) -> ObjectData:
        SaveDataCodec._fields(
            data, {"type"}, frozenset({"position", "params", "attack", "timeout", "tick_since"})
        )
        kind = ObjectType(SaveDataCodec._string(data["type"]))
        required = (
            {"type", "params"}
            if kind is ObjectType.CERTIFICATE
            else {"type", "attack", "timeout", "tick_since"}
        )
        SaveDataCodec._fields(data, required, frozenset({"position"}))
        return ObjectData(
            kind,
            SaveDataCodec._position(data["position"]) if "position" in data else None,
            params=SaveDataCodec._params(data["params"]) if "params" in data else None,
            attack=SaveDataCodec._attack(data["attack"]) if "attack" in data else None,
            timeout=SaveDataCodec._integer(data["timeout"]) if "timeout" in data else None,
            tick_since=SaveDataCodec._integer(data["tick_since"]) if "tick_since" in data else None,
        )

    @staticmethod
    def _bonus(data) -> BonusData:
        SaveDataCodec._fields(data, {"modifier"})
        return BonusData(SaveDataCodec._params(data["modifier"]))

    @staticmethod
    def _inventory(data) -> InventoryData:
        SaveDataCodec._fields(
            data, {"one_timers", "id_cards", "certificates"}, frozenset({"current_id"})
        )
        return InventoryData(
            SaveDataCodec._list(data["one_timers"], SaveDataCodec._bonus),
            SaveDataCodec._list(data["id_cards"], SaveDataCodec._item),
            SaveDataCodec._integer(data["current_id"]) if "current_id" in data else None,
            SaveDataCodec._list(data["certificates"], SaveDataCodec._item),
        )

    @staticmethod
    def _actor(data) -> ActorData:
        common = {"type", "params", "position"}
        optional = frozenset(
            {
                "inventory",
                "strategy",
                "attack",
                "wrapped",
                "confusion_turns",
                "exp",
                "level_threshold",
                "multiplier",
                "copying_probability",
                "name",
                "normal_strategy",
                "stateful_state",
                "max_health",
                "recovery_turns",
            }
        )
        SaveDataCodec._fields(data, common, optional)
        kind = ActorType(SaveDataCodec._string(data["type"]))
        required = common | ({"inventory"} if kind is ActorType.HERO else {"strategy"})
        if kind is ActorType.BOSS:
            required.add("attack")
        if kind is ActorType.HERO:
            required |= {"exp", "level_threshold", "multiplier"}
        else:
            required.add("exp")
        SaveDataCodec._fields(
            data,
            required,
            frozenset(
                {
                    "wrapped",
                    "confusion_turns",
                    "copying_probability",
                    "name",
                    "normal_strategy",
                    "stateful_state",
                    "max_health",
                    "recovery_turns",
                }
            ),
        )
        return ActorData(
            kind,
            SaveDataCodec._params(data["params"]),
            SaveDataCodec._position(data["position"]),
            wrapped=SaveDataCodec._boolean(data["wrapped"]) if "wrapped" in data else False,
            inventory=SaveDataCodec._inventory(data["inventory"]) if "inventory" in data else None,
            strategy=StrategyType(SaveDataCodec._string(data["strategy"]))
            if "strategy" in data
            else None,
            attack=SaveDataCodec._attack(data["attack"]) if "attack" in data else None,
            confusion_turns=SaveDataCodec._integer(data["confusion_turns"])
            if "confusion_turns" in data
            else None,
            exp=(SaveDataCodec._integer(data["exp"]) if "exp" in data else 0),
            level_threshold=(
                SaveDataCodec._integer(data["level_threshold"])
                if "level_threshold" in data
                else None
            ),
            multiplier=(SaveDataCodec._float(data["multiplier"]) if "multiplier" in data else None),
            name=SaveDataCodec._string(data["name"]) if "name" in data else None,
            copying_probability=(
                SaveDataCodec._float(data["copying_probability"])
                if "copying_probability" in data
                else None
            ),
            normal_strategy=(
                StrategyType(SaveDataCodec._string(data["normal_strategy"]))
                if "normal_strategy" in data
                else None
            ),
            stateful_state=(
                StateType(SaveDataCodec._string(data["stateful_state"]))
                if "stateful_state" in data
                else None
            ),
            max_health=(
                SaveDataCodec._integer(data["max_health"]) if "max_health" in data else None
            ),
            recovery_turns=(
                SaveDataCodec._integer(data["recovery_turns"]) if "recovery_turns" in data else None
            ),
        )

    @staticmethod
    def _cell(data) -> CellData:
        SaveDataCodec._fields(data, {"wall"}, frozenset({"actor_index", "object"}))
        return CellData(
            SaveDataCodec._boolean(data["wall"]),
            actor_index=SaveDataCodec._integer(data["actor_index"])
            if "actor_index" in data
            else None,
            object=SaveDataCodec._item(data["object"]) if "object" in data else None,
        )

    @staticmethod
    def _map(data) -> MapData:
        SaveDataCodec._fields(data, {"width", "height", "cells"})
        return MapData(
            SaveDataCodec._integer(data["width"]),
            SaveDataCodec._integer(data["height"]),
            SaveDataCodec._list(data["cells"], SaveDataCodec._cell),
        )

    @staticmethod
    def _range(data) -> RangeData:
        SaveDataCodec._fields(data, {"minimum", "maximum"})
        return RangeData(
            SaveDataCodec._integer(data["minimum"]), SaveDataCodec._integer(data["maximum"])
        )

    @staticmethod
    def _generator(data) -> GeneratorData:
        common = {"type", "width", "height", "params_pool", "strategies_pool"}
        optional = {
            "hallway_width",
            "hallway_width_range",
            "corner_size_range",
            "enemies_range",
            "attacks_pool",
            "level_in_section",
            "boss",
            "params_by_strategy",
            "copying_probabilities",
            "monster_factory",
            "normal_strategies",
        }
        SaveDataCodec._fields(data, common, frozenset(optional))
        kind = LevelGeneratorType(SaveDataCodec._string(data["type"]))
        if kind is LevelGeneratorType.COMMON:
            required = common | {"hallway_width_range", "corner_size_range", "enemies_range"}
            if "boss" in data or "level_in_section" in data:
                required |= {"boss", "level_in_section"}
        else:
            required = common | {"hallway_width", "attacks_pool"}
        SaveDataCodec._fields(
            data,
            required,
            frozenset(
                {
                    "params_by_strategy",
                    "copying_probabilities",
                    "monster_factory",
                    "normal_strategies",
                }
            ),
        )
        mapping = data.get("params_by_strategy")
        if mapping is not None and not isinstance(mapping, dict):
            raise ValueError("Invalid strategy parameter mapping")
        result = GeneratorData(
            type=kind,
            width=SaveDataCodec._integer(data["width"]),
            height=SaveDataCodec._integer(data["height"]),
            params_pool=SaveDataCodec._list(data["params_pool"], SaveDataCodec._params),
            strategies_pool=SaveDataCodec._list(data["strategies_pool"], SaveDataCodec._strategy),
            monster_factory=SaveDataCodec._string(data["monster_factory"])
            if "monster_factory" in data
            else None,
            copying_probabilities=SaveDataCodec._list(
                data["copying_probabilities"],
                lambda value: None if value is None else SaveDataCodec._float(value),
            )
            if "copying_probabilities" in data
            else None,
            normal_strategies=SaveDataCodec._list(
                data["normal_strategies"],
                lambda value: None if value is None else SaveDataCodec._strategy(value),
            )
            if "normal_strategies" in data
            else None,
            params_by_strategy={
                SaveDataCodec._string(k): (
                    SaveDataCodec._params(v) if isinstance(v, dict) else SaveDataCodec._integer(v)
                )
                for k, v in mapping.items()
            }
            if mapping is not None
            else None,
            hallway_width=SaveDataCodec._integer(data["hallway_width"])
            if "hallway_width" in data
            else None,
            hallway_width_range=SaveDataCodec._range(data["hallway_width_range"])
            if "hallway_width_range" in data
            else None,
            corner_size_range=SaveDataCodec._range(data["corner_size_range"])
            if "corner_size_range" in data
            else None,
            enemies_range=SaveDataCodec._range(data["enemies_range"])
            if "enemies_range" in data
            else None,
            attacks_pool=SaveDataCodec._list(data["attacks_pool"], SaveDataCodec._attack)
            if "attacks_pool" in data
            else None,
        )
        if "boss" in data:
            vars(result)["level_in_section"] = SaveDataCodec._integer(data["level_in_section"])
            vars(result)["boss"] = SaveDataCodec._generator(data["boss"])
        return result

    @staticmethod
    def _strategy(data) -> StrategyType:
        return StrategyType(SaveDataCodec._string(data))

    @staticmethod
    def _game(data) -> GameData:
        required = {
            "version",
            "generator",
            "section_passed",
            "ticks",
            "enemy_count",
            "thing_got",
            "is_section_end",
            "reward_placed",
            "save_date",
            "actors",
            "map",
        }
        SaveDataCodec._fields(data, required)
        return GameData(
            SaveDataCodec._integer(data["version"]),
            SaveDataCodec._generator(data["generator"]),
            SaveDataCodec._integer(data["section_passed"]),
            SaveDataCodec._integer(data["ticks"]),
            SaveDataCodec._integer(data["enemy_count"]),
            SaveDataCodec._integer(data["thing_got"]),
            SaveDataCodec._boolean(data["is_section_end"]),
            SaveDataCodec._boolean(data["reward_placed"]),
            SaveDataCodec._string(data["save_date"]),
            SaveDataCodec._list(data["actors"], SaveDataCodec._actor),
            SaveDataCodec._map(data["map"]),
        )
