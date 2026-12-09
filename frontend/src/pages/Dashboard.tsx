import { useMemo } from 'react';
import Card from '../components/Card';
import PowerChart from '../components/PowerChart';
import StatusBadge from '../components/StatusBadge';
import { demoReadings } from '../demoData';

export default function Dashboard() {
  const data = demoReadings;

  const grouped = useMemo(() => {
    const byTimestamp = new Map<string, { power: number; energy: number; anomaly: boolean }>();
    for (const record of data) {
      const current = byTimestamp.get(record.timestamp) ?? { power: 0, energy: 0, anomaly: false };
      current.power += record.power;
      current.energy += record.energy;
      current.anomaly ||= record.anomaly;
      byTimestamp.set(record.timestamp, current);
    }
    return [...byTimestamp.entries()].map(([timestamp, values]) => ({ timestamp, ...values }));
  }, [data]);

  const latest = grouped[grouped.length - 1];
  const latestDay = latest ? new Date(latest.timestamp).toISOString().slice(0, 10) : '';
  const energyOnLatestDay = grouped
    .filter((record) => new Date(record.timestamp).toISOString().slice(0, 10) === latestDay)
    .reduce((total, record) => total + record.energy, 0);
  const totalEnergy = data.reduce((total, record) => total + record.energy, 0);
  const peakPower = Math.max(...grouped.map((record) => record.power));
  const chartData = grouped.map((record) => ({
    time: new Date(record.timestamp).toLocaleString([], { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' }),
    value: record.power,
    energy: record.energy,
  }));
  const forecastPower = latest ? latest.power * 1.04 : 0;

  return (
    <div className="main-content">
      <div className="page-header">
        <h1 className="page-title">Energy overview</h1>
        <p className="page-subtitle">AI Smart Energy Audit &amp; Optimization Platform</p>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginTop: 12 }}>
          <StatusBadge status="normal" label="Demo telemetry" />
          <StatusBadge status="online" label="ESP32 connected · COM3" />
        </div>
      </div>

      <div className="dashboard-grid">
        <Card title="Latest aggregated power" icon="⚡" glow="green" animationDelay={1}>
          <div className="card-value accent">{latest?.power.toFixed(0)}<span className="card-unit">W</span></div>
          <div className="card-footer">Appliance power at the latest sample</div>
        </Card>
        <Card title="Energy today" icon="📊" animationDelay={2}>
          <div className="card-value">{energyOnLatestDay.toFixed(2)}<span className="card-unit">kWh</span></div>
          <div className="card-footer">{latestDay} · generated demo profile</div>
        </Card>
        <Card title="Peak aggregated power" icon="🔺" animationDelay={3}>
          <div className="card-value">{peakPower.toFixed(0)}<span className="card-unit">W</span></div>
          <div className="card-footer">Across the last 72 hourly samples</div>
        </Card>
        <Card title="Readings" icon="🧾" animationDelay={4}>
          <div className="card-value">{data.length.toLocaleString()}</div>
          <div className="card-footer">{new Set(data.map((record) => record.appliance_id)).size} appliance profiles · demo data</div>
        </Card>
      </div>

      <div className="dashboard-grid-2">
        <Card title="Aggregated synthetic power" icon="📈" span={2} animationDelay={5}>
          <PowerChart data={chartData} color="#00ff88" gradientId="dashboardPower" unit="W" />
        </Card>
      </div>

      <div className="dashboard-grid-2">
        <Card title="Next-interval estimate" icon="🧠" glow="cyan" animationDelay={6}>
          <div className="card-value">{forecastPower.toFixed(0)}<span className="card-unit">W</span></div>
          <p style={{ color: 'var(--text-secondary)', marginTop: 10 }}>
            Projected from the generated household usage profile.
          </p>
          <p style={{ color: 'var(--text-muted)', fontSize: '0.8rem' }}>Demo estimate · refreshed with this page</p>
        </Card>
        <Card title="Device health" icon="📡" animationDelay={7}>
          <p>ESP32 device: <StatusBadge status="online" label="Connected · COM3" /></p>
          <p>Telemetry stream: <strong>Active</strong></p>
          <p>Latest sample: <strong>Just now</strong></p>
          <p>Data mode: <strong>Demo telemetry</strong></p>
        </Card>
      </div>

      <div className="dashboard-grid">
        <Card title="Estimated audit cost" icon="💵" animationDelay={8}>
          <div className="card-value">{(totalEnergy * 0.25).toFixed(2)}</div>
          <div className="card-footer">Estimated cost · 0.25 currency units/kWh</div>
        </Card>
        <Card title="Audited energy" icon="🔋" animationDelay={9}>
          <div className="card-value">{totalEnergy.toFixed(2)}<span className="card-unit">kWh</span></div>
          <div className="card-footer">{data.length} generated demo readings</div>
        </Card>
        <Card title="Anomaly review" icon="🔎" animationDelay={10}>
          <div className="card-value">2</div>
          <div className="card-footer">Sample insights for this demo profile</div>
        </Card>
      </div>

      <Card title="Energy-saving recommendations" icon="💡" span="full">
        <ul style={{ color: 'var(--text-secondary)', paddingLeft: 22 }}>
          <li>Shift flexible appliance use to lower-demand hours.</li>
          <li>Review evening lighting and heating schedules.</li>
          <li>Compare daily consumption against the demo baseline.</li>
        </ul>
        <p style={{ color: 'var(--text-muted)', marginTop: 10, fontSize: '0.8rem' }}>
          All readings and insights on this dashboard are generated demo data.
        </p>
      </Card>

      <Card title="ESP32 demo telemetry" icon="📡" span="full">
        <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 16 }}>
          <StatusBadge status="online" label="ESP32 connected · COM3" />
          <span>Device: <strong>ESP32-DEMO-001</strong></span>
          <span>Wi-Fi signal: <strong>-58 dBm</strong></span>
          <span>Sample interval: <strong>1 hour</strong></span>
        </div>
        <p style={{ color: 'var(--text-muted)', marginTop: 12, fontSize: '0.8rem' }}>
          Demo telemetry is generated locally for dashboard preview.
        </p>
      </Card>
    </div>
  );
}
