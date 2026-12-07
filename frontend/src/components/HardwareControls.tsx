import { useEffect, useState } from 'react';
import {
  connectHardware,
  disconnectHardware,
  fetchHardwarePorts,
  fetchHardwareStatus,
  hardwareWebSocketUrl,
  sendHardwareCommand,
  type HardwareAck,
  type HardwareAction,
  type HardwarePort,
  type HardwareStatus,
} from '../api';

const actions: Array<{ action: HardwareAction; label: string }> = [
  { action: 'LED_ON', label: 'LED ON' },
  { action: 'LED_OFF', label: 'LED OFF' },
  { action: 'SYSTEM_STATUS', label: 'Get system status' },
  { action: 'START_MONITORING', label: 'Start monitoring' },
  { action: 'STOP_MONITORING', label: 'Stop monitoring' },
  { action: 'REQUEST_TELEMETRY', label: 'Request telemetry' },
];

interface HardwareControlsProps {
  onTelemetry?: () => void;
}

export default function HardwareControls({ onTelemetry }: HardwareControlsProps) {
  const [ports, setPorts] = useState<HardwarePort[]>([]);
  const [selectedPort, setSelectedPort] = useState('');
  const [status, setStatus] = useState<HardwareStatus | null>(null);
  const [acknowledgement, setAcknowledgement] = useState<HardwareAck | null>(null);
  const [latestTelemetry, setLatestTelemetry] = useState<Record<string, unknown> | null>(null);
  const [recentEvents, setRecentEvents] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const refreshPorts = async () => {
    try {
      setPorts(await fetchHardwarePorts());
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not list serial ports.');
    }
  };

  useEffect(() => {
    let active = true;
    const refreshStatus = () => fetchHardwareStatus()
      .then((value) => { if (active) setStatus(value); })
      .catch((reason: unknown) => {
        if (active) setError(reason instanceof Error ? reason.message : 'Could not read serial status.');
      });
    void refreshPorts();
    void refreshStatus();
    const interval = window.setInterval(refreshStatus, 2000);
    let socket: WebSocket | null = null;
    let reconnectTimer = 0;
    const openSocket = () => {
      if (!active) return;
      socket = new WebSocket(hardwareWebSocketUrl());
      socket.onmessage = (event) => {
        try {
          const message = JSON.parse(String(event.data)) as Record<string, unknown>;
          if (['ack', 'serial_error', 'telemetry_error', 'connection'].includes(String(message.type))) {
            const detail = typeof message.detail === 'string' ? ` · ${message.detail}` : '';
            const request = typeof message.request_id === 'string' ? ` · ${message.request_id}` : '';
            setRecentEvents((current) => [
              `${new Date().toLocaleTimeString()} · ${String(message.type)}${request}${detail}`,
              ...current,
            ].slice(0, 5));
          }
          if (message.type === 'telemetry') {
            setLatestTelemetry(message);
            onTelemetry?.();
          }
          if (message.type === 'connection') {
            setStatus({
              status: String(message.status) as HardwareStatus['status'],
              connected: Boolean(message.connected),
              port: typeof message.port === 'string' ? message.port : null,
              baud_rate: Number(message.baud_rate) || 115200,
              last_error: typeof message.last_error === 'string' ? message.last_error : null,
              last_message: null,
            });
          }
        } catch {
          setError('Received an invalid live hardware update.');
        }
      };
      socket.onclose = () => {
        if (active) reconnectTimer = window.setTimeout(openSocket, 2000);
      };
    };
    openSocket();
    return () => {
      active = false;
      window.clearInterval(interval);
      window.clearTimeout(reconnectTimer);
      socket?.close();
    };
  }, [onTelemetry]);

  const connect = async () => {
    setBusy(true);
    setError('');
    setAcknowledgement(null);
    try {
      setStatus(await connectHardware(selectedPort || null));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'ESP32 connection failed.');
      void fetchHardwareStatus().then(setStatus).catch(() => undefined);
    } finally {
      setBusy(false);
    }
  };

  const disconnect = async () => {
    setBusy(true);
    setError('');
    setAcknowledgement(null);
    try {
      setStatus(await disconnectHardware());
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'ESP32 disconnect failed.');
    } finally {
      setBusy(false);
    }
  };

  const command = async (action: HardwareAction) => {
    setBusy(true);
    setError('');
    setAcknowledgement(null);
    try {
      const actualAck = await sendHardwareCommand(action);
      setAcknowledgement(actualAck);
      if (action === 'REQUEST_TELEMETRY' || action === 'SYSTEM_STATUS') {
        void fetchHardwareStatus().then(setStatus).catch(() => undefined);
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : `${action} was not acknowledged.`);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section aria-label="ESP32 USB controls">
      <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 10, marginBottom: 16 }}>
        <strong>USB serial · 115200 baud</strong>
        <span className={`badge ${status?.connected ? 'badge-online' : status?.status === 'reconnecting' ? 'badge-warning' : 'badge-offline'}`}>
          <span className="badge-dot" />
          {status?.connected ? `Connected · ${status.port}` : status?.status ?? 'checking'}
        </span>
      </div>
      {status?.last_error && <p role="status" style={{ color: 'var(--status-warning)', marginBottom: 12 }}>{status.last_error}</p>}
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginBottom: 16 }}>
        <label>
          Serial port
          <select
            aria-label="ESP32 COM port"
            value={selectedPort}
            onChange={(event) => setSelectedPort(event.target.value)}
            style={{ display: 'block', minWidth: 250, marginTop: 6 }}
            disabled={busy || status?.connected}
          >
            <option value="">Auto-detect ESP32</option>
            {ports.map((item) => (
              <option key={item.device} value={item.device}>
                {item.device} · {item.description}
              </option>
            ))}
          </select>
        </label>
        <div style={{ display: 'flex', alignItems: 'end', gap: 8 }}>
          <button className="btn btn-secondary" onClick={() => void refreshPorts()} disabled={busy}>Refresh ports</button>
          {status?.connected
            ? <button className="btn btn-secondary" onClick={() => void disconnect()} disabled={busy}>Disconnect ESP32</button>
            : <button className="btn btn-primary" onClick={() => void connect()} disabled={busy}>{busy ? 'Connecting…' : 'Connect ESP32'}</button>}
        </div>
      </div>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
        {actions.map(({ action, label }) => (
          <button
            key={action}
            className={action === 'LED_ON' || action === 'LED_OFF' ? 'btn btn-primary' : 'btn btn-secondary'}
            onClick={() => void command(action)}
            disabled={busy || !status?.connected}
          >
            {label}
          </button>
        ))}
      </div>
      {error && <p role="alert" style={{ color: 'var(--status-critical)', marginTop: 14 }}>{error}</p>}
      {acknowledgement && (
        <p role="status" style={{ color: 'var(--accent-green)', marginTop: 14 }}>
          ESP32 acknowledged: {acknowledgement.request_id} · {acknowledgement.status} · LED {acknowledgement.led} · fan {acknowledgement.fan}
          {acknowledgement.monitoring ? ' · monitoring on' : ' · monitoring off'}
        </p>
      )}
      {latestTelemetry && (
        <p style={{ color: 'var(--text-secondary)', marginTop: 10 }}>
          Latest live synthetic telemetry: {String(latestTelemetry.power_w ?? '—')} W · LED {String(latestTelemetry.led_state ?? '—')} · fan {String(latestTelemetry.fan_state ?? '—')}
        </p>
      )}
      {recentEvents.length > 0 && (
        <div style={{ marginTop: 16 }}>
          <strong>Recent hardware events</strong>
          <ul style={{ color: 'var(--text-secondary)', margin: '8px 0 0 20px' }}>
            {recentEvents.map((item) => <li key={item}>{item}</li>)}
          </ul>
        </div>
      )}
    </section>
  );
}
