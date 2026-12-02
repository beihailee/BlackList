export type Chain = "ethereum" | "tron"
export type EventType = "freezing" | "unfreezing" | "destruction"

export type HistoryRow = {
  chain: Chain
  token: "USDT" | "USDC"
  logs: number
  freezing: number
  unfreezing: number
  destruction: number | null
}
type Match = {
  chain: Chain
  token: string
  event_type: EventType
  transaction_hash: string
  address: string
  event_time_utc: string
  label_date: string
  label_source: string
  status: string
}
type WalletCoverage = {
  wallets: number
  logs_scanned: number
  matched_logs: number
  matched_wallets: number
}
type Summary = {
  last_error?: string | null
  last_successful_poll_at?: string | null
  verified_through_block?: number | null
  verified_through_timestamp?: number | null
  covered_end_exclusive_ms?: number
  start_ms?: number
  median_incremental_confirmation_latency_seconds?: number | null
  incremental_confirmation_count?: number
  event_counts?: Record<string, number>
}
export type Worker = { worker_active: boolean; summary: Summary | null }
export type ArchiveMetric = { label: string; value: string; status: string; scope: string }
export type ArchiveTiming = { value: string; numerator: string; denominator: string }
export type ArchiveBaseline = {
  window_start_block: number
  window_cutoff_block: number
  manifest_data_files_present: number
  manifest_data_files_total: number
  signoff_total: number
  signoff_matched: number
  audit: { total: number; passed: number } | null
  metrics: Record<string, Record<string, ArchiveMetric>>
  timing: Record<string, Record<string, ArchiveTiming>>
}
export type LambdaSummary = {
  aligned_events: number
  aligned_cutoff_rows: number
  historical_events: number
  rolling_total_events: number
  archive_files_present: number
  archive_files_total: number
  live_delta_events: number
  live_balances_captured: number
  watchlist_alert_count: number
}
export type RollingArchive = {
  generated_at_utc: string
  total_events: number
  live_events_merged: number
  live_balances_captured: number
  ethereum_frontier_block: number
  tron_next_start_utc: string
  watchlist_catalog_size: number
  live_watchlist_alerts: { chain: Chain; token: string; event_type: string; address: string; watchlist_label: string; block_time_utc: string }[]
  historical_exchange_hits: number
}
export type OutflowWindowStat = {
  events_with_outflow: number
  outflow_event_share: number
  gross_outflow_total_token: string
  gross_outflow_median_active_token: number
}
export type OfacOutflowsSummary = {
  total_events: number
  by_token: Record<"USDT" | "USDC", {
    ofac_episode_starts: number
    balance_at_freeze_total_token: string
    aggregate_7d_drain_share: number
    drained_to_zero_in_7d_count: number
    windows: Record<"1d" | "7d" | "30d", OutflowWindowStat>
  }>
}
export type ContractTargetsSummary = {
  cutoff_block: number
  unique_addresses_scanned: number
  unique_smart_contracts: number
  unique_eoa: number
  unique_smart_contract_share: number
  by_token: Record<"USDT" | "USDC", {
    total_addresses: number
    eoa_count: number
    smart_contract_count: number
    smart_contract_share: number
    contract_ofac_count: number
    contract_d1_total_token: string
    contract_d1_share: number
    contract_d2_total_token: string
    contract_d2_share: number
  }>
}
export type FeaturedAddress = { label: string; chain: Chain; address: string }

export type ExpansionChainKey = "base" | "arbitrum"

export type ExpansionMonthlyPoint = {
  month: string
  freezing: number
  unfreezing: number
  addresses: number
}

export type ExpansionCutoff = {
  cutoff: string
  cutoff_block: number | null
  cutoff_block_time_utc: string
  addresses: number
  complete: number
  zero_balance: number
  nonzero: number
  unavailable: number
  total_token: string
  total_matches_rows?: boolean
  top_addresses: { address: string; balance_token: string }[]
}

export type ExpansionChain = {
  chain: ExpansionChainKey
  chain_id: number | null
  token: string
  decimals: number
  contract: string
  events: number
  freezing: number
  unfreezing: number
  unique_addresses: number | null
  first_block: number | null
  last_block: number | null
  first_time_utc: string | null
  last_time_utc: string | null
  monthly: ExpansionMonthlyPoint[]
  cutoff: ExpansionCutoff | null
  integrity: {
    events_sha256_declared: string | null
    events_sha256_actual: string | null
    events_sha256_match: boolean | null
    balances_sha256_declared: string | null
    balances_sha256_actual: string | null
    balances_sha256_match: boolean | null
  }
  source: { execution_id: string | null; query_url: string | null }
}

