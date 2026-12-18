export type WorkspaceId =
  | 'live'
  | 'replay'
  | 'reviews'
  | 'weather'
  | 'labs'
  | 'benchmark';

export type ExperienceMode = 'explorer' | 'research';
export type TimeZoneMode = 'UTC' | 'IST';

export interface StationInfo {
  id: string;
  name: string;
  lat: number;
  lon: number;
  alt_m: number;
  datum: string;
  description: string;
  is_default: boolean;
}

export interface StationsResponse {
  run_id: string;
  datum: string;
  default: { name: string; lat: number; lon: number; alt_m: number };
  sites: Record<string, { lat: number; lon: number; alt_m: number }>;
  stations: StationInfo[];
}

export interface HealthResponse {
  status: string;
  run_id: string;
  code_sha256: Record<string, string>;
  tle_epoch_utc: string | null;
  tle_age_hours: number | null;
  tle_source: string;
  tle_source_kind: 'live' | 'cached_offline' | 'fallback_stale' | 'unavailable';
  server_time_utc: string;
  server_time_utc_display: string;
  server_time_ist: string;
  server_time_ist_display: string;
  modules: Record<string, { available: boolean; missing?: string[]; detail?: string }>;
}

export interface NextPassInfo {
  active_now: boolean;
  countdown_s: number;
  peak_elevation_deg: number;
  rise_utc: string;
  rise_ist: string;
  peak_utc: string;
  peak_ist: string;
  end_utc: string;
  end_ist: string;
  duration_s: number;
}

export interface OrbitalElements {
  mean_motion_rev_day: number;
  period_min: number;
  semi_major_axis_km: number;
  eccentricity: number;
  inclination_deg: number;
  raan_deg: number;
  argp_deg: number;
  bstar: number;
  perigee_alt_km: number;
  apogee_alt_km: number;
  mean_alt_km: number;
}

export interface TelemetryPacket {
  run_id?: string;
  mode?: string;
  computed_at_utc: string;
  timestamp_utc: string;
  timestamp_utc_display: string;
  timestamp_ist: string;
  timestamp_ist_display: string;
  lat: number;
  lon: number;
  alt_km: number;
  velocity_kms: number;
  velocity_kmh: number;
  ecef_km: [number, number, number];
  footprint_radius_km: number;
  sunlit: boolean | null;
  observer_sun_elevation_deg: number | null;
  station_look: {
    lat: number;
    lon: number;
    alt_m: number;
    elevation_deg: number;
    azimuth_deg: number;
    range_km: number;
    in_line_of_sight: boolean;
  };
  tle_epoch_utc: string;
  tle_age_hours: number;
  tle_source: string;
  tle_source_kind: string;
  stale_policy_exceeded: boolean;
  next_pass: NextPassInfo | null;
  status_sentence: string;
  speed?: number;
  paused?: boolean;
  elements?: OrbitalElements;
  line1?: string;
  line2?: string;
}

export interface TrackPoint {
  t_utc: string;
  t_ist: string;
  lat: number;
  lon: number;
  alt_km: number;
  velocity_kms: number;
  ecef_km: [number, number, number];
}

export interface TrackResponse {
  run_id: string;
  computed_at_utc: string;
  start_utc: string;
  end_utc: string;
  minutes: number;
  step_s: number;
  tle_epoch_utc: string;
  tle_age_hours: number;
  tle_source: string;
  point_count: number;
  segment_count: number;
  segments: TrackPoint[][];
}

export interface GroundPassItem {
  index: number;
  rise_utc: string;
  rise_utc_display: string;
  rise_ist: string;
  rise_ist_display: string;
  peak_utc: string;
  peak_utc_display: string;
  peak_ist: string;
  peak_ist_display: string;
  set_utc: string;
  set_utc_display: string;
  set_ist: string;
  set_ist_display: string;
  duration_min: number;
  max_elevation_deg: number;
  az_at_rise_deg: number;
  az_at_max_deg: number;
  az_at_set_deg: number;
  rise_clipped: boolean;
  set_clipped: boolean;
  window_clipped: boolean;
  profile?: Array<{ t_utc: string; elevation_deg: number; azimuth_deg: number; range_km: number }>;
}

