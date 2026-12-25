/** Matches a single item from GET /api/attacks/arcs */
export interface AttackArc {
  id: string;
  src_lat: number;
  src_lon: number;
  src_city: string;
  src_country: string;
  dst_lat: number;
  dst_lon: number;
  dst_city: string;
  dst_country?: string;
  confidence: number;
  ip: string; // empty for Cloudflare Radar country-pair arcs
  timestamp: string; // ISO-8601
  source?: "cloudflare_radar" | "abuseipdb" | string;
  layer?: "L3" | "L7" | string | null;
  metric?: "confidence" | "share_percent" | string;
  expires_at?: string | null;
}

/** Matches a single entry in AttackStats.top_countries */
export interface TopCountry {
  country: string;
  count: number;
}

/** Matches GET /api/attacks/stats */
export interface AttackStats {
  total_ips: number;
  high_confidence: number;
  countries_affected: number;
  top_countries: TopCountry[];
  last_updated: string;
  mode?: "live" | "demo";
  source?: string;
  last_radar_update?: string | null;
}

/** Matches POST /api/attacks/refresh */
export interface RefreshResult {
  fetched: number;
  geolocated: number;
  new_arcs: number;
}

/** Matches a single trend data point */
export interface TrafficTrend {
  timestamp: string; // ISO-8601
  requests_total: number;
  threats_total: number;
  attack_activity: number;
  source?: string;
}

/** Matches GET /api/trends/http?period=<period> */
export interface TrendSummary {
  period: string;
  trends: TrafficTrend[];
  peak_attack_time: string | null;
  total_threats: number;
  avg_attack_activity: number;
  source?: string;
  stale?: boolean;
}

/** Valid trend periods */
export type TrendPeriod = "1h" | "24h" | "7d";

/** WebSocket connection states */
export type ConnectionStatus = "connecting" | "connected" | "disconnected";

/** Data mode indicator — driven by server init message */
export type DataMode = "live" | "demo";

/** Layer 3 protocol breakdown (normalized percentages) */
export interface Layer3Summary {
  UDP?: number | string;
  TCP?: number | string;
  ICMP?: number | string;
  GRE?: number | string;
}

export interface IpClassification {
  ip: string;
  verdict: "MALICIOUS" | "SUSPICIOUS" | "UNKNOWN";
  risk_score: number;
  reason: string;
  evidence: Record<string, unknown>;
  engine: "nvidia" | "rules" | "rules-fallback" | string;
  model: string;
  evidence_source: string;
  cached: boolean;
}

export interface RadarMeta {
  last_updated: string | null;
  window: string;
  source: string;
  poll_interval?: number;
}

// ── WebSocket message types ──────────────────────────────────

export interface WsInitMessage {
  type: "init";
  data: {
    arcs: AttackArc[];
    stats: AttackStats;
    mode?: DataMode;
    radar?: RadarMeta;
  };
}

export interface WsNewArcMessage {
  type: "new_arc";
  data: AttackArc;
}

export interface WsArcUpdateMessage {
  type: "arc_update";
  data: AttackArc;
}

export interface WsArcExpireMessage {
  type: "arc_expire";
  data: { ids: string[] };
}

export interface WsStatsRefreshMessage {
  type: "stats_refresh";
  data: AttackStats;
}

export interface WsPongMessage {
  type: "pong";
}

export type WsMessage =
  | WsInitMessage
  | WsNewArcMessage
  | WsArcUpdateMessage
  | WsArcExpireMessage
  | WsStatsRefreshMessage
  | WsPongMessage;