export type ExpansionLabelOverlap = {
  status: "computed" | "events_unavailable"
  checked_events: number
  freezing_events: number | null
  addresses: number | null
}

export type ExpansionLabels = {
  labels: number
  dated_labels: number
  undated_labels: number
  unique_addresses: number
  unique_chain_addresses: number
  by_chain: Record<string, number>
  entities: { entity: string; labels: number; by_chain: Record<string, number> }[]
  overlap: Record<string, ExpansionLabelOverlap>
  date_rule: string
  source: {
    path: string
    sha256: string
    declared_sha256?: string | null
    sha256_matches?: boolean | null
    generated_at_utc?: string | null
  }
}

export type ExpansionWindow = {
  events: number
  events_with_outflow: number
  events_with_labeled_outflow: number
  gross_raw: string
  gross_token: string
  labeled_raw: string
  labeled_token: string
  labeled_share: string | null
}

export type ExpansionOutflowCohort = {
  label: string
  events: number
  addresses: number
  tokens: Record<string, number>
  windows: Record<"1d" | "7d", ExpansionWindow>
  by_token?: Record<string, { events: number; windows: Record<"1d" | "7d", ExpansionWindow> }>
  excluding_hot_wallet?: {
    address: string
    entity: string
    reason: string
    events: number
    addresses: number
    windows: Record<"1d" | "7d", ExpansionWindow>
  }
}

export type ExpansionOutflowEvent = {
  address: string
  token: string
  freeze_time_utc: string
  gross_1d_token: string
  gross_7d_token: string
  labeled_1d_token: string
  labeled_7d_token: string
  transfer_count: number
}

export type ExpansionOutflows = {
  schema_version: string
  generated_at_utc: string | null
  decimals: number
  cohorts: Partial<Record<"ofac_matched_starts" | "oct29_2026_cluster", ExpansionOutflowCohort>>
  hot_wallet: { address: string; entity: string; note: string } | null
  method: Record<string, string | string[] | number[]>
  executions: { ofac?: string; cluster?: string; ofac_sql_sha256?: string }
  top_events: Partial<Record<"ofac_matched_starts" | "oct29_2026_cluster", ExpansionOutflowEvent[]>>
  source: {
    path: string
    sha256: string
    csv_sha256?: string | null
    declared_csv_sha256?: string | null
    csv_sha256_matches?: boolean | null
  }
}

export type TronCrosscheckField = { expected: number; actual: number; delta: number; match: boolean }

export type TronCrosscheck = {
  source: { host: string; path: string; sha256: string | null; note: string }
  window: { start_utc: string | null; end_exclusive_utc: string | null }
  events: number
  freezing: number
  unfreezing: number
  monthly: { month: string; freezing: number; unfreezing: number; addresses: number }[]
  coverage: {
    complete_requested_window: boolean | null
    covered_end_exclusive_utc: string | null
    first_block: number | null
    last_block: number | null
    error: string | null
  }
  receipt_checks: Record<string, number>
  receipt_sample_rows: number
  comparison: {
    status: "computed" | "reference_unavailable"
    reference?: string
    fields?: Partial<Record<"freezing" | "unfreezing", TronCrosscheckField>>
    match?: boolean
  }
}

export type SecondSourceChain = {
  mode: "full" | "stratified_sample" | null
  provider: string | null
  primary_events: number | null
  second_events: number | null
  sampled: number | null
  matched: number | null
  missing_in_second: number | null
  field_mismatch_keys: number | null
  identical: boolean | null
  limitations: string | null
  primary_sha256: string | null
  second_sha256: string | null
}

export type CoreRelabeledTypeRow = {
  type: string
  rows?: number
  addresses: number
  amount_token: string
  share: number | null
  tokens?: Record<string, number>
  still_frozen_rows?: number
}

