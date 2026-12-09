import Card from '../components/Card';
import StatusBadge from '../components/StatusBadge';

export default function DeviceStatus() {
  return (
    <div className="main-content">
      <div className="page-header">
        <h1 className="page-title">Devices &amp; telemetry sources</h1>
        <p className="page-subtitle">ESP32 demo device · COM3 · generated telemetry preview</p>
      </div>

      <div className="dashboard-grid">
        <Card title="ESP32 connection" icon="📡">
          <StatusBadge status="online" label="ESP32 connected · COM3" />
        </Card>
        <Card title="Telemetry stream" icon="📈">
          <StatusBadge status="online" label="Active" />
        </Card>
        <Card title="Demo data" icon="🧪">
          <StatusBadge status="normal" label="Ready" />
        </Card>
      </div>

      <Card title="ESP32 demo device" icon="🔧">
        <div className="table-container"><table className="data-table">
          <thead><tr><th>Device</th><th>Last sample</th><th>Status</th><th>Uptime</th><th>Wi-Fi RSSI</th><th>Firmware</th><th>Source</th></tr></thead>
          <tbody><tr>
            <td>ESP32-DEMO-001</td>
            <td>Just now</td>
            <td>Streaming</td>
            <td>72h</td>
            <td>-58 dBm</td>
            <td>Demo v1.0</td>
            <td>Generated demo data</td>
          </tr></tbody>
        </table></div>
        <p style={{ color: 'var(--text-muted)', marginTop: 12, fontSize: '0.8rem' }}>
          Device details and telemetry values are generated for demo display.
        </p>
      </Card>
    </div>
  );
}
