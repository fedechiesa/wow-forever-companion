// Generated from FastAPI OpenAPI. Run scripts/generate-api-contracts.py; do not edit.
export interface Abstention {
  module: string;
  subject: string;
  reason: string;
}

export interface AdvisorMarket {
  region?: "US" | "EU" | "KR" | "TW";
  ruleset?: "PvP" | "Normal" | "RP" | "RP-PvP";
  house?: "Horde" | "Alliance" | "Neutral";
  economy_id?: string;
  attested?: boolean;
  reference?: string;
  auction_house_id?: number | null;
  api_ruleset_id?: number | null;
  selection_evidence?: MarketSelectionEvidence | null;
}

export interface AdvisorPlan {
  engine_version?: "gold-advisor-v1";
  generated_at: string;
  profile_revision: number;
  market_key: string;
  market_attested: boolean;
  spendable_copper: string;
  recommended_reserve_copper: string;
  raid_cost_copper: string | null;
  weekly_cost_copper: string | null;
  goal_remaining_copper: string | null;
  recommendations: Array<Recommendation>;
  abstentions: Array<Abstention>;
  consumables: Array<ConsumableCost>;
  quotes: Array<AdvisorQuote>;
  sessions: Array<SessionView>;
  farms: Array<FarmDefinition>;
  limitations: Array<string>;
}

export interface AdvisorProfile {
  character_name?: string;
  character_class?: string;
  race?: string;
  level?: number;
  faction?: "Horde" | "Alliance";
  primary_spec?: string;
  farming_spec?: string;
  mount_percent?: number;
  market?: AdvisorMarket;
  gold_copper?: string;
  reserve_copper?: string;
  operation_cap_copper?: string;
  auction_cut_bps?: number;
  deposit_budget_copper?: string;
  raids_per_week?: number;
  farming_minutes?: number;
  goal?: string;
  goal_copper?: string | null;
  professions?: Array<Profession>;
  inventory?: Array<InventoryItem>;
  recipes?: Array<AdvisorRecipe>;
  consumables?: Array<Consumable>;
  trading_policy?: TradingPolicy;
}

export interface AdvisorQuote {
  id: string;
  market_key: string;
  item_key: string;
  name: string;
  unit_price_copper: string;
  quantity: number;
  kind: "listing" | "own_sale" | "vendor";
  observed_at: string;
  received_at: string;
  reference: string;
  source?: "manual_in_game";
}

export interface AdvisorRecipe {
  id: string;
  name: string;
  profession: string;
  skill_required: number;
  known?: boolean;
  confirmed_in_game?: boolean;
  reference: string;
  output_item: string;
  output_quantity?: number;
  materials: Array<Material>;
  cooldown_hours?: number;
  ready_at?: string | null;
  service_fee_copper?: string;
  sale_mode?: "auction" | "service";
  customer_price_copper?: string;
  customer_materials?: boolean;
  confirmed_orders?: number;
  vendor_output_copper?: string | null;
}

export interface AdvisorSource {
  id: string;
  name: string;
  status: string;
  url: string;
  detail: string;
}

export interface AdvisorSources {
  sources: Array<AdvisorSource>;
}

export interface BucketPoint {
  scan_day: number;
  bucket_start?: string | null;
  market_observed: boolean;
  daily_minimum?: number | null;
  daily_highest_minimum?: number | null;
  daily_max_available?: number | null;
  minimum_origin?: "l" | "h_fallback" | "unknown" | null;
  minimum_evidence?: EvidenceReference | null;
  highest_minimum_evidence?: EvidenceReference | null;
  availability_evidence?: EvidenceReference | null;
}

export interface CatalogItem {
  product?: "forever";
  entity_kind?: "item";
  item_id: number;
  name: string;
  language?: string | null;
  quality?: string | null;
  category?: string | null;
  subclass?: string | null;
  build?: string | null;
  compatibility?: "provider_product_only";
  icon_ref?: string | null;
  icon_permission?: "unverified" | "authorized";
  provider: "ahledger" | "foreverdb";
  source_url: string;
  attribution_url: string;
  fetched_at: number;
  expires_at: number;
}

export interface CatalogPage {
  contract?: "5d2-v1";
  items: Array<CatalogItem>;
}

export interface Consumable {
  item_key: string;
  name: string;
  per_raid: number;
  recipe_id?: string | null;
}

