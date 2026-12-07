import { useEffect, useState } from 'react';
import Card from '../components/Card';
import StatusBadge from '../components/StatusBadge';
import { fetchDevices, type DeviceRecord } from '../api';
import { useDeviceStatus } from '../hooks';

export default function DeviceStatus() {
  const { status, error: statusError } = useDeviceStatus(10000);
  const [devices, setDevices] = useState<DeviceRecord[]>([]);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    const refresh = () => fetchDevices()
      .then((items) => { if (active) { setDevices(items); setError(''); } })
      .catch((e: unknown) => { if (active) setError(e instanceof Error ? e.message : 'Device list is unavailable.'); });
    refresh();
    const timer = window.setInterval(refresh, 10000);
    return () => { active = false; window.clearInterval(timer); };
  }, []);

  const firmwareDevices = devices.filter(
    (device) => device.source === 'esp32_firmware_generated' || device.source === 'esp32_usb_serial',
  );
  const simulatedDevices = devices.filter((device) => device.source === 'simulated');

  return (
    <div className="main-content">
      <div className="page-header">
        <h1 className="page-title">Devices &amp; telemetry sources</h1>
        <p className="page-subtitle">USB serial command/telemetry status and stored devices. ESP32 USB power values are synthetic, not electrical measurements.</p>
      </div>

      {(error || statusError) && <Card title="Could not refresh device status" icon="⚠️"><p role="alert">{error || statusError}</p></Card>}

      <div className="dashboard-grid">
        <Card title="FastAPI backend" icon="🖥️">
          <StatusBadge status={status?.backend === 'online' ? 'online' : 'offline'} label={status?.backend ?? 'checking'} />
        </Card>
        <Card title="Database" icon="🗄️">
          <StatusBadge status={status?.database === 'connected' ? 'online' : 'warning'} label={status?.database ?? 'checking'} />
        </Card>
        <Card title="ESP32 connection" icon="📡">
          <StatusBadge status={status?.esp32 === 'online' ? 'online' : 'warning'} label={status?.esp32 === 'online' ? 'recent telemetry' : 'not recently seen'} />
          <p style={{ marginTop: 10 }}>USB serial: {status?.serial.status ?? 'checking'}{status?.serial.port ? ` · ${status.serial.port}` : ''}</p>
        </Card>
      </div>

      <Card title="ESP32 devices (USB and firmware)" icon="🔧">
        {firmwareDevices.length ? (
          <div className="table-container"><table className="data-table">
            <thead><tr><th>Device</th><th>Last seen (UTC)</th><th>Status</th><th>Uptime</th><th>Wi-Fi RSSI</th><th>Firmware</th><th>Source</th></tr></thead>
            <tbody>{firmwareDevices.map((device) => (
              <tr key={device.device_id}>
                <td>{device.device_id}</td>
                <td>{device.last_seen ? new Date(device.last_seen).toLocaleString() : '—'}</td>
                <td>{device.status}</td>
                <td>{device.uptime_seconds === null ? '—' : `${device.uptime_seconds}s`}</td>
                <td>{device.wifi_rssi_dbm === null ? '—' : `${device.wifi_rssi_dbm} dBm`}</td>
                <td>{device.firmware_version ?? '—'}</td>
                <td>{device.source}</td>
              </tr>
            ))}</tbody>
          </table></div>
        ) : <p>No ESP32 USB or firmware telemetry has reached the backend yet. A device is not assumed to be connected.</p>}
      </Card>

      <Card title="Laptop simulator devices" icon="🧪">
        {simulatedDevices.length ? (
          <ul>{simulatedDevices.map((device) => <li key={device.device_id}>{device.device_id} · last sample {device.last_seen ? new Date(device.last_seen).toLocaleString() : '—'} · source: {device.source}</li>)}</ul>
        ) : <p>No synthetic simulator data has been generated yet.</p>}
      </Card>
    </div>
  );
}
