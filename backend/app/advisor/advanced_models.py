from typing import Annotated, Literal
from pydantic import Field, model_validator
from .models import Contract, Copper, Money, ItemKey, Timestamp, Identifier, Reference, Quantity, Material


class PriceLevel(Contract):
    unit_numerator: Copper
    unit_denominator: Annotated[int, Field(strict=True, ge=1, le=1000000)]
    quantity: Annotated[int, Field(strict=True, ge=1, le=2147483647)]
    auction_id: str | None
    divisible: bool


class OrderBook(Contract):
    item_key: ItemKey
    item_id: Annotated[int, Field(strict=True, ge=1)]
    levels: list[PriceLevel]
    bid_only_units: int
    as_of: Timestamp
    source: Literal["blizzard_forever"] = "blizzard_forever"


class SnapshotView(Contract):
    id: str
    market_key: str
    listing_as_of: Timestamp
    commodity_as_of: Timestamp
    received_at: Timestamp
    namespace: str
    house_id: int
    content_hash: str
    item_count: int
    listing_count: int
    stale: bool = False
    primary_source: Literal["blizzard_forever","auctionator_verified"] = "blizzard_forever"
    depth_available: bool = True


class SelectMarket(Contract):
    request_id: Identifier
    expected_revision: Annotated[int, Field(strict=True, ge=0)]
    house_id: Literal[113] = 113
    compared_materials: Annotated[int, Field(strict=True, ge=1, le=100)] = 4
    maximum_difference_bps: Annotated[int, Field(strict=True, ge=0, le=10000)] = 200
    statement: Reference


class RefreshMarket(Contract):
    expected_revision: Annotated[int, Field(strict=True, ge=1)]


class PurchaseLine(Contract):
    item_key: str
    needed_quantity: int
    purchase_quantity: int
    inventory_quantity: int
    cost_copper: Money
    average_unit_copper: str
    maximum_unit_copper: Money
    auction_ids: list[str]
    price_levels: list[str]


class ExitComparison(Contract):
    exit: str
    net_receipts_copper: Money | None
    economic_profit_copper: Money | None
    margin_vs_materials_sale_copper: Money | None
    reason: str


class TradingAction(Contract):
    id: str
    strategy: Literal["craft", "shuffle", "green_disenchant", "service", "statistical_flip"]
    exit_method: str
    recipe_id: str | None
    title: str
    output_item: str
    output_quantity: int
    capital_copper: Money
    economic_cost_copper: Money
    estimated_net_copper: Money
    roi_bps: Money | None
    maximum_input_cost_copper: Money
    purchases: list[PurchaseLine]
    inventory_used: list[Material]
    market_used: list[Material]
    exits: list[ExitComparison]
    liquidity: str
    historical_sale_units: int
    executable: bool
    warnings: list[str]
    calculation: list[str]
    snapshot_id: str
    valuation_sources: list[str] = Field(default_factory=list)


class TradingOperation(Contract):
    id: str
    request_id: str
    market_key: str
    profile_revision: int
    created_at: Timestamp
    updated_at: Timestamp
    status: Literal["reserved", "executed", "settled", "cancelled"]
    action: TradingAction
    actual_cost_copper: Copper | None = None
    actual_gross_copper: Copper | None = None
    actual_fees_copper: Copper | None = None
    actual_inventory_basis_copper: Copper | None = None
    realized_profit_copper: Money | None = None
    estimate_error_copper: Money | None = None
    notes: str = ""
    actual_outcomes: list[Material] = Field(default_factory=list)


class ReservePlan(Contract):
    request_id: Identifier
    expected_revision: Annotated[int, Field(strict=True, ge=1)]
    snapshot_id: str
    action_ids: list[str] = Field(min_length=1, max_length=50)


class SettleOperation(Contract):
    expected_status: Literal["reserved", "executed"]
    status: Literal["executed", "settled", "cancelled"]
    actual_cost_copper: Copper | None = None
    actual_gross_copper: Copper | None = None
    actual_fees_copper: Copper | None = None
    actual_inventory_basis_copper: Copper | None = None
    notes: str = Field(default="", max_length=1000)
    actual_outcomes: list[Material] = Field(default_factory=list,max_length=100)

    @model_validator(mode="after")
    def realized(self):
        if self.status == "executed" and self.actual_cost_copper is None:
            raise ValueError("record actual cash spent before marking an operation executed")
        if self.status == "settled" and any(x is None for x in (self.actual_cost_copper,self.actual_gross_copper,self.actual_fees_copper)):
            raise ValueError("settlement requires actual costs, gross receipts and fees")
        return self


class TradingOperations(Contract):
    operations: list[TradingOperation]


class SourceDatum(Contract):
    source: str
    price_copper: str
    effective_at: Timestamp | None
    received_at: Timestamp
    age_seconds: int | None
    eligible: bool
    contains_depth: bool
    reference: str


class SourceComparison(Contract):
    item_key: str
    preferred_source: str | None
    blizzard_price_copper: str | None
    auctionator_price_copper: str | None
    effective_at: Timestamp | None
    difference_bps: str | None
    reasons: list[str]
    references: list[str]
    observations: list[SourceDatum] = Field(default_factory=list)


class HybridSourceStatus(Contract):
    periodic_enabled: bool
    refresh_seconds: int
    official_retention_days: int
    last_attempt: Timestamp | None
    last_success: Timestamp | None
    updater_status: str
    persisted_native_launch_states: int
    reviewed_binding_count: int
    notes: list[str]


class TradingPlan(Contract):
    engine_version: Literal["gold-advisor-depth-v2"] = "gold-advisor-depth-v2"
    generated_at: Timestamp
    profile_revision: int
    snapshot: SnapshotView | None
    budget_copper: Money
    committed_copper: Money
    selected_capital_copper: Money
    unallocated_copper: Money
    estimated_net_copper: Money
    selected: list[TradingAction]
    ranking: list[TradingAction]
    warnings: list[str]
    abstentions: list[str]
    optimization: str
    source_comparisons: list[SourceComparison] = Field(default_factory=list)
    source_notes: list[str] = Field(default_factory=list)


class DepthQuote(Contract):
    snapshot: SnapshotView
    item_key: str
    requested_quantity: int
    purchased_quantity: int
    total_available: int
    cost_copper: Money | None
    average_unit_copper: str | None
    marginal_unit_copper: str | None
    levels: list[PriceLevel]
    warnings: list[str]