export interface ConsumableCost {
  item_key: string;
  name: string;
  quantity: number;
  buy_copper: string | null;
  craft_copper: string | null;
  chosen: string;
}

export interface CoverageSummary {
  selected_position_count: number;
  observed_market_bucket_count: number;
  price_observation_count: number;
  availability_observation_count: number;
  missing_price_position_count: number;
  missing_availability_position_count: number;
  index_span_position_count: number;
  unobserved_market_position_count: number;
  price_ratio: MetricValue;
  availability_ratio: MetricValue;
}

export interface DepthQuote {
  snapshot: SnapshotView;
  item_key: string;
  requested_quantity: number;
  purchased_quantity: number;
  total_available: number;
  cost_copper: string | null;
  average_unit_copper: string | null;
  marginal_unit_copper: string | null;
  levels: Array<PriceLevel>;
  warnings: Array<string>;
}

export interface Evidence {
  id: string;
  item_key: string;
  price_copper: string;
  quantity: number;
  observed_at: string;
  reference: string;
  source: string;
}

export interface EvidenceFact {
  item_key: string;
  external_item_id: string;
  key_kind: "item" | "gear_level" | "gear_suffix" | "pet";
  scan_day: number | null;
  native_l: string | null;
  native_h: string | null;
  native_a: number | null;
  native_m: string | null;
  minimum_copper: string | null;
  minimum_origin: "l" | "h_fallback" | null;
  native_fact_count: number;
}

export interface EvidenceFactsPage {
  contract?: "5c1-v2";
  dataset: "simulated" | "stress_test" | "launch";
  limit: number;
  offset: number;
  has_more: boolean;
  market_id: string;
  export_id: string;
  items: Array<EvidenceFact>;
}

export interface EvidenceItemsPage {
  contract?: "5c1-v2";
  dataset: "simulated" | "stress_test" | "launch";
  limit: number;
  offset: number;
  has_more: boolean;
  market_id: string;
  export_id: string;
  total_items: number;
  item_count: number;
  items: Array<EvidenceFact>;
}

export interface EvidenceMarket {
  id: string;
  dataset: "simulated" | "stress_test" | "launch";
  economy: string;
  region: string;
  native_label: string;
  ruleset: "PvE" | "PvP" | "HC" | "RP";
  auction_house_scope: "shared" | "faction";
  faction: string | null;
}

export interface EvidenceMarketsPage {
  contract?: "5c1-v2";
  dataset: "simulated" | "stress_test" | "launch";
  limit: number;
  offset: number;
  has_more: boolean;
  items: Array<EvidenceMarket>;
}

export interface EvidenceReason {
  code: "insufficient_observations" | "insufficient_history" | "insufficient_price_coverage" | "insufficient_index_coverage" | "latest_price_missing_or_stale" | "native_l_required" | "known_temporal_basis_required" | "zero_reference" | "zero_baseline" | "unavailable_trend";
  message: string;
}

export interface EvidenceReceipt {
  id: string;
  acquired_at: string;
  received_at: string;
  status: "completed" | "duplicate";
  source_sha256: string;
  input_format: "lua_tables" | "cbor_definite" | "mixed";
  codec_producer: "unverified" | "C_EncodingUtil" | "LibCBOR";
  capture_build_known: boolean;
}

export interface EvidenceReceiptsPage {
  contract?: "5c1-v2";
  dataset: "simulated" | "stress_test" | "launch";
  limit: number;
  offset: number;
  has_more: boolean;
  market_id: string;
  export_id: string;
  items: Array<EvidenceReceipt>;
}

export interface EvidenceReference {
  table: "partial_observations" | "partial_export_facts";
  row_id: number;
  first_import_id?: number | null;
  last_import_id?: number | null;
  native_field?: "l" | "h" | "a" | null;
  original_item_key?: string | null;
  original_day_key?: string | null;
}

export interface EvidenceState {
  id: string;
  state_hash: string;
  native_label: string;
  item_count: number;
  native_fact_count: number;
  receipt_count: number;
  first_acquired_at: string | null;
  last_acquired_at: string | null;
}

export interface EvidenceStatesPage {
  contract?: "5c1-v2";
  dataset: "simulated" | "stress_test" | "launch";
  limit: number;
  offset: number;
  has_more: boolean;
  market_id: string;
  items: Array<EvidenceState>;
}

