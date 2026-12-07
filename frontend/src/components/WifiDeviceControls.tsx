import { useEffect, useState, type FormEvent } from 'react';
import {
  fetchDevices,
  sendWifiVoltageCheck,
  type DeviceRecord,
  type HardwareAck,
} from '../api';

const MIN_ACCEPTED_VOLTAGE = 220;
const MAX_ACCEPTED_VOLTAGE = 240;
const DEVICE_ONLINE_WINDOW_MS = 120_000;

function isDeviceOnline(device: DeviceRecord): boolean {
  if (!device.last_seen) {
    return false;
  }
  const ageMs = Date.now() - new Date(device.last_seen).getTime();
  return Number.isFinite(ageMs) && ageMs >= 0 && ageMs < DEVICE_ONLINE_WINDOW_MS;
}

function WifiDeviceControl({ device }: { device: DeviceRecord }) {
  const [busy, setBusy] = useState(false);
  const [voltage, setVoltage] = useState('230');
  const [acknowledgement, setAcknowledgement] = useState<HardwareAck | null>(null);
  const [error, setError] = useState('');
  const online = isDeviceOnline(device);

  const execute = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setBusy(true);
    setError('');
    setAcknowledgement(null);
    try {
      const result = await sendWifiVoltageCheck(device.device_id, Number(voltage));
      setAcknowledgement(result);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'ESP32 did not respond to the voltage check.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <article style={{ borderTop: '1px solid var(--border-color)', paddingTop: 14, marginTop: 14 }}>
      <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 10, marginBottom: 12 }}>
        <strong>{device.device_id}</strong>
        <span className={`badge ${online ? 'badge-online' : 'badge-offline'}`}>
          <span className="badge-dot" />
          {online ? 'Wi-Fi online' : 'Offline'}
        </span>
        {device.wifi_rssi_dbm !== null &&
          <span style={{ color: 'var(--text-secondary)' }}>Wi-Fi RSSI {device.wifi_rssi_dbm} dBm</span>}
        {device.firmware_version &&
          <span style={{ color: 'var(--text-secondary)' }}>Firmware {device.firmware_version}</span>}
      </div>
      <p style={{ color: 'var(--text-secondary)', marginBottom: 14 }}>
        The ESP32 blinks for test values from {MIN_ACCEPTED_VOLTAGE} to {MAX_ACCEPTED_VOLTAGE} V, inclusive. This is a software test value, not a physical voltage measurement.
      </p>
      <form onSubmit={(event) => void execute(event)} style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'end', gap: 10 }}>
        <label style={{ display: 'grid', gap: 6, color: 'var(--text-secondary)' }}>
          Voltage to test (whole V)
          <input
            type="number"
            min="0"
            max="100000"
            step="1"
            required
            value={voltage}
            onChange={(event) => setVoltage(event.target.value)}
            aria-label={`Voltage to test for ${device.device_id}`}
            style={{ padding: '10px 12px', borderRadius: 8, border: '1px solid var(--border-color)', background: 'var(--bg-secondary)', color: 'var(--text-primary)' }}
          />
        </label>
        <button
          className="btn btn-primary"
          type="submit"
          disabled={busy || !online}
          style={{ opacity: busy || !online ? 0.55 : 1, cursor: busy || !online ? 'not-allowed' : 'pointer' }}
        >
          {busy ? 'Waiting for ESP32…' : 'Send voltage test'}
        </button>
      </form>
      {error && <p role="alert" style={{ color: 'var(--status-critical)', marginTop: 14 }}>{error}</p>}
      {acknowledgement && (
        <p role="status" style={{ color: acknowledgement.voltage_accepted ? 'var(--accent-green)' : 'var(--status-critical)', marginTop: 14 }}>
          {acknowledgement.voltage_accepted
            ? `${acknowledgement.voltage_v} V is within range; ESP32 acknowledged and blinked the LED.`
            : `${acknowledgement.voltage_v} V is outside range; ESP32 acknowledged and kept the LED off.`}
        </p>
      )}
    </article>
  );
}

export default function WifiDeviceControls() {
  const [devices, setDevices] = useState<DeviceRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    const refresh = () => {
      void fetchDevices()
        .then((items) => {
          if (active) {
            setDevices(items.filter((device) => device.source === 'esp32_firmware_generated'));
            setError('');
          }
        })
        .catch((reason: unknown) => {
          if (active) {
            setError(reason instanceof Error ? reason.message : 'Could not discover Wi-Fi devices.');
          }
        })
        .finally(() => {
          if (active) {
            setLoading(false);
          }
        });
    };
    refresh();
    const interval = window.setInterval(refresh, 5000);
    return () => {
      active = false;
      window.clearInterval(interval);
    };
  }, []);

  return (
    <section aria-label="ESP32 Wi-Fi controls">
      <p style={{ color: 'var(--text-secondary)' }}>
        Wi-Fi devices appear automatically after their firmware sends telemetry to this backend. USB/COM is not required for Wi-Fi control.
      </p>
      {error && <p role="alert" style={{ color: 'var(--status-critical)', marginTop: 14 }}>{error}</p>}
      {loading && devices.length === 0 && <p role="status">Searching for Wi-Fi devices…</p>}
      {!loading && !error && devices.length === 0 && (
        <p role="status" style={{ marginTop: 14 }}>
          No Wi-Fi devices have reported yet. The ESP32 must be able to reach the backend and post telemetry before it can be discovered.
        </p>
      )}
      {devices.map((device) => <WifiDeviceControl key={device.device_id} device={device} />)}
    </section>
  );
}