export interface PassesResponse {
  run_id: string;
  computed_at_utc: string;
  window_start_utc: string;
  window_hours: number;
  min_elev_deg: number;
  count: number;
  clipped_count: number;
  passes: GroundPassItem[];
}

export interface ReplayUpdateItem {
  update_idx: number;
  epoch_utc: string;
  epoch_utc_display: string;
  epoch_ist_display: string;
  stamp: string;
  delta_s: number;
  gap_h: number;
  score: number;
  flag: boolean;
  review: string;
  split: string;
  reversed_arrival: boolean;
}

export interface ReplayUpdatesResponse {
  run_id: string;
  archive: 'assembly' | 'modern';
  mode: string;
  eligible_count: number;
  reversed_arrivals_eligible: number;
  featured: Array<{
    update_idx: number;
    epoch_utc: string;
    label: string;
    review: string;
    eligible: boolean;
    delta_s: number;
  }>;
  updates: ReplayUpdateItem[];
}

export interface BranchMeta {
  rise_utc: string;
  rise_utc_display: string;
  rise_ist: string;
  rise_ist_display: string;
  peak_utc: string;
  peak_utc_display: string;
  peak_ist: string;
  peak_ist_display: string;
  end_utc: string;
  end_utc_display: string;
  end_ist: string;
  end_ist_display: string;
  elevation_deg: number;
  slot_start_utc: string;
  slot_start_utc_display: string;
  slot_start_ist: string;
  slot_start_ist_display: string;
  slot_end_utc: string;
  slot_end_utc_display: string;
  slot_end_ist: string;
  slot_end_ist_display: string;
  overlap_s: number | null;
}

export interface ReplayRunResponse {
  run_id: string;
  archive: 'assembly' | 'modern';
  mode: string;
  computed_at_utc: string;
  update_idx: number;
  prior_idx: number;
  reference_idx: number | null;
  tle_epoch_utc: string;
  tle_age_hours: number | null;
  prior_epoch_utc: string;
  reference_epoch_utc: string | null;
  period_step_s: number;
  review_classification: {
    custom_min_step_s: number;
    custom_review: string;
    custom_limit_s: number;
    default_min_step_s: number;
    default_review: string;
  };
  slot_seconds: number;
  min_elev_deg: number;
  peak_shift_s: number | null;
  prior_overlap_s: number | null;
  updated_overlap_s: number | null;
  branches: {
    prior: BranchMeta | null;
    updated: BranchMeta | null;
    later: BranchMeta | null;
  };
  times_unix: number[];
  times_utc: string[];
  times_ist: string[];
  series: {
    prior?: { elevation_deg: number[]; azimuth_deg: number[]; range_km: number[] };
    updated?: { elevation_deg: number[]; azimuth_deg: number[]; range_km: number[] };
    later?: { elevation_deg: number[]; azimuth_deg: number[]; range_km: number[] };
  };
  angular_separation_deg: Array<number | null>;
  max_angular_separation: {
    deg: number;
    t_utc: string;
    t_utc_display: string;
    t_ist_display: string;
    prior_az_deg: number;
    prior_el_deg: number;
    updated_az_deg: number;
    updated_el_deg: number;
  } | null;
  slot_sensitivity: {
    prior_first_touch_s: number | null;
    update_first_touch_s: number | null;
    curve: Array<{ window_s: number; prior_overlap_s: number | null; update_overlap_s: number | null }>;
  } | null;
  available_passes: Array<{
    pass_idx: number;
    peak_utc: string;
    peak_utc_display: string;
    peak_ist_display: string;
    has_prior: boolean;
    has_updated: boolean;
    has_reference: boolean;
  }>;
  selected_pass_idx: number;
  benchmark_context: {
    run_id: string;
    pairs_2026: number;
    peak_tie_tolerance_s: number;
    new_closer: number;
    prior_closer: number;
    peak_ties: number;
    raw_new_closer: number;
    slot_overlap_30s: {
      window_s: number;
      n: number;
      equal: number;
      improved: number;
      worsened: number;
      zero_to_positive: number;
      both_zero: number;
    };
  };
}