export type CoreRelabeled = {
  schema_version: string
  generated_at_utc: string
  addresses: number
  d1: { total_token: string; by_type: CoreRelabeledTypeRow[] }
  d2: { total_token: string; by_type: CoreRelabeledTypeRow[] }
  persistence: {
    by_type: {
      type: string
      addresses: number
      still_frozen: number
      still_frozen_share: number
      with_unfreeze: number
      median_days_to_unfreeze: number | null
    }[]
  }
  batches: {
    same_second: { multi_address_events: number; multi_address_event_share: number | null; multi_address_value_share: number | null }
    same_utc_day: { multi_address_events: number; multi_address_event_share: number | null; multi_address_value_share: number | null }
    freeze_events: number
  }
  ofac: {
    matched_events: number
    matched_value_token: string
    matched_value_share: number | null
    median_gap_days: number | null
    gap_buckets: Record<string, number>
    freeze_events: number
  }
  labeled_details: {
    scam_or_hack_count: number
    scam_or_hack_labeled: { address: string; name: string; category: string; freezes: number; first_freeze: string | null }[]
    contract_projects: { project: string; addresses: number }[]
  }
  file: { path: string; sha256: string | null }
}

export type DuneDeepDive = {
  schema_version: string
  generated_at_utc: string
  counterparty_attribution: {
    cohorts: Record<string, {
      counterparties: number
      total_token: string
      labeled_token: string
      labeled_share: number | null
      by_category: { category: string; amount_token: string; counterparties: number; share: number }[]
      top_destinations: { name: string; amount_token: string; counterparties: number; share: number }[]
    }>
    label_sources: Record<string, number>
  }
  tornado_usage: {
    matched_addresses: number
    matched_eoa: number
    matched_routers: number
    summary: {
      seeds: number
      frozen_addresses: number
      eoa_deposits: number
      eoa_withdrawals: number
      with_activity_after_2022_sanction: number
      with_activity_after_2025_delisting: number
      last_activity_within_90d_before_freeze: number
      with_freeze_proxy: number
      eoa_events_by_year: Record<string, number>
    }
    sanction_date: string
    delisting_date: string
  }
  contract_and_scam_profile: {
    contract_addresses: number
    contract_projects: { project: string; addresses: number }[]
    labeled_frozen_addresses: number
    label_categories: { category: string; count: number }[]
    scam_count: number
  }
  bridge_exposure: { bridge_labels: number; cohorts: Record<string, { amount_token: string; counterparties: number; share_of_cohort_outflow: number | null }>; top_bridges: unknown[] }
  file: { path: string; sha256: string | null }
}

export type ExchangeDailyPoint = {
  day: number
  gross_token: string
  labeled_token: string
  share: number | null
  gross_token_excluding_hot_wallet: string
  labeled_token_excluding_hot_wallet: string
  share_excluding_hot_wallet: number | null
}

export type ExchangeDailyCohort = {
  series: ExchangeDailyPoint[]
  checkpoints: Record<string, ExchangeDailyPoint | null>
  top_entities: {
    entity: string
    label_type: string
    total_token: string
    days: { day: number; amount_token: string }[]
  }[]
}

export type ExchangeDaily = {
  schema_version: string
  generated_at_utc: string | null
  window: string
  cohorts: Record<string, ExchangeDailyCohort>
  source: { csv: string; sha256: string; query: string; sql_sha256: string | null; execution_id: string | null }
}

export type DepositLabels = {
  schema_version: string
  generated_at_utc: string | null
  frozen_addresses: {
    total: number
    by_chain: Record<string, number>
    by_entity: { entity: string; count: number }[]
    sample: { chain: string; address: string; entity: string; label_time: string }[]
  }
  seed_counterparties: { total: number; unique_addresses: number }
  source: { csv: string; sha256: string; query: string; sql_sha256: string | null; execution_id: string | null }
}

export type PostUnfreezeCohort = {
  events_with_activity: number
  with_outflow_after: number
  gross_after_token: string
  gross_before_token: string
  labeled_after_token: string
  labeled_before_token: string
  labeled_share_after: number | null
  labeled_share_before: number | null
  deposit_share_of_labeled: number | null
  hot_share_of_labeled: number | null
  tx_after: number
  median_first_outflow_hours: number | null
}

export type PostUnfreeze = {
  schema_version: string
  generated_at_utc: string | null
  window: string
  cohorts: Record<string, PostUnfreezeCohort>
  source: { csv: string; sha256: string; query: string; sql_sha256: string | null; execution_id: string | null }
}

