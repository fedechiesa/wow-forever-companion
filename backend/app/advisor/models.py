from datetime import datetime, timezone
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator
from app.ingestion.auctionator_keys import normalize_item_key


def copper_range(value: str) -> str:
    if int(value) > 2**63 - 1:
        raise ValueError("copper exceeds int64")
    return value


Copper = Annotated[str, StringConstraints(pattern=r"^(0|[1-9][0-9]{0,18})$"), AfterValidator(copper_range)]
Money = Annotated[str, StringConstraints(pattern=r"^-?(0|[1-9][0-9]*)$")]

def canonical_item_key(value: str) -> str:
    if normalize_item_key(value)[0] != value:
        raise ValueError("use the complete canonical item key, including variant")
    return value


ItemKey = Annotated[str, StringConstraints(min_length=1, max_length=200), AfterValidator(canonical_item_key)]
Label = Annotated[str, StringConstraints(min_length=1, max_length=120)]
Reference = Annotated[str, StringConstraints(min_length=3, max_length=500)]
Count = Annotated[int, Field(strict=True, ge=0, le=1_000_000)]
Quantity = Annotated[int, Field(strict=True, ge=1, le=1_000_000)]


def utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("timezone required")
    return value.astimezone(timezone.utc)


Timestamp = Annotated[datetime, AfterValidator(utc)]


def uuid_string(value: str) -> str:
    if str(UUID(value)) != value:
        raise ValueError("canonical UUID required")
    return value


Identifier = Annotated[str, AfterValidator(uuid_string)]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_default=True)


class MarketSelectionEvidence(Contract):
    selected_at: Timestamp
    basis: Literal["explicit_user_in_game_comparison"]
    confidence: Literal["high_operational"]
    compared_materials: Annotated[int, Field(strict=True, ge=1, le=100)]
    maximum_difference_bps: Annotated[int, Field(strict=True, ge=0, le=10000)]
    statement: Reference
    limitations: list[str]


class TradingPolicy(Contract):
    minimum_profit_copper: Copper = "10000"
    minimum_roi_bps: Annotated[int, Field(strict=True, ge=0, le=100000)] = 1000
    exit_discount_bps: Annotated[int, Field(strict=True, ge=0, le=9000)] = 1000
    max_batches_per_recipe: Annotated[int, Field(strict=True, ge=1, le=50)] = 5
    max_plan_actions: Annotated[int, Field(strict=True, ge=1, le=50)] = 20
    priority: Literal["net_profit", "roi", "capital"] = "net_profit"
    disenchant_context: str = Field(default="unverified", max_length=120)
    forever_build: str = Field(default="unverified", max_length=80)


class AdvisorMarket(Contract):
    region: Literal["US", "EU", "KR", "TW"] = "US"
    ruleset: Literal["PvP", "Normal", "RP", "RP-PvP"] = "PvP"
    house: Literal["Horde", "Alliance", "Neutral"] = "Horde"
    economy_id: str = Field(default="", max_length=120, pattern=r"^[A-Za-z0-9:_-]*$")
    attested: bool = Field(default=False, strict=True)
    reference: str = Field(default="", max_length=500)
    auction_house_id: Annotated[int, Field(strict=True, ge=1)] | None = None
    api_ruleset_id: Annotated[int, Field(strict=True, ge=1)] | None = None
    selection_evidence: MarketSelectionEvidence | None = None

    @model_validator(mode="after")
    def identity(self):
        if self.attested and (not self.economy_id or len(self.reference.strip()) < 3):
            raise ValueError("confirm market with an economy ID and in-game reference")
        if self.auction_house_id is not None and (self.region != "US" or self.ruleset != "PvP" or self.house != "Horde"
                or self.auction_house_id != 113 or self.api_ruleset_id != 1 or not self.attested or self.selection_evidence is None):
            raise ValueError("official adapter requires explicitly selected US/PvP/Horde/113 and user evidence")
        return self

    @property
    def key(self):
        return f"{self.region}|{self.ruleset}|{self.house}|{self.economy_id}" + (f"|blizzard:{self.auction_house_id}" if self.auction_house_id else "")