export interface TimingReliabilityResponse {
  run_id: string;
  mode: 'operational' | 'retrospective';
  pass_test: Record<string, unknown>;
  timing_bands: Array<{
    age: string;
    measure: string;
    cal_n: number;
    test_n: number;
    band_s: number | null;
    coverage_pct: number | null;
    test_median_s: number | null;
    test_p95_s: number | null;
  }>;
  slot_overlaps: Array<{
    window_s: number;
    n: number;
    equal: number;
    improved: number;
    worsened: number;
    zero_to_positive: number;
    both_zero: number;
  }>;
  exclusions_by_year: Array<Record<string, string | number>>;
  position_disagreement_2026: Array<{
    horizon_h: number;
    n: number;
    median_km: number;
    p90_km: number;
    p99_km: number;
  }>;
  position_operational_summary: Record<string, Record<string, number>> | null;
}

export interface ReviewRow {
  update_idx: number;
  stamp: string;
  split: string;
  period_s: number;
  delta_s: number;
  gap_h: number;
  limit_s: number;
  score: number;
  flag_baseline: boolean;
  flag_at_cutoff: boolean;
  step: boolean;
  review: string;
  evidence: string;
  followup: string;
  imputed: number;
}

export interface ReviewsResponse {
  run_id: string;
  archive: 'assembly' | 'modern';
  mode: string;
  min_step_s: number;
  cutoff: number;
  summary: {
    reviewed: number;
    model_alerts_baseline: number;
    independent_steps: number;
    silent_changes: number;
    categories: Record<string, number>;
  };
  anomaly_screening: {
    cutoff: number;
    total_scored: number;
    filtered_flags: number;
    filtered_pct: number;
    filtered_by_split: Record<string, number>;
    total_by_split: Record<string, number>;
    baseline_cutoff: number;
    baseline_flags: number;
    baseline_reference_label: string;
    model_metadata: Record<string, unknown> | null;
  };
  events: Array<{
    day: string;
    event: string;
    updates: number;
    alerts: number;
    steps: number;
    silent: number;
    source: string;
  }>;
  explanation: Array<{
    feature: string;
    value: number;
    training_median: number;
    score_change: number;
  }> | null;
  total_matching_rows: number;
  rows: ReviewRow[];
}

export interface DynamicsResponse {
  run_id: string;
  empty: boolean;
  message?: string;
  total_epochs: number;
  raw_tle_count: number | null;
  date_bounds: { min: string; max: string };
  summary: {
    epochs: number;
    mean_altitude_km: number | null;
    min_altitude_km: number | null;
    max_altitude_km: number | null;
    mean_velocity_kmh: number | null;
    mean_inclination_deg: number | null;
    mean_eccentricity: number | null;
  };
  orbit_series: Array<{
    timestamp: string;
    altitude_km: number;
    velocity_kmh: number;
    inclination_deg: number;
    eccentricity: number;
    mean_motion_rev_day: number;
    bstar: number;
  }>;
  rate_series: Array<{
    timestamp: string;
    altitude_rate_km_day: number | null;
    speed_rate_kmh_day: number | null;
    inclination_rate_deg_day: number | null;
    time_gap_days: number | null;
  }>;
}

export interface TleExplorerResponse {
  run_id: string;
  archive: 'legacy' | 'modern';
  time_column: string;
  columns: string[];
  total: number;
  offset: number;
  limit: number;
  rows: Array<Record<string, unknown>>;
}

export interface SpaceEnvironmentResponse {
  run_id: string;
  source: 'legacy' | 'modern';
  mode: string;
  row_count: number;
  missing_columns: string[];
  summary: Record<
    string,
    { mean: number | null; min: number | null; max: number | null; valid_days: number; missing_days: number } | null
  >;
  rows: Array<Record<string, unknown>>;
}