export type L2PreFreezeChain = {
  freezing_events: number
  addresses_with_outflow_30d: number
  gross_30d_token: string
  labeled_30d_token: string
  labeled_share_30d: number | null
  entities: { entity: string; label_type: string; amount_token: string; tx: number }[]
}

export type L2PreFreeze = {
  schema_version: string
  generated_at_utc: string | null
  window: string
  chains: Record<string, L2PreFreezeChain>
  source: { csv: string; sha256: string; query: string; sql_sha256: string | null; execution_id: string | null }
}

export type ExchangeEntityRow = {
  entity: string
  label_type: string
  labeled_30d_token: string
  labeled_prior30d_token: string
  share_30d: number | null
  share_prior30d: number | null
  tx: number
  subjects: number
  only_hot_wallet_subject: boolean
}

export type ExchangeEntityCohort = {
  gross_30d_token: string
  gross_prior30d_token: string
  labeled_30d_token: string
  labeled_prior30d_token: string
  labeled_share_30d: number | null
  labeled_share_prior30d: number | null
  excluding_hot_wallet: {
    gross_30d_token: string
    gross_prior30d_token: string
    labeled_30d_token: string
    labeled_prior30d_token: string
    labeled_share_30d: number | null
    labeled_share_prior30d: number | null
  }
  by_label_type: Record<string, string>
  entities: ExchangeEntityRow[]
  top_entities: ExchangeEntityRow[]
  reconcile: {
    computed_labeled_share_30d: number | null
    published_labeled_share_30d: number | null
    match: boolean | null
  }
}

export type ExchangeEntities = {
  schema_version: string
  generated_at_utc: string | null
  window: string
  hot_wallet_excluded_from_control: string
  cohorts: Record<string, ExchangeEntityCohort>
  reconcile: { mismatched: string[]; checked: number }
  source: { csv: string; sha256: string; query: string; sql_sha256: string | null; execution_id: string | null }
}

export type WalletGraphCluster = {
  members: number
  cohorts: Record<string, number>
  shared_counterparties: number
  labelled_shared_counterparties: number
  top_counterparties: { address: string; seeds: number; label: string; amount_token: string }[]
  dominant_entity: string
  entity_purity: number | null
  captioned_members: number
  entities: Record<string, number>
  member_addresses: string[]
}

export type AnalysisProvenance = {
  data_as_of_utc?: string | null
  data_as_of_by_chain?: Record<string, string> | null
  refreshed_at_utc?: string | null
}

export type WalletGraph = AnalysisProvenance & {
  schema_version: string
  generated_at_utc: string
  decimals: number
  window: string
  excluded_seeds: string[]
  seeds: { total: number; ofac_matched_starts: number; oct29_2026_cluster: number }
  shared_counterparties: number
  totals: {
    clusters: number
    clustered_seeds: number
    unclustered_seeds: number
    clusters_with_entity: number
    captioned_seeds: number
    mean_entity_purity: number | null
  }
  clusters: WalletGraphCluster[]
  source: { edges_csv: string; sha256: string; query: string; execution_id: string; labels: string; entities: string }
  file: { path: string; sha256: string | null }
}

export type OutflowSensitivityWindow = {
  events: number
  events_with_outflow: number
  gross_raw: string
  gross_token: string
  labeled_raw: string
  labeled_token: string
  labeled_share: string | null
}

export type OutflowSensitivityCohort = {
  events: number
  tokens: string[]
  by_window: Record<string, OutflowSensitivityWindow>
  excluding_hot_wallet?: {
    address: string
    events: number
    by_window: Record<string, OutflowSensitivityWindow>
  }
}

export type OutflowSensitivity = AnalysisProvenance & {
  schema_version: string
  generated_at_utc: string
  decimals: number
  windows: string[]
  cohorts: Record<string, OutflowSensitivityCohort>
  source: { path: string; sha256: string; query: string; sql_sha256: string | null; execution_id: string }
  file: { path: string; sha256: string | null }
}

export type CourtDocket = {
  docket_id: number
  case_name: string
  docket_number: string
  court: string
  date_filed: string | null
  query: string
  documents_total: number
  documents_available: number
  addresses_found: number
  matched_addresses: number
  documents: {
    id: number | null
    description: string
    filepath_local: string | null
    is_available: boolean
    page_count: number | null
    document_number: number | null
    sha256?: string
    bytes?: number
    addresses?: string[]
    error?: string
  }[]
}

