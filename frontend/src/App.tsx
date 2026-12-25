import { Header } from "@/components/Header";
import { GlobeView } from "@/components/GlobeView";
import { AttackOverview } from "@/components/AttackOverview";
import { TrendChart } from "@/components/TrendChart";
import { AttackFeed } from "@/components/AttackFeed";
import { ThreatList } from "@/components/ThreatList";
import { IpClassifier } from "@/components/IpClassifier";
import { useWebSocket } from "@/hooks/useWebSocket";
import { useThreatSelection } from "@/hooks/useThreatSelection";
import type { AttackArc } from "@/types/threat";
import { useCallback } from "react";

export default function App() {
  const { arcs, stats, status, mode, radar } = useWebSocket();

  const {
    selectedIndex,
    selectedAttack,
    selectById,
    selectNext,
    selectPrev,
  } = useThreatSelection(arcs);

  const handleThreatListSelect = useCallback(
    (arc: AttackArc) => selectById(arc.id),
    [selectById],
  );

  return (
    <div className="flex h-screen flex-col overflow-hidden bg-[#020617] text-slate-200 selection:bg-cyan-500/30">
      <Header stats={stats} connectionStatus={status} mode={mode} radar={radar} />

      <main className="flex flex-1 overflow-hidden p-4 gap-4">
        {/* Left pane: Globe (Hero) */}
        <section className="flex-1 rounded-xl relative">
          <GlobeView
            arcs={arcs}
            selectedAttack={selectedAttack}
            selectedIndex={selectedIndex}
            onSelectPrev={selectPrev}
            onSelectNext={selectNext}
            mode={mode}
            radar={radar}
          />
        </section>

        {/* Middle pane: Threat List */}
        <aside className="w-[280px] flex flex-col overflow-hidden shrink-0">
          <ThreatList
            arcs={arcs}
            selectedAttack={selectedAttack}
            onSelect={handleThreatListSelect}
          />
        </aside>

        {/* Right pane: Sidebar */}
        <aside className="w-[380px] flex flex-col gap-4 overflow-hidden shrink-0">
          <div className="bg-slate-950 rounded-xl border border-slate-800 shadow-xl shrink-0">
            <AttackOverview stats={stats} />
            <IpClassifier
              key={selectedAttack?.id ?? "none"}
              selectedIp={selectedAttack?.ip ?? ""}
              selectedIsRadar={selectedAttack?.source === "cloudflare_radar"}
            />
          </div>

          <div className="bg-slate-950 rounded-xl border border-slate-800 shadow-xl h-[35%] shrink-0">
            <TrendChart />
          </div>

          <div className="bg-slate-950 rounded-xl border border-slate-800 shadow-xl flex-1 overflow-hidden">
            <AttackFeed arcs={arcs} />
          </div>
        </aside>
      </main>
    </div>
  );
}