export interface ExitComparison {
  exit: string;
  net_receipts_copper: string | null;
  economic_profit_copper: string | null;
  margin_vs_materials_sale_copper: string | null;
  reason: string;
}

export interface FarmDefinition {
  id: string;
  name: string;
  min_level: number;
  character_class: string | null;
  spec: string | null;
  min_mount: number;
  difficulty: string;
  expected_loot: string;
  patch_status: string;
  minutes: number;
}

export interface FarmSession {
  id: string;
  expected_revision: number;
  farm_id: string;
  route_name: string;
  patch: string;
  ended_at: string;
  minutes: number;
  immediate_copper: string;
  vendor_copper: string;
  expenses_copper: string;
  loot?: Array<Material>;
  notes: string;
}

export interface HistoricalDeviationSignal {
  signal_type?: "historical_price_deviation";
  direction: "below_reference" | "above_reference" | "no_significant_deviation" | "insufficient_evidence";
  observed_price_copper: MetricValue;
  reference_price_copper: MetricValue;
  reference_method?: "median_excluding_latest";
  signed_deviation_copper: MetricValue;
  absolute_deviation_copper: MetricValue;
  deviation_pct: MetricValue;
  evidence: SignalEvidence;
  explanation: string;
}

export interface HistoricalTrendSignal {
  signal_type?: "historical_price_trend";
  direction: "ascending" | "descending" | "no_significant_trend" | "insufficient_evidence";
  first_price_copper: MetricValue;
  last_price_copper: MetricValue;
  slope_copper_per_scan_index: MetricValue;
  price_change_copper: MetricValue;
  price_change_pct: MetricValue;
  evidence: SignalEvidence;
  explanation: string;
}

export interface HybridSourceStatus {
  periodic_enabled: boolean;
  refresh_seconds: number;
  official_retention_days: number;
  last_attempt: string | null;
  last_success: string | null;
  updater_status: string;
  persisted_native_launch_states: number;
  reviewed_binding_count: number;
  notes: Array<string>;
}

export interface InventoryItem {
  item_key: string;
  quantity: number;
}

export interface ManualObservation {
  id: string;
  expected_revision: number;
  item_key: string;
  name: string;
  unit_price_copper: string;
  quantity: number;
  kind?: "listing" | "own_sale" | "vendor";
  observed_at: string;
  reference: string;
  own_observation: true;
}

export interface MarketMetrics {
  minimum_copper: MetricValue;
  mean_daily_minimum_copper: MetricValue;
  median_daily_minimum_copper: MetricValue;
  first_minimum_copper: MetricValue;
  last_minimum_copper: MetricValue;
  price_change_copper: MetricValue;
  price_change_pct: MetricValue;
  minimum_stddev_copper: MetricValue;
  minimum_cv_pct: MetricValue;
  trend_copper_per_scan_index: MetricValue;
  first_max_available: MetricValue;
  last_max_available: MetricValue;
  availability_change_units: MetricValue;
  availability_change_pct: MetricValue;
}

export interface MarketMetricsResponse {
  analysis_version?: "3a-v1";
  decimal_precision?: 40;
  context: SeriesContext;
  window: ResolvedWindow;
  points: Array<BucketPoint>;
  metrics: MarketMetrics;
  coverage: CoverageSummary;
  quality: QualitySummary;
  provenance: ProvenanceSummary;
}

export interface MarketSelectionEvidence {
  selected_at: string;
  basis: "explicit_user_in_game_comparison";
  confidence: "high_operational";
  compared_materials: number;
  maximum_difference_bps: number;
  statement: string;
  limitations: Array<string>;
}

export interface MarketSignalsResponse {
  analysis_version?: "3b1-v1";
  metrics_analysis_version?: "3a-v1";
  decimal_precision?: 40;
  parameters: SignalParameters;
  context: SeriesContext;
  window: ResolvedWindow;
  points: Array<BucketPoint>;
  coverage: CoverageSummary;
  quality: QualitySummary;
  provenance: ProvenanceSummary;
  warnings: Array<QualityWarning>;
  price_deviation: HistoricalDeviationSignal;
  historical_trend: HistoricalTrendSignal;
}

export interface Material {
  item_key: string;
  quantity: number;
}

export interface MetricValue {
  value: string | null;
  unit: string;
  status: "ok" | "no_data" | "insufficient_data" | "undefined";
  reason?: string | null;
  observation_count: number;
  first_day?: number | null;
  last_day?: number | null;
}