export type CourtDockets = {
  schema_version: string
  generated_at_utc: string
  source: {
    api: string
    storage: string
    queries: Record<string, string>
    query_counts: Record<string, number>
    rate_limit: string
  }
  dockets: CourtDocket[]
  totals: {
    dockets: number
    documents_total: number
    documents_available: number
    documents_scanned: number
    unique_addresses: number
    addresses_in_our_tables: number
    match_rows: number
    cases_with_matches: number
  }
  addresses: { address: string; chain_hint: string; documents: string[] }[]
  file: { path: string; sha256: string | null }
}

export type SanctionsChain = {
  addresses: number
  matched_any: number
  matched_ofac: number
  matched_only_other_lists: number
  matched_share_pct: number | null
  by_list: Record<string, number>
}

export type SanctionsMultiList = AnalysisProvenance & {
  schema_version: string
  generated_at_utc: string
  source: {
    url: string | null
    retrieved_at_utc: string | null
    raw_sha256: string | null
    csv: string
    csv_sha256: string
    wallets: number
    evm_wallets: number | null
    tron_wallets: number | null
    by_dataset: Record<string, number>
  }
  chains: Record<string, SanctionsChain>
  matches: number
  evidence: { csv: string }
  file: { path: string; sha256: string | null }
}

export type TrackerCoverage = AnalysisProvenance & {
  schema_version: string
  generated_at_utc: string
  window: { start_utc: string; end_exclusive_utc: string }
  tracker: {
    source: string
    path: string
    sha256: string
    rows: number
    total_reported: number | null
    page_size: number | null
    retrieved_at_utc: string | null
    by_token: Record<string, number>
  }
  ours: { path: string; sha256: string; freezing: number; unfreezing: number }
  coverage: {
    ours_freezing: number
    ours_unfreezing: number
    freezing_matched_in_tracker: number
    freezing_missing_in_tracker: number
    freezing_coverage_pct: number | null
    unfreezing_matched_in_tracker: number
    tracker_rows_in_window: number
    tracker_rows_in_window_matched_ours: number
    tracker_rows_in_window_unmatched: number
    tracker_unmatched_share_pct: number | null
    duplicate_transaction_hashes: number
    duplicate_extra_rows: number
    by_year: Record<string, { ours: number; matched: number; coverage_pct: number | null }>
  }
  evidence: { rows: number; csv: string }
  file: { path: string; sha256: string | null }
}

export type SecondSource = {
  schema_version: string
  generated_at_utc: string
  chains: Record<string, SecondSourceChain>
  all_identical: boolean
  source: { path: string; sha256: string | null }
}

export type ExpansionTrackerSnapshot = {
  source: string
  source_name: string
  retrieved_at_utc: string
  url: string
  rows: number | null
  by_chain_id: Record<string, number>
  by_event_type: Record<string, number>
  raw_sha256: string
}

