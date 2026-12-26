import { useState, useEffect, useRef } from "react";
import type {
  AttackArc,
  AttackStats,
  ConnectionStatus,
  DataMode,
  RadarMeta,
  WsMessage,
} from "@/types/threat";
import { API_BASE } from "@/services/api";
import { MAX_ARCS } from "@/utils/threat";

function defaultWsUrl(): string {
  if (import.meta.env.VITE_WS_URL) return import.meta.env.VITE_WS_URL;
  if (API_BASE) {
    const url = new URL(API_BASE);
    url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
    url.pathname = "/ws";
    url.search = "";
    url.hash = "";
    return url.toString();
  }
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${proto}//${window.location.host}/ws`;
}

const WS_URL = defaultWsUrl();
const PING_INTERVAL_MS = 25000;
const PRUNE_INTERVAL_MS = 30000;
const INITIAL_RECONNECT_DELAY_MS = 1000;
const MAX_RECONNECT_DELAY_MS = 30000;

function upsertArc(prev: AttackArc[], arc: AttackArc): AttackArc[] {
  const rest = prev.filter((a) => a.id !== arc.id);
  return [arc, ...rest].slice(0, MAX_ARCS);
}

export function useWebSocket() {
  const [arcs, setArcs] = useState<AttackArc[]>([]);
  const [stats, setStats] = useState<AttackStats | null>(null);
  const [status, setStatus] = useState<ConnectionStatus>("connecting");
  const [mode, setMode] = useState<DataMode>("live");
  const [radar, setRadar] = useState<RadarMeta | null>(null);

  const reconnectDelayRef = useRef(INITIAL_RECONNECT_DELAY_MS);

  useEffect(() => {
    let ws: WebSocket | null = null;
    let reconnectTimeout: number | null = null;
    let pingInterval: number | null = null;
    let pruneInterval: number | null = null;
    let isMounted = true;

    const cleanup = () => {
      if (pingInterval !== null) {
        clearInterval(pingInterval);
        pingInterval = null;
      }
      if (reconnectTimeout !== null) {
        clearTimeout(reconnectTimeout);
        reconnectTimeout = null;
      }
      if (ws) {
        ws.close();
        ws = null;
      }
    };

    const connect = () => {
      if (!isMounted) return;

      cleanup();
      setStatus("connecting");
      ws = new WebSocket(WS_URL);

      ws.onopen = () => {
        if (!isMounted) return;
        setStatus("connected");
        reconnectDelayRef.current = INITIAL_RECONNECT_DELAY_MS;

        pingInterval = window.setInterval(() => {
          if (ws?.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify({ type: "ping" }));
          }
        }, PING_INTERVAL_MS);
      };

      ws.onmessage = (event) => {
        if (!isMounted) return;
        try {
          const msg = JSON.parse(event.data) as WsMessage;
          switch (msg.type) {
            case "init":
              setArcs(msg.data.arcs);
              setStats(msg.data.stats);
              setMode(msg.data.mode ?? "live");
              setRadar(msg.data.radar ?? null);
              break;
            case "new_arc":
            case "arc_update":
              setArcs((prev) => upsertArc(prev, msg.data));
              break;
            case "arc_expire": {
              const ids = new Set(msg.data.ids);
              setArcs((prev) => prev.filter((a) => !ids.has(a.id)));
              break;
            }
            case "stats_refresh":
              setStats(msg.data);
              break;
            case "pong":
              break;
          }
        } catch (err) {
          console.error("Failed to parse WS message", err);
        }
      };

      ws.onclose = () => {
        if (!isMounted) return;
        setStatus("disconnected");
        cleanup();
        reconnectTimeout = window.setTimeout(() => {
          reconnectDelayRef.current = Math.min(
            reconnectDelayRef.current * 2,
            MAX_RECONNECT_DELAY_MS,
          );
          connect();
        }, reconnectDelayRef.current);
      };

      ws.onerror = (error) => {
        console.error("WebSocket error", error);
      };
    };

    pruneInterval = window.setInterval(() => {
      const now = Date.now();
      setArcs((prev) =>
        prev.filter((a) => !a.expires_at || new Date(a.expires_at).getTime() > now),
      );
    }, PRUNE_INTERVAL_MS);

    connect();

    return () => {
      isMounted = false;
      if (pruneInterval !== null) clearInterval(pruneInterval);
      cleanup();
    };
  }, []);

  return { arcs, stats, status, mode, radar };
}
