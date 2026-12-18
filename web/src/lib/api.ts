import type {
  AltitudeStudyResponse,
  BenchmarkResponse,
  DynamicsResponse,
  HealthResponse,
  ObservationResponse,
  PassesResponse,
  ReplayRunResponse,
  ReplayUpdatesResponse,
  ReviewsResponse,
  SpaceEnvironmentResponse,
  StationsResponse,
  StressResponse,
  TelemetryPacket,
  TleExplorerResponse,
  TrackResponse,
  TwoCameraResponse,
} from './types';

async function getJson<T>(url: string, signal?: AbortSignal): Promise<T> {
  const res = await fetch(url, { signal });
  if (!res.ok) {
    const detail = await res.text().catch(() => '');
    throw new Error(`${res.status} ${res.statusText}${detail ? `: ${detail}` : ''}`);
  }
  return res.json() as Promise<T>;
}

async function postJson<T>(url: string, body: unknown, signal?: AbortSignal): Promise<T> {
  const res = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal,
  });
  if (!res.ok) {
    const detail = await res.text().catch(() => '');
    throw new Error(`${res.status} ${res.statusText}${detail ? `: ${detail}` : ''}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => getJson<HealthResponse>('/api/health'),
  stations: () => getJson<StationsResponse>('/api/stations'),

  snapshot: (params: { lat: number; lon: number; alt_m: number; at_utc?: string; refresh?: boolean }) => {
    const q = new URLSearchParams({
      lat: String(params.lat),
      lon: String(params.lon),
      alt_m: String(params.alt_m),
      refresh: String(Boolean(params.refresh)),
    });
    if (params.at_utc) q.set('at_utc', params.at_utc);
    return getJson<TelemetryPacket>(`/api/ephemeris/snapshot?${q}`);
  },

  track: (params: { minutes?: number; step_s?: number; at_utc?: string; refresh?: boolean } = {}) => {
    const q = new URLSearchParams({
      minutes: String(params.minutes ?? 95),
      step_s: String(params.step_s ?? 30),
      refresh: String(Boolean(params.refresh)),
    });
    if (params.at_utc) q.set('at_utc', params.at_utc);
    return getJson<TrackResponse>(`/api/ephemeris/track?${q}`);
  },

  passes: (params: { lat: number; lon: number; alt_m: number; hours?: number; min_elev_deg?: number; include_profiles?: boolean }) => {
    const q = new URLSearchParams({
      lat: String(params.lat),
      lon: String(params.lon),
      alt_m: String(params.alt_m),
      hours: String(params.hours ?? 48),
      min_elev_deg: String(params.min_elev_deg ?? 10),
      include_profiles: String(Boolean(params.include_profiles)),
    });
    return getJson<PassesResponse>(`/api/ephemeris/passes?${q}`);
  },

  replayUpdates: (archive: 'assembly' | 'modern') =>
    getJson<ReplayUpdatesResponse>(`/api/replay/updates?archive=${archive}`),

  replayRun: (body: {
    archive: 'assembly' | 'modern';
    update_idx?: number;
    epoch_iso?: string;
    lat: number;
    lon: number;
    alt_m: number;
    min_elev_deg: number;
    slot_seconds: number;
    min_step_s: number;
    pass_idx?: number;
  }) => postJson<ReplayRunResponse>('/api/replay/run', body),

  replayExportUrl: (params: {
    archive: 'assembly' | 'modern';
    update_idx: number;
    lat: number;
    lon: number;
    alt_m: number;
    min_elev_deg: number;
    slot_seconds: number;
    pass_idx: number;
  }) => {
    const q = new URLSearchParams({
      archive: params.archive,
      update_idx: String(params.update_idx),
      lat: String(params.lat),
      lon: String(params.lon),
      alt_m: String(params.alt_m),
      min_elev_deg: String(params.min_elev_deg),
      slot_seconds: String(params.slot_seconds),
      pass_idx: String(params.pass_idx),
    });
    return `/api/replay/export.csv?${q}`;
  },

  timingReliability: (mode: 'operational' | 'retrospective') =>
    getJson<import('./types').TimingReliabilityResponse>(`/api/replay/timing-reliability?mode=${mode}`),

  reviews: (params: {
    archive: 'assembly' | 'modern';
    min_step_s: number;
    cutoff: number;
    split?: string;
    category?: string;
    explain_idx?: number;
    limit?: number;
    offset?: number;
  }) => {
    const q = new URLSearchParams({
      archive: params.archive,
      min_step_s: String(params.min_step_s),
      cutoff: String(params.cutoff),
      split: params.split ?? 'All',
      category: params.category ?? 'All',
      limit: String(params.limit ?? 500),
      offset: String(params.offset ?? 0),
    });
    if (params.explain_idx !== undefined) q.set('explain_idx', String(params.explain_idx));
    return getJson<ReviewsResponse>(`/api/reviews?${q}`);
  },

  dynamics: (params: { archive?: 'modern' | 'assembly'; start_date?: string; end_date?: string } = {}) => {
    const q = new URLSearchParams();
    if (params.archive) q.set('archive', params.archive);
    if (params.start_date) q.set('start_date', params.start_date);
    if (params.end_date) q.set('end_date', params.end_date);
    return getJson<DynamicsResponse>(`/api/analytics/dynamics${q.toString() ? `?${q}` : ''}`);
  },

  tles: (params: { archive: 'legacy' | 'modern'; sort?: 'desc' | 'asc'; search?: string; limit?: number; offset?: number }) => {
    const q = new URLSearchParams({
      archive: params.archive,
      sort: params.sort ?? 'desc',
      limit: String(params.limit ?? 100),
      offset: String(params.offset ?? 0),
    });
    if (params.search?.trim()) q.set('search', params.search.trim());
    return getJson<TleExplorerResponse>(`/api/analytics/tles?${q}`);
  },

  spaceEnvironment: (source: 'legacy' | 'modern' = 'legacy') =>
    getJson<SpaceEnvironmentResponse>(`/api/weather/space-environment?source=${source}`),

  altitudeStudy: (params: { lead?: number; boost_alt_km?: number; boost_dv_m_s?: number } = {}) => {
    const q = new URLSearchParams({
      boost_alt_km: String(params.boost_alt_km ?? 410),
      boost_dv_m_s: String(params.boost_dv_m_s ?? 1.0),
    });
    if (params.lead !== undefined) q.set('lead', String(params.lead));
    return getJson<AltitudeStudyResponse>(`/api/weather/altitude-study?${q}`);
  },

  observationLab: (body: {
    locations: Array<{ name: string; lat: number; lon: number; alt_m: number; horizon_mask_deg: number[]; cloud_pct: number | null }>;
    source: 'archive' | 'latest';
    pass_idx?: number;
    min_elev_deg?: number;
    optical?: boolean;
    cloud_limit_pct?: number;
  }) => postJson<ObservationResponse>('/api/labs/observation', body),

  twoCameraLab: (body: {
    mode: 'simulated' | 'measured';
    camera_a: { lat: number; lon: number; alt_m: number };
    camera_b: { lat: number; lon: number; alt_m: number };
    sigma_deg?: number;
    clock_skew_s?: number;
    n_trials?: number;
    pass_idx?: number;
    measured_a?: { timestamp_utc: string; azimuth_deg: number; elevation_deg: number };
    measured_b?: { timestamp_utc: string; azimuth_deg: number; elevation_deg: number };
  }) => postJson<TwoCameraResponse>('/api/labs/two-camera', body),

  stressLab: () => getJson<StressResponse>('/api/labs/stress'),
  benchmark: () => getJson<BenchmarkResponse>('/api/benchmark'),
};
