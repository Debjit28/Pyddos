import { useState, useMemo, useCallback } from "react";
import type { AttackArc } from "@/types/threat";

export interface ThreatSelection {
  selectedIndex: number | null;
  selectedAttack: AttackArc | null;
  selectByIndex: (index: number) => void;
  selectById: (id: string) => void;
  selectNext: () => void;
  selectPrev: () => void;
  clearSelection: () => void;
}

export function useThreatSelection(arcs: AttackArc[]): ThreatSelection {
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const selectedIndex = useMemo(() => {
    if (selectedId === null) return null;
    const idx = arcs.findIndex((a) => a.id === selectedId);
    return idx === -1 ? null : idx;
  }, [arcs, selectedId]);

  const selectedAttack = useMemo(() => {
    return selectedIndex === null ? null : arcs[selectedIndex];
  }, [arcs, selectedIndex]);

  const selectByIndex = useCallback(
    (index: number) => {
      if (arcs.length === 0) return;
      const clamped = Math.max(0, Math.min(index, arcs.length - 1));
      setSelectedId(arcs[clamped].id);
    },
    [arcs],
  );

  const selectById = useCallback((id: string) => setSelectedId(id), []);

  const selectNext = useCallback(() => {
    if (arcs.length === 0) return;
    setSelectedId((prev) => {
      if (prev === null) return arcs[0].id;
      const idx = arcs.findIndex((a) => a.id === prev);
      return arcs[(idx + 1) % arcs.length].id;
    });
  }, [arcs]);

  const selectPrev = useCallback(() => {
    if (arcs.length === 0) return;
    setSelectedId((prev) => {
      if (prev === null) return arcs[arcs.length - 1].id;
      const idx = arcs.findIndex((a) => a.id === prev);
      return arcs[(idx - 1 + arcs.length) % arcs.length].id;
    });
  }, [arcs]);

  const clearSelection = useCallback(() => setSelectedId(null), []);

  return {
    selectedIndex,
    selectedAttack,
    selectByIndex,
    selectById,
    selectNext,
    selectPrev,
    clearSelection,
  };
}