export interface PriceLevel {
  unit_numerator: string;
  unit_denominator: number;
  quantity: number;
  auction_id: string | null;
  divisible: boolean;
}

export interface Profession {
  name: string;
  level?: number | null;
}

export interface ProfileView {
  revision: number;
  updated_at: string | null;
  profile: AdvisorProfile;
}

export interface ProvenanceSummary {
  selected_daily_row_count: number;
  excluded_undated_count: number;
  undated_count_scope?: "selected_item_context_all_indices";
  referenced_import_ids: Array<number>;
  export_state_hash?: string | null;
  first_received_at?: string | null;
}

export interface PurchaseLine {
  item_key: string;
  needed_quantity: number;
  purchase_quantity: number;
  inventory_quantity: number;
  cost_copper: string;
  average_unit_copper: string;
  maximum_unit_copper: string;
  auction_ids: Array<string>;
  price_levels: Array<string>;
}

export interface QualitySummary {
  warnings: Array<QualityWarning>;
  minimum_l_count: number;
  minimum_h_fallback_count: number;
  minimum_unknown_origin_count: number;
  availability_field_presence: "present" | "absent" | "unknown";
  sample_warning_threshold?: 7;
}

export interface QualityWarning {
  code: string;
  message: string;
}

export interface Recommendation {
  id: string;
  module: "crafting" | "flipping" | "farming" | "consumables" | "selling";
  title: string;
  action: string;
  confidence: "low" | "medium";
  risk: string;
  capital_copper: string;
  net_copper: string;
  roi_bps: string | null;
  calculation: Array<string>;
  evidence: Array<Evidence>;
  session_ids?: Array<string>;
  conditional?: boolean;
}

export interface RefreshMarket {
  expected_revision: number;
}

export interface ReservePlan {
  request_id: string;
  expected_revision: number;
  snapshot_id: string;
  action_ids: Array<string>;
}

export interface ResolvedWindow {
  spec: WindowSpec;
  anchor_day: number | null;
  market_first_day: number | null;
  market_last_day: number | null;
  start_day: number | null;
  end_day: number | null;
  positions: Array<number>;
  requested_position_count: number;
  calendar_start?: string | null;
  calendar_end_exclusive?: string | null;
}

export interface SaveProfile {
  expected_revision: number;
  profile: AdvisorProfile;
}

export interface SelectMarket {
  request_id: string;
  expected_revision: number;
  house_id?: 113;
  compared_materials?: number;
  maximum_difference_bps?: number;
  statement: string;
}

export interface SeriesContext {
  market_id: number;
  item_key: string;
  source_id: string;
  source_type: "auctionator" | "simulated";
  temporal_basis: string;
  series_mode: "accumulated" | "export";
  export_id?: number | null;
  market_key: string;
  ruleset: "PvE" | "PvP" | "HC" | "RP";
  region: string;
  dataset: "real" | "simulated";
  external_item_id: string;
  key_kind: "item" | "gear_level" | "gear_suffix" | "pet";
  source_version?: "340";
  database_version?: 8;
  value_semantics: "accumulated_extreme" | "export_projection";
}

export interface SeriesDescriptor {
  context: SeriesContext;
  item_first_day: number | null;
  item_last_day: number | null;
  market_first_day: number | null;
  market_last_day: number | null;
  excluded_undated_count: number;
  availability_field_presence: "present" | "absent" | "unknown";
  first_received_at?: string | null;
}

export interface SeriesDiscoveryResponse {
  series: Array<SeriesDescriptor>;
  limit: number;
  offset: number;
  has_more: boolean;
  ordering?: "mode_source_basis_export_id; not observation chronology";
}

export interface SessionView {
  id: string;
  farm_id: string;
  route_name: string;
  patch: string;
  ended_at: string;
  minutes: number;
  immediate_copper: string;
  vendor_copper: string;
  expenses_copper: string;
  loot: Array<Material>;
  notes: string;
  character_context: string;
}

export interface SettleOperation {
  expected_status: "reserved" | "executed";
  status: "executed" | "settled" | "cancelled";
  actual_cost_copper?: string | null;
  actual_gross_copper?: string | null;
  actual_fees_copper?: string | null;
  actual_inventory_basis_copper?: string | null;
  notes?: string;
  actual_outcomes?: Array<Material>;
}