export interface AltitudeStudyResponse {
  run_id: string;
  mode: string;
  weather_lag_buffer_days: number;
  height_metrics: Array<{
    days: number;
    n: number;
    coverage_pct: number;
    band_km: number;
    forecast_mae_km: number;
    trend_mae_km: number;
    persistence_mae_km: number;
  }>;
  height_backtest_comparison: {
    as_of: Array<Record<string, number>>;
    retrospective: Array<Record<string, number>>;
  } | null;
  weather_lags: Array<{
    variable: string;
    lag_days: number;
    n: number;
    spearman: number | null;
  }>;
  predictions_2026: Array<{
    origin: string;
    lead: number;
    reference_km: number;
    forecast_km: number;
    trend_km: number;
    persistence_km: number;
    halfwidth_km: number;
    inside: boolean;
  }>;
  boost_proxy: {
    starting_alt_km: number;
    prograde_dv_m_s: number;
    delta_sma_km: number;
    opposite_apsis_rise_km: number;
    note: string;
  };
}

export interface ObservationResponse {
  run_id: string;
  source_note: string;
  selected_pass_idx?: number;
  selected_pass: {
    rise_utc_display: string;
    peak_utc_display: string;
    peak_ist_display: string;
    end_utc_display: string;
    elevation_deg: number;
    observer_sun_deg?: number | null;
    iss_sunlit?: boolean | null;
    twilight_eligible?: boolean;
  };
  available_passes: Array<{
    pass_idx: number;
    rise_utc?: string;
    peak_utc: string;
    peak_utc_display?: string;
    peak_ist_display?: string;
    end_utc?: string;
    elevation_deg: number;
    observer_sun_deg?: number | null;
    iss_sunlit?: boolean | null;
    twilight_eligible?: boolean;
  }>;
  optical: boolean;
  cloud_limit_pct: number;
  ranking: Array<{
    site: string;
    total_s: number;
    longest_s: number;
    start_utc: string;
    cloud_pct: number | null;
  }>;
  curves: Record<
    string,
    { times_utc: string[]; elevation_deg: number[]; obstruction_deg: number[]; clear: boolean[] }
  >;
}

export interface TwoCameraResponse {
  run_id: string;
  mode: 'simulated' | 'measured';
  peak_utc_display?: string;
  peak_ist_display?: string;
  unperturbed_central_height_km: number;
  height_label: string;
  ray_miss_distance_km: number;
  crossing_angle_deg: number;
  nearest_tle_separation_km?: number | null;
  camera_a_ray?: { azimuth_deg: number; elevation_deg: number };
  camera_b_ray?: { azimuth_deg: number; elevation_deg: number };
  monte_carlo?: {
    seed: number;
    requested_draws: number;
    retained_draws: number;
    median_height_km: number;
    p05_height_km: number;
    p95_height_km: number;
    heights_km: number[];
  };
}

export interface StressResponse {
  run_id: string;
  row_count: number;
  summary: Array<{
    scenario: string;
    fraction: number;
    seeds: number;
    mean_flips: number;
    mean_dropped: number;
    mean_flip_pct: number;
    max_flip_pct: number;
  }>;
}

export interface BenchmarkResponse {
  run_id: string;
  results: {
    run_id?: string;
    started_utc?: string;
    system?: string;
    platform?: string;
    python?: string;
    cores_visible?: number;
    inputs?: Record<string, string>;
    code_sha256?: Record<string, string>;
    csv_sha256?: Record<string, string>;
    timing?: Record<string, Record<string, number>>;
    pass_test?: {
      pairs: number;
      both_branches: number;
      new_median_abs_s: number;
      old_median_abs_s: number;
      new_max_abs_s: number;
      peak_tie_tolerance_s: number;
      new_closer: number;
      prior_closer: number;
      peak_ties: number;
      raw_new_closer: number;
      calibration_n: number;
      calibration_band_s: number;
      inside: number;
      coverage_pct: number;
      slot_overlap_30s?: Record<string, number>;
    };
  };
  model_behaviour_by_year: Array<{
    split: string;
    rows: number;
    change_model_flags: number;
    level_model_flags: number;
    imputed_rows: number;
  }>;
  slot_overlaps: Array<{
    window_s: number;
    n: number;
    equal: number;
    improved: number;
    worsened: number;
    zero_to_positive: number;
    both_zero: number;
  }>;
  provenance: Record<string, unknown> | null;
  architecture: {
    track_a_legacy: Record<string, unknown>;
    track_b_modern: Record<string, unknown>;
  };
}