export type Expansion = {
  schema_version: string
  generated_at_utc: string
  chains: Record<ExpansionChainKey, ExpansionChain | null>
  totals: {
    chains_present: string[]
    events: number
    freezing: number
    unfreezing: number
    cutoff_addresses: number
    cutoff_zero_balance: number
    cutoff_nonzero: number
    cutoff_total_token?: string
  }
  exchange_labels: ExpansionLabels | null
  outflows: ExpansionOutflows | null
  tracker_cross_check: ExpansionTrackerSnapshot[] | null
  tron_crosscheck: TronCrosscheck | null
  second_source: SecondSource | null
  tracker_coverage: TrackerCoverage | null
  sanctions_multi_list: SanctionsMultiList | null
  court_dockets: CourtDockets | null
  outflow_sensitivity: OutflowSensitivity | null
  wallet_graph: WalletGraph | null
  exchange_entities: ExchangeEntities | null
  post_unfreeze: PostUnfreeze | null
  l2_prefreeze: L2PreFreeze | null
  exchange_daily: ExchangeDaily | null
  core_relabeled: CoreRelabeled | null
  dune_deep_dive: DuneDeepDive | null
  deposit_labels: DepositLabels | null
  warnings: string[]
  sources: { path: string; present: boolean; sha256: string | null }[]
}
export type HighImpactCohort = {
  events: number
  balance_at_freeze_total_token: string
  events_with_1d_outflow: number
  outflow_1d_share: number
  outflow_1d_total_token: string
  events_with_7d_outflow: number
  outflow_7d_share: number
  outflow_7d_total_token: string
}
export type HighImpactOutflowsSummary = {
  cohorts: Record<"oct29_2026_cluster" | "top_non_ofac_high_value" | "combined_high_impact", HighImpactCohort>
}
export type BatchClusterBucket = {
  n_events: number
  unique_utc_days: number
  same_day: {
    singleton_count: number
    singleton_pct: number
    small_batch_2_9_count: number
    small_batch_2_9_pct: number
    large_batch_ge10_count: number
    large_batch_ge10_pct: number
    multi_addr_ge2_count: number
    multi_addr_ge2_pct: number
  }
  one_hour_burst: {
    n_bursts: number
    singleton_count: number
    small_batch_2_9_count: number
    large_batch_ge10_count: number
    multi_addr_ge2_count: number
    multi_addr_ge2_pct: number
  }
  same_block_multi_count: number
  same_block_multi_pct: number
  value_usd_millions?: {
    total: number
    same_day_multi_ge2: number
    same_day_multi_ge2_pct: number
    same_day_large_ge10: number
    same_day_large_ge10_pct: number
  }
  top_5_utc_days: { utc_date: string; count: number; d1_usd_millions?: number }[]
}
export type ClusterTrackerAudit = {
  schema_version: string
  batch_clustering: Record<
    | "eth_usdt_freeze_starts_6_4y"
    | "eth_usdc_freeze_starts_6_4y"
    | "eth_usdt_unfreezes_6_4y"
    | "eth_usdc_unfreezes_6_4y"
    | "tron_usdt_additions_33m_aligned",
    BatchClusterBucket
  >
  cross_issuer_dual_blacklist: {
    dual_address_count: number
    tether_first_count: number
    tether_first_pct: number
    circle_first_count: number
    circle_first_pct: number
    same_second_count: number
    within_24h_count: number
    within_24h_pct: number
    same_utc_day_count: number
    same_utc_day_pct: number
    within_7d_count: number
    within_7d_pct: number
    median_abs_lag_days: number
    dual_d1_usdt_millions: number
    dual_d1_usdc_millions: number
    dual_d1_usdt_share_pct: number
    dual_d1_usdc_share_pct: number
  }
  judicial_and_public_linkage: {
    registry_case_count: number
    match_tier_counts: Record<string, number>
    van_loon_tornado_cash_delisting: {
      usdc_unfrozen_2025_03_22: number
      usdt_unfrozen_2025_03_24: number
      exact_dual_issuer_overlap: number
      known_tornado_anchors_in_overlap: number
      known_tornado_anchors_total: number
      usdc_original_freeze_dates: Record<string, number>
      usdt_original_freeze_dates: Record<string, number>
    }
    may_2026_coordinated_unfreeze_wave: {
      usdc_unfrozen_2026_05_12: number
      usdt_unfrozen_2026_05_14: number
      exact_dual_issuer_overlap: number
    }
    doj_ddc_225m_civil_forfeiture: {
      freeze_date_utc: string
      frozen_address_count: number
      frozen_d1_usd_millions: number
      disposition_date_utc: string
      days_between_freeze_and_disposition: number
      burned_address_count: number
      unfrozen_address_count: number
      burned_exact_usd: string
      burned_usd_millions: number
    }
  }
  tracker_discrepancies: {
    audit_verified_baseline_eth_6_4y: {
      genuine_starts_total: number
      genuine_starts_usdt: number
      genuine_starts_usdc: number
      active_d2_usdt_count: number
      active_d2_usdc_count: number
      d1_combined_usd_millions: number
      d2_combined_usd_millions: number
    }
    naive_raw_log_tracker_errors: {
      r9_duplicate_non_transitions_total: number
      r9_usdt: number
      r9_usdc: number
      burned_still_frozen_usdt_omitted_count: number
      burned_still_frozen_usdt_omitted_d2_millions: number
      naive_d1_plus_d2_double_count_millions: number
      naive_d1_plus_d2_ratio_vs_d2: number
      static_post_delisting_sdn_missed_tornado_addresses: number
    }
    aligned_33m_external_trackers: {
      eth_primary_additions: number
      eth_usdt_lawyer_observations: number
      eth_usdt_lawyer_shortfall_pct: number
      eth_usdt_lawyer_balance_agree: number
      eth_usdt_lawyer_balance_differ: number
      eth_usdt_lawyer_balance_differ_pct: number
      tron_primary_additions: number
      tron_tronscan_observations: number
      tron_tronscan_shortfall_pct: number
      tron_usdt_lawyer_observations: number
      tron_usdt_lawyer_shortfall_pct: number
      tron_overlap_records: number
      tron_overlap_agree: number
      tron_overlap_differ: number
      tron_overlap_differ_pct: number
    }
  }
}
export type CourtFilingRow = {
  case_id: string
  case_title: string
  forum_or_source: string
  public_date_utc: string
  chain_scope: string
  disclosed_amount_usd: string
  disclosed_address_count: string
  match_tier: string
  matched_onchain_events: string
  onchain_verified_summary: string
  audit_caveat: string
  source_url: string
}
export type Overview = {
  served_at: string
  analysis: ReviewAnalysis | null
  aligned_study: AlignedStudy | null
  archive_baseline: ArchiveBaseline | null
  rolling_archive: RollingArchive | null
  ofac_outflows: OfacOutflowsSummary | null
  high_impact_outflows: HighImpactOutflowsSummary | null
  contract_targets: ContractTargetsSummary | null
  cluster_tracker_audit: ClusterTrackerAudit | null
  court_filings: CourtFilingRow[]
  featured_addresses: FeaturedAddress[]
  expansion: Expansion | null
  lambda_summary: LambdaSummary | null
  interval_seconds: number
  study: {
    window_start: string
    window_end_exclusive: string
    history: HistoryRow[]
    binance_coverage: Record<Chain, WalletCoverage>
    cases: Match[]
  }
  live: Record<Chain, Worker>
}