class Profession(Contract):
    name: Label
    level: Annotated[int, Field(strict=True, ge=1, le=600)] | None = None


class Material(Contract):
    item_key: ItemKey
    quantity: Quantity


class InventoryItem(Contract):
    item_key: ItemKey
    quantity: Count


class AdvisorRecipe(Contract):
    id: str = Field(pattern=r"^[a-z0-9_-]{1,60}$")
    name: Label
    profession: Label
    skill_required: Annotated[int, Field(strict=True, ge=1, le=600)]
    known: bool = Field(default=False, strict=True)
    confirmed_in_game: bool = Field(default=False, strict=True)
    reference: Reference
    output_item: ItemKey
    output_quantity: Quantity = 1
    materials: list[Material] = Field(min_length=1, max_length=30)
    cooldown_hours: Annotated[int, Field(strict=True, ge=0, le=720)] = 0
    ready_at: Timestamp | None = None
    service_fee_copper: Copper = "0"
    sale_mode: Literal["auction", "service"] = "auction"
    customer_price_copper: Copper = "0"
    customer_materials: bool = Field(default=False, strict=True)
    confirmed_orders: Annotated[int, Field(strict=True, ge=0, le=1000)] = 0
    vendor_output_copper: Copper | None = None

    @model_validator(mode="after")
    def unique_materials(self):
        if self.sale_mode == "service" and self.output_quantity != 1:
            raise ValueError("services are quoted per confirmed order, with output_quantity=1")
        if len({m.item_key for m in self.materials}) != len(self.materials):
            raise ValueError("duplicate recipe materials")
        if any(m.item_key == self.output_item for m in self.materials):
            raise ValueError("recipe cannot consume its output")
        return self


class Consumable(Contract):
    item_key: ItemKey
    name: Label
    per_raid: Quantity
    recipe_id: str | None = Field(default=None, max_length=60)


class AdvisorProfile(Contract):
    character_name: Label = "Mi mago"
    character_class: Label = "Mage"
    race: Label = "Orc"
    level: Annotated[int, Field(strict=True, ge=1, le=60)] = 60
    faction: Literal["Horde", "Alliance"] = "Horde"
    primary_spec: Label = "Arcane/Fire"
    farming_spec: Label = "Frost"
    mount_percent: Annotated[int, Field(strict=True, ge=0, le=100)] = 60
    market: AdvisorMarket = Field(default_factory=AdvisorMarket)
    gold_copper: Copper = "4000000"
    reserve_copper: Copper = "1000000"
    operation_cap_copper: Copper = "500000"
    auction_cut_bps: Annotated[int, Field(strict=True, ge=0, le=3000)] = 500
    deposit_budget_copper: Copper = "0"
    raids_per_week: Annotated[int, Field(strict=True, ge=0, le=14)] = 2
    farming_minutes: Annotated[int, Field(strict=True, ge=0, le=1440)] = 60
    goal: Label = "Consumibles y montura épica"
    goal_copper: Copper | None = None
    professions: list[Profession] = Field(default_factory=lambda: [Profession(name="Tailoring"), Profession(name="Enchanting")], max_length=10)
    inventory: list[InventoryItem] = Field(default_factory=list, max_length=1000)
    recipes: list[AdvisorRecipe] = Field(default_factory=list, max_length=200)
    consumables: list[Consumable] = Field(default_factory=list, max_length=100)
    trading_policy: TradingPolicy = Field(default_factory=TradingPolicy)

    @model_validator(mode="after")
    def unique_entries(self):
        for values in ([p.name.casefold() for p in self.professions], [i.item_key for i in self.inventory],
                       [r.id for r in self.recipes], [c.item_key for c in self.consumables]):
            if len(values) != len(set(values)):
                raise ValueError("duplicate profile entries")
        if self.market.house != "Neutral" and self.market.house != self.faction:
            raise ValueError("character faction and auction house differ")
        if self.market.house == "Neutral" and self.auction_cut_bps < 1500:
            raise ValueError("neutral house requires at least 15% cut")
        return self


class ProfileView(Contract):
    revision: int
    updated_at: Timestamp | None
    profile: AdvisorProfile


