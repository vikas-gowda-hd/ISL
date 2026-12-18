import { useCallback, useEffect, useRef, useState } from 'react';
import type { TelemetryPacket } from '../lib/types';

export interface StationCoords {
  name: string;
  lat: number;
  lon: number;
  alt_m: number;
}

export function useIssLive(station: StationCoords, initialSpeed = 1) {
  const [packet, setPacket] = useState<TelemetryPacket | null>(null);
  const [connected, setConnected] = useState(false);
  const [latencyMs, setLatencyMs] = useState<number | null>(null);
  const [speed, setSpeedState] = useState(initialSpeed);
  const [paused, setPausedState] = useState(false);
  const [timeShifted, setTimeShifted] = useState(false);
  const wsRef = useRef<WebSocket | null>(null);
  const reconnectRef = useRef<number | null>(null);
  const stationRef = useRef(station);
  const lastSendRef = useRef<number>(0);

  stationRef.current = station;

  const sendControl = useCallback((cmd: Record<string, unknown>) => {
    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) {
      lastSendRef.current = performance.now();
      ws.send(JSON.stringify(cmd));
    }
  }, []);

  useEffect(() => {
    let cancelled = false;

    const connect = () => {
      if (cancelled) return;
      const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      const st = stationRef.current;
      const url = `${proto}//${window.location.host}/ws/iss-live?lat=${st.lat}&lon=${st.lon}&alt_m=${st.alt_m}&speed=${initialSpeed}`;
      const ws = new WebSocket(url);
      wsRef.current = ws;

      ws.onopen = () => {
        if (!cancelled) {
          setConnected(true);
          lastSendRef.current = performance.now();
        }
      };

      ws.onmessage = (ev) => {
        if (cancelled) return;
        try {
          const data = JSON.parse(ev.data) as TelemetryPacket & { warning?: string; error?: string };
          if (data.error || data.warning || typeof data.lat !== 'number') return;
          if (lastSendRef.current > 0) {
            const dt = performance.now() - lastSendRef.current;
            if (dt < 5000) setLatencyMs(Math.round(dt));
            lastSendRef.current = 0;
          }
          setPacket(data);
        } catch {
          // ignore malformed tick
        }
      };

      ws.onclose = () => {
        if (!cancelled) {
          setConnected(false);
          reconnectRef.current = window.setTimeout(connect, 2000);
        }
      };

      ws.onerror = () => {
        ws.close();
      };
    };

    connect();

    return () => {
      cancelled = true;
      if (reconnectRef.current !== null) window.clearTimeout(reconnectRef.current);
      if (wsRef.current) wsRef.current.close();
    };
  }, [initialSpeed]);

  useEffect(() => {
    sendControl({ lat: station.lat, lon: station.lon, alt_m: station.alt_m });
  }, [station.lat, station.lon, station.alt_m, sendControl]);

  const setSpeed = useCallback(
    (nextSpeed: number) => {
      setSpeedState(nextSpeed);
      sendControl({ speed: nextSpeed });
    },
    [sendControl],
  );

  const togglePaused = useCallback(() => {
    setPausedState((prev) => {
      const next = !prev;
      sendControl({ paused: next });
      return next;
    });
  }, [sendControl]);

  const resetToLive = useCallback(() => {
    setSpeedState(1);
    setPausedState(false);
    setTimeShifted(false);
    sendControl({ speed: 1, paused: false, at_utc: new Date().toISOString() });
  }, [sendControl]);

  const flyToUtc = useCallback(
    (atUtcIso: string, nextSpeed = 10) => {
      setSpeedState(nextSpeed);
      setPausedState(false);
      setTimeShifted(true);
      sendControl({ at_utc: atUtcIso, speed: nextSpeed, paused: false });
    },
    [sendControl],
  );

  const refreshTle = useCallback(() => {
    sendControl({ refresh: true });
  }, [sendControl]);

  return {
    packet,
    connected,
    latencyMs,
    speed,
    paused,
    timeShifted,
    setSpeed,
    togglePaused,
    resetToLive,
    flyToUtc,
    refreshTle,
    sendControl,
  };
}