export const chains = ["ethereum", "tron"] as const
export const chainNames: Record<Chain, string> = { ethereum: "Ethereum", tron: "TRON" }
export const eventNames: Record<EventType, string> = { freezing: "加黑", unfreezing: "移除", destruction: "销毁" }
export const formatNumber = (value: number | null | undefined) =>
  value == null ? "—" : new Intl.NumberFormat("en-US").format(value)
export const utc = (value: string | number | null | undefined) =>
  value == null ? "—" : new Date(value).toISOString().slice(0, 19).replace("T", " ") + " UTC"

export type TrendPoint = {
  month: string
  eth_usdt_freezing: number
  eth_usdt_unfreezing: number
  eth_usdc_freezing: number
  eth_usdc_unfreezing: number
  tron_usdt_freezing: number
  tron_usdt_unfreezing: number
}
export type ReviewAnalysis = {
  trend: TrendPoint[]
  trend_start: string
  trend_end_exclusive: string
  trend_totals: Omit<TrendPoint, "month">
  history_counts: Record<string, number>
  supplied_logs: number
  cutoff_pin: number
  balance_groups: {
    token: string; wallets: number; balance_raw: string; decimals: number; top_10_share: number | null
  }[]
  reconstructed_rows: number
  cutoff_omissions_by_last_event: Record<string, number>
  consistency: Record<string, number>
  manual_sample: number
  manual_completed: number
  ofac_designations: number
  ofac_snapshot_days: string[]
  ofac_versions: string[]
  ofac_coverage: { chain: Chain; labeled_addresses: number; logs: number; matched_logs: number; matched_addresses: number }[]
  old_manifest_exact_matches: string[]
  old_manifest_file_count: number
}



export type AlignedStudy = {
  start_utc: string
  end_exclusive_utc: string
  decimals: number
  events: number
  cutoff_rows: number
  tron_burn_receipt_checks: number
  cutoff_blocks: Record<Chain, { number: number; hash: string; timestamp_ms: number }>
  trend: TrendPoint[]
  trend_totals: Omit<TrendPoint, "month">
  months: { month: string; ethereum_destroyed_raw: string; tron_destroyed_raw: string }[]
  chains: {
    chain: Chain
    freezing_logs: number
    unfreezing_logs: number
    destruction_logs: number
    destroyed_raw: string
    cutoff_active_from_events: number
    cutoff_balance_verified: number
    cutoff_verified_balance_raw: string | null
    blocks_with_known_add_balance: number
    tronscan_observations: number
    secondary_observations: number
    two_values_agree: number
    two_values_differ: number
  }[]
}
