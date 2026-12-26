import type {
  AttackArc,
  AttackStats,
  RefreshResult,
  TrendSummary,
  TrendPeriod,
  Layer3Summary,
  IpClassification,
} from "@/types/threat";
import { MAX_ARCS } from "@/utils/threat";

// Accepts a full origin (https://api.example.com) or a bare hostname
// (api.example.com, as provided by Render's RENDER_EXTERNAL_HOSTNAME).
export const API_BASE = (() => {
  const base = (import.meta.env.VITE_API_BASE_URL ?? "").trim().replace(/\/+$/, "");
  if (!base) return "";
  return /^https?:\/\//i.test(base) ? base : `https://${base}`;
})();

// ── Helpers ──────────────────────────────────────────────────

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, init);
  if (!res.ok) {
    throw new Error(`API ${res.status}: ${path}`);
  }
  return res.json() as Promise<T>;
}

// ── Attack endpoints ─────────────────────────────────────────

export function fetchArcs(limit = MAX_ARCS): Promise<AttackArc[]> {
  return request<AttackArc[]>(`/api/attacks/arcs?limit=${limit}`);
}

export function fetchStats(): Promise<AttackStats> {
  return request<AttackStats>("/api/attacks/stats");
}

export function refreshAttacks(): Promise<RefreshResult> {
  return request<RefreshResult>("/api/attacks/refresh", { method: "POST" });
}

// ── Trend endpoints ──────────────────────────────────────────

export function fetchHttpTrends(period: TrendPeriod): Promise<TrendSummary> {
  return request<TrendSummary>(`/api/trends/http?period=${period}`);
}

/**
 * Layer 3 protocol breakdown endpoint
 */
export function fetchLayer3(): Promise<Layer3Summary> {
  return request<Layer3Summary>("/api/trends/layer3");
}

// ── AI-assisted IP classification ───────────────────────────

export function classifyIp(ip: string): Promise<IpClassification> {
  return request<IpClassification>("/api/classify/ip", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ip }),
  });
}