export interface SignalEvidence {
  status: "sufficient" | "insufficient";
  reasons: Array<EvidenceReason>;
  usable_observation_count: number;
  historical_observation_count: number;
  requested_price_ratio: MetricValue;
  index_span_price_ratio: MetricValue;
  latest_price_lag?: number | null;
  minimum_l_count: number;
  minimum_h_fallback_count: number;
  minimum_unknown_origin_count: number;
}

export interface SignalParameters {
  min_history_observations?: number;
  min_trend_observations?: number;
  min_price_coverage?: string;
  min_index_coverage?: string;
  deviation_threshold_pct?: string;
  trend_threshold_pct?: string;
  min_trend_slope_copper_per_scan_index?: string;
  max_latest_price_lag?: number;
  require_native_l?: boolean;
  require_known_temporal_basis?: boolean;
}

export interface SnapshotView {
  id: string;
  market_key: string;
  listing_as_of: string;
  commodity_as_of: string;
  received_at: string;
  namespace: string;
  house_id: number;
  content_hash: string;
  item_count: number;
  listing_count: number;
  stale?: boolean;
  primary_source?: "blizzard_forever" | "auctionator_verified";
  depth_available?: boolean;
}

export interface SourceComparison {
  item_key: string;
  preferred_source: string | null;
  blizzard_price_copper: string | null;
  auctionator_price_copper: string | null;
  effective_at: string | null;
  difference_bps: string | null;
  reasons: Array<string>;
  references: Array<string>;
  observations?: Array<SourceDatum>;
}

export interface SourceDatum {
  source: string;
  price_copper: string;
  effective_at: string | null;
  received_at: string;
  age_seconds: number | null;
  eligible: boolean;
  contains_depth: boolean;
  reference: string;
}

export interface TradingAction {
  id: string;
  strategy: "craft" | "shuffle" | "green_disenchant" | "service" | "statistical_flip";
  exit_method: string;
  recipe_id: string | null;
  title: string;
  output_item: string;
  output_quantity: number;
  capital_copper: string;
  economic_cost_copper: string;
  estimated_net_copper: string;
  roi_bps: string | null;
  maximum_input_cost_copper: string;
  purchases: Array<PurchaseLine>;
  inventory_used: Array<Material>;
  market_used: Array<Material>;
  exits: Array<ExitComparison>;
  liquidity: string;
  historical_sale_units: number;
  executable: boolean;
  warnings: Array<string>;
  calculation: Array<string>;
  snapshot_id: string;
  valuation_sources?: Array<string>;
}

export interface TradingOperation {
  id: string;
  request_id: string;
  market_key: string;
  profile_revision: number;
  created_at: string;
  updated_at: string;
  status: "reserved" | "executed" | "settled" | "cancelled";
  action: TradingAction;
  actual_cost_copper?: string | null;
  actual_gross_copper?: string | null;
  actual_fees_copper?: string | null;
  actual_inventory_basis_copper?: string | null;
  realized_profit_copper?: string | null;
  estimate_error_copper?: string | null;
  notes?: string;
  actual_outcomes?: Array<Material>;
}

export interface TradingOperations {
  operations: Array<TradingOperation>;
}

export interface TradingPlan {
  engine_version?: "gold-advisor-depth-v2";
  generated_at: string;
  profile_revision: number;
  snapshot: SnapshotView | null;
  budget_copper: string;
  committed_copper: string;
  selected_capital_copper: string;
  unallocated_copper: string;
  estimated_net_copper: string;
  selected: Array<TradingAction>;
  ranking: Array<TradingAction>;
  warnings: Array<string>;
  abstentions: Array<string>;
  optimization: string;
  source_comparisons?: Array<SourceComparison>;
  source_notes?: Array<string>;
}

export interface TradingPolicy {
  minimum_profit_copper?: string;
  minimum_roi_bps?: number;
  exit_discount_bps?: number;
  max_batches_per_recipe?: number;
  max_plan_actions?: number;
  priority?: "net_profit" | "roi" | "capital";
  disenchant_context?: string;
  forever_build?: string;
}

export interface WindowSpec {
  window_type: "observed_buckets" | "index_range" | "calendar_days";
  size?: number | null;
  start_day?: number | null;
  end_day?: number | null;
  days?: 7 | 14 | 30 | null;
}
