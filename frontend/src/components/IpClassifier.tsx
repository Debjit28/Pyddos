import { useState } from "react";
import { Sparkles, ShieldAlert, Loader2 } from "lucide-react";
import { classifyIp } from "@/services/api";
import type { IpClassification } from "@/types/threat";

interface Props {
  selectedIp: string;
  selectedIsRadar: boolean;
}

const VERDICT_STYLE: Record<
  IpClassification["verdict"],
  { text: string; bg: string; border: string }
> = {
  MALICIOUS: {
    text: "text-red-400",
    bg: "bg-red-500/10",
    border: "border-red-500/30",
  },
  SUSPICIOUS: {
    text: "text-orange-400",
    bg: "bg-orange-500/10",
    border: "border-orange-500/30",
  },
  UNKNOWN: {
    text: "text-slate-400",
    bg: "bg-slate-500/10",
    border: "border-slate-500/30",
  },
};

export function IpClassifier({ selectedIp, selectedIsRadar }: Props) {
  const [ip, setIp] = useState(selectedIp);
  const [result, setResult] = useState<IpClassification | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleClassify(e: React.FormEvent) {
    e.preventDefault();
    if (!ip.trim()) return;
    setLoading(true);
    setError(null);
    try {
      setResult(await classifyIp(ip.trim()));
    } catch (err) {
      setResult(null);
      setError(err instanceof Error ? err.message : "Classification failed");
    } finally {
      setLoading(false);
    }
  }

  const evidence = result?.evidence ?? {};
  const style = result ? VERDICT_STYLE[result.verdict] : null;

  return (
    <div className="flex flex-col gap-2 p-3 border-t border-slate-800">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-1.5 text-[10px] font-bold tracking-widest text-slate-400">
          <Sparkles className="w-3.5 h-3.5 text-cyan-400" />
          AI IP CLASSIFIER
        </div>
        <span className="rounded border border-cyan-500/30 bg-cyan-500/10 px-1.5 py-0.5 text-[9px] font-mono text-cyan-400">
          NVIDIA
        </span>
      </div>

      {selectedIsRadar && (
        <div className="text-[10px] text-slate-500 font-mono leading-tight">
          Radar corridors are country-level (no IP). Enter an IP or pick an
          AbuseIPDB threat.
        </div>
      )}

      <form onSubmit={handleClassify} className="flex gap-1.5">
        <input
          value={ip}
          onChange={(e) => setIp(e.target.value)}
          placeholder="Suspicious IP address"
          className="flex-1 min-w-0 rounded border border-slate-800 bg-slate-900 px-2 py-1 font-mono text-xs text-slate-200 placeholder:text-slate-600 focus:outline-none focus:border-cyan-500/50"
        />
        <button
          type="submit"
          disabled={loading || !ip.trim()}
          className="flex items-center gap-1 rounded border border-cyan-500/40 bg-cyan-500/10 px-2.5 py-1 text-[10px] font-bold tracking-wider text-cyan-400 hover:bg-cyan-500/20 disabled:opacity-40 transition-colors"
        >
          {loading ? (
            <Loader2 className="w-3 h-3 animate-spin" />
          ) : (
            <ShieldAlert className="w-3 h-3" />
          )}
          CHECK
        </button>
      </form>

      {error && (
        <div className="text-[10px] font-mono text-red-400">{error}</div>
      )}

      {result && style && (
        <div className="rounded border border-slate-800 bg-slate-900/60 p-2 flex flex-col gap-1.5">
          <div className="flex items-center justify-between">
            <span className="font-mono text-xs text-slate-200">{result.ip}</span>
            <span
              className={`text-[10px] font-bold tracking-wider px-1.5 py-0.5 rounded border ${style.text} ${style.bg} ${style.border}`}
            >
              {result.verdict} · {result.risk_score}
            </span>
          </div>
          <div className="h-1 w-full rounded-full bg-slate-800 overflow-hidden">
            <div
              className={`h-full rounded-full ${style.bg} ${style.text}`}
              style={{
                width: `${result.risk_score}%`,
                backgroundColor: "currentColor",
              }}
            />
          </div>
          <p className="text-[10px] text-slate-400 leading-snug">
            {result.reason}
          </p>
          <div className="flex flex-wrap gap-1.5 text-[9px] font-mono text-slate-500">
            {evidence.abuseConfidenceScore !== undefined && (
              <span>ABUSE {String(evidence.abuseConfidenceScore)}%</span>
            )}
            {evidence.totalReports !== undefined && (
              <span>REPORTS {String(evidence.totalReports)}</span>
            )}
            {Boolean(evidence.countryCode) && (
              <span>CC {String(evidence.countryCode)}</span>
            )}
            {Boolean(evidence.isTor) && <span>TOR</span>}
            <span className="text-cyan-500/70">
              {result.engine === "nvidia"
                ? "AI-ASSISTED"
                : "RULE FALLBACK"}
              {result.cached ? " · CACHED" : ""}
            </span>
          </div>
        </div>
      )}
    </div>
  );
}
