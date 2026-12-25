import type { AttackArc } from "@/types/threat";

export type ThreatLevel = "LOW" | "ELEVATED" | "HIGH" | "CRITICAL";

export const MAX_ARCS = 200;

export interface ThreatClassification {
  level: ThreatLevel;
  label: string;
  color: string;
  tailwindText: string;
  tailwindBg: string;
  tailwindBorder: string;
  minConfidence: number;
  maxConfidence: number;
  arcThickness: number;
  ringMaxRadius: number;
}

export const THREAT_LEVELS: ThreatClassification[] = [
  {
    level: "CRITICAL",
    label: "CRITICAL",
    color: "#ef4444", // red-500
    tailwindText: "text-red-500",
    tailwindBg: "bg-red-500/10",
    tailwindBorder: "border-red-500/30",
    minConfidence: 85,
    maxConfidence: 100,
    arcThickness: 1.4,
    ringMaxRadius: 4,
  },
  {
    level: "HIGH",
    label: "HIGH",
    color: "#f97316", // orange-500
    tailwindText: "text-orange-500",
    tailwindBg: "bg-orange-500/10",
    tailwindBorder: "border-orange-500/30",
    minConfidence: 70,
    maxConfidence: 84,
    arcThickness: 1.0,
    ringMaxRadius: 3,
  },
  {
    level: "ELEVATED",
    label: "ELEVATED",
    color: "#facc15", // yellow-400
    tailwindText: "text-yellow-400",
    tailwindBg: "bg-yellow-400/10",
    tailwindBorder: "border-yellow-400/30",
    minConfidence: 45,
    maxConfidence: 69,
    arcThickness: 0.7,
    ringMaxRadius: 3,
  },
  {
    level: "LOW",
    label: "LOW",
    color: "#06b6d4", // cyan-500
    tailwindText: "text-cyan-400",
    tailwindBg: "bg-cyan-400/10",
    tailwindBorder: "border-cyan-400/30",
    minConfidence: 0,
    maxConfidence: 44,
    arcThickness: 0.4,
    ringMaxRadius: 3,
  },
];

export function getThreatLevel(confidence: number): ThreatClassification {
  return (
    THREAT_LEVELS.find((t) => confidence >= t.minConfidence) ||
    THREAT_LEVELS[THREAT_LEVELS.length - 1]
  );
}

/**
 * Cloudflare Radar values are % share of total attacks (typically 1-10%), so
 * raw values would all land in the LOW band. Scale radar arcs relative to the
 * strongest corridor in the current snapshot to get a meaningful color spread.
 * AbuseIPDB arcs keep their real abuse confidence score (0-100).
 */
export function getArcSeverity(arc: AttackArc, arcs: AttackArc[]): ThreatClassification {
  if (arc.source !== "cloudflare_radar") {
    return getThreatLevel(arc.confidence);
  }
  const maxShare = Math.max(
    1,
    ...arcs
      .filter((a) => a.source === "cloudflare_radar")
      .map((a) => a.confidence),
  );
  const relativeScore = Math.round((arc.confidence / maxShare) * 100);
  return getThreatLevel(relativeScore);
}

/** three-globe only parses alpha from rgba(...), not 8-digit #RRGGBBAA. */
export function rgba(hex: string, alpha: number): string {
  const h = hex.replace("#", "");
  const r = parseInt(h.slice(0, 2), 16);
  const g = parseInt(h.slice(2, 4), 16);
  const b = parseInt(h.slice(4, 6), 16);
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}