class SaveProfile(Contract):
    expected_revision: Annotated[int, Field(strict=True, ge=0)]
    profile: AdvisorProfile


class ManualObservation(Contract):
    id: Identifier
    expected_revision: Annotated[int, Field(strict=True, ge=1)]
    item_key: ItemKey
    name: Label
    unit_price_copper: Copper
    quantity: Quantity
    kind: Literal["listing", "own_sale", "vendor"] = "listing"
    observed_at: Timestamp
    reference: Reference
    own_observation: Literal[True]

    @field_validator("own_observation", mode="before")
    @classmethod
    def strict_confirmation(cls, value):
        if value is not True:
            raise ValueError("explicit boolean confirmation required")
        return value

    @model_validator(mode="after")
    def positive_listing(self):
        if int(self.unit_price_copper) == 0:
            raise ValueError("positive unit price required")
        return self


class AdvisorQuote(Contract):
    id: str
    market_key: str
    item_key: ItemKey
    name: str
    unit_price_copper: Copper
    quantity: Quantity
    kind: Literal["listing", "own_sale", "vendor"]
    observed_at: Timestamp
    received_at: Timestamp
    reference: str
    source: Literal["manual_in_game"] = "manual_in_game"


class FarmSession(Contract):
    id: Identifier
    expected_revision: Annotated[int, Field(strict=True, ge=1)]
    farm_id: str = Field(pattern=r"^[a-z0-9_-]{1,60}$")
    route_name: Label
    patch: Label
    ended_at: Timestamp
    minutes: Annotated[int, Field(strict=True, ge=1, le=1440)]
    immediate_copper: Copper
    vendor_copper: Copper
    expenses_copper: Copper
    loot: list[Material] = Field(default_factory=list, max_length=100)
    notes: Reference

    @model_validator(mode="after")
    def unique_loot(self):
        if len({m.item_key for m in self.loot}) != len(self.loot):
            raise ValueError("duplicate session loot")
        return self


class SessionView(Contract):
    id: str
    farm_id: str
    route_name: str
    patch: str
    ended_at: Timestamp
    minutes: int
    immediate_copper: Copper
    vendor_copper: Copper
    expenses_copper: Copper
    loot: list[Material]
    notes: str
    character_context: str


class FarmDefinition(Contract):
    id: str
    name: str
    min_level: int
    character_class: str | None
    spec: str | None
    min_mount: int
    difficulty: str
    expected_loot: str
    patch_status: str
    minutes: int


class Evidence(Contract):
    id: str
    item_key: str
    price_copper: Money
    quantity: int
    observed_at: Timestamp
    reference: str
    source: str


class Recommendation(Contract):
    id: str
    module: Literal["crafting", "flipping", "farming", "consumables", "selling"]
    title: str
    action: str
    confidence: Literal["low", "medium"]
    risk: str
    capital_copper: Money
    net_copper: Money
    roi_bps: Money | None
    calculation: list[str]
    evidence: list[Evidence]
    session_ids: list[str] = Field(default_factory=list)
    conditional: bool = True


class Abstention(Contract):
    module: str
    subject: str
    reason: str


class ConsumableCost(Contract):
    item_key: str
    name: str
    quantity: int
    buy_copper: Money | None
    craft_copper: Money | None
    chosen: str


class AdvisorPlan(Contract):
    engine_version: Literal["gold-advisor-v1"] = "gold-advisor-v1"
    generated_at: Timestamp
    profile_revision: int
    market_key: str
    market_attested: bool
    spendable_copper: Money
    recommended_reserve_copper: Money
    raid_cost_copper: Money | None
    weekly_cost_copper: Money | None
    goal_remaining_copper: Money | None
    recommendations: list[Recommendation]
    abstentions: list[Abstention]
    consumables: list[ConsumableCost]
    quotes: list[AdvisorQuote]
    sessions: list[SessionView]
    farms: list[FarmDefinition]
    limitations: list[str]


class AdvisorSource(Contract):
    id: str
    name: str
    status: str
    url: str
    detail: str


class AdvisorSources(Contract):
    sources: list[AdvisorSource]
