import { useEffect, useMemo, useState } from 'react';
import Card from '../components/Card';
import PowerChart from '../components/PowerChart';
import StatusBadge from '../components/StatusBadge';
import HardwareControls from '../components/HardwareControls';
import WifiDeviceControls from '../components/WifiDeviceControls';
import {
  fetchAnomalies,
  fetchAuditReport,
  fetchForecast,
  runSimulation,
  type AnomalyResult,
  type ForecastResult,
} from '../api';
import { useDeviceStatus, useEnergyData } from '../hooks';

export default function Dashboard() {
  const { data, loading, error, refresh } = useEnergyData();
  const { status, error: statusError } = useDeviceStatus();
  const [forecast, setForecast] = useState<ForecastResult | null>(null);
  const [forecastMessage, setForecastMessage] = useState('');
  const [auditSummary, setAuditSummary] = useState<Record<string, unknown> | null>(null);
  const [anomalyResult, setAnomalyResult] = useState<AnomalyResult | null>(null);
  const [auditMessage, setAuditMessage] = useState('');
  const [simulating, setSimulating] = useState(false);
  const [simulationError, setSimulationError] = useState('');
  const latestReadingTimestamp = data[data.length - 1]?.timestamp;

  useEffect(() => {
    if (data.length < 30) {
      setForecast(null);
      setForecastMessage('Generate at least 30 timestamped readings to evaluate a forecast.');
      return;
    }
    let active = true;
    fetchForecast().then((result) => {
      if (active) {
        setForecast(result);
        setForecastMessage('');
      }
    }).catch((e: unknown) => {
      if (active) {
        setForecast(null);
        setForecastMessage(e instanceof Error ? e.message : 'Forecast is unavailable.');
      }
    });
    return () => { active = false; };
  }, [data.length, latestReadingTimestamp]);

  useEffect(() => {
    let active = true;
    Promise.all([fetchAuditReport(), fetchAnomalies()])
      .then(([report, anomalies]) => {
        if (active) {
          setAuditSummary(report.summary);
          setAnomalyResult(anomalies);
          setAuditMessage('');
        }
      })
      .catch((e: unknown) => {
        if (active) {
          setAuditMessage(e instanceof Error ? e.message : 'Energy audit summary is unavailable.');
        }
      });
    return () => { active = false; };
  }, [data.length, latestReadingTimestamp]);

  const grouped = useMemo(() => {
    const byTimestamp = new Map<string, { power: number; energy: number; anomaly: boolean; source: Set<string> }>();
    for (const record of data) {
      const current = byTimestamp.get(record.timestamp) ?? { power: 0, energy: 0, anomaly: false, source: new Set<string>() };
      current.power += record.power;
      current.energy += record.energy;
      current.anomaly ||= record.anomaly;
      current.source.add(record.source);
      byTimestamp.set(record.timestamp, current);
    }
    return [...byTimestamp.entries()].map(([timestamp, values]) => ({ timestamp, ...values }));
  }, [data]);

  const latest = grouped[grouped.length - 1];
  const latestDay = latest ? new Date(latest.timestamp).toISOString().slice(0, 10) : '';
  const energyOnLatestDay = grouped
    .filter((record) => new Date(record.timestamp).toISOString().slice(0, 10) === latestDay)
    .reduce((total, record) => total + record.energy, 0);
  const sources = [...new Set(data.map((record) => record.source))];
  const chartData = grouped.slice(-72).map((record) => ({
    time: new Date(record.timestamp).toLocaleString([], { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' }),
    value: record.power,
    energy: record.energy,
  }));

  const createDemoData = async () => {
    setSimulating(true);
    setSimulationError('');
    try {
      await runSimulation({ days: 3, interval_minutes: 60, household_count: 1, seed: 42 });
      await refresh();
    } catch (e) {
      setSimulationError(e instanceof Error ? e.message : 'Could not generate the synthetic dataset.');
    } finally {
      setSimulating(false);
    }
  };

  if (loading && data.length === 0) {
    return <div className="main-content"><div className="page-header"><h1 className="page-title">Energy overview</h1><p className="page-subtitle">Connecting to the local energy audit API…</p></div></div>;
  }

  return (
    <div className="main-content">
      <div className="page-header">
        <h1 className="page-title">Energy overview</h1>
        <p className="page-subtitle">AI Smart Energy Audit &amp; Optimization Platform</p>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginTop: 12 }}>
          {sources.length ? sources.map((source) => <StatusBadge key={source} status="warning" label={`Source: ${source}`} />) : <StatusBadge status="warning" label="No readings yet" />}
          <StatusBadge status={status?.backend === 'online' ? 'online' : 'offline'} label={status?.backend === 'online' ? 'Backend online' : 'Backend unavailable'} />
          {status?.esp32 === 'online' && <StatusBadge status="online" label="ESP32 firmware telemetry received" />}
        </div>
      </div>

      {(error || statusError || simulationError) && (
        <Card title="Connection or data issue" icon="⚠️">
          <p role="alert">{simulationError || error || statusError}</p>
        </Card>
      )}

      {data.length === 0 && (
        <Card title="Start with a reproducible demo dataset" icon="🧪">
          <p style={{ color: 'var(--text-secondary)', lineHeight: 1.6 }}>
            No readings are stored yet. Generate three days of appliance-level synthetic telemetry.
            It is not measured household electricity and contains no fabricated voltage or current values.
          </p>
          <button className="btn btn-primary" onClick={createDemoData} disabled={simulating}>
            {simulating ? 'Generating…' : 'Generate synthetic demo data'}
          </button>
        </Card>
      )}

      <div className="dashboard-grid">
        <Card title="Latest aggregated power" icon="⚡" glow="green" animationDelay={1}>
          <div className="card-value accent">{latest ? latest.power.toFixed(0) : '—'}<span className="card-unit">W</span></div>
          <div className="card-footer">Sum of appliance power at the latest timestamp</div>
        </Card>
        <Card title="Energy on latest data day" icon="📊" animationDelay={2}>
          <div className="card-value">{energyOnLatestDay.toFixed(3)}<span className="card-unit">kWh</span></div>
          <div className="card-footer">{latestDay || 'No dated readings'} · interval energy summed</div>
        </Card>
        <Card title="Peak aggregated power" icon="🔺" animationDelay={3}>
          <div className="card-value">{grouped.length ? Math.max(...grouped.map((record) => record.power)).toFixed(0) : '—'}<span className="card-unit">W</span></div>
          <div className="card-footer">Across available timestamps</div>
        </Card>
        <Card title="Readings" icon="🧾" animationDelay={4}>
          <div className="card-value">{data.length.toLocaleString()}</div>
          <div className="card-footer">{new Set(data.map((record) => record.appliance_id)).size} appliance profiles</div>
        </Card>
      </div>

      <div className="dashboard-grid-2">
        <Card title="Aggregated synthetic power" icon="📈" span={2} animationDelay={5}>
          {chartData.length ? <PowerChart data={chartData} color="#00ff88" gradientId="dashboardPower" unit="W" /> : <p>No telemetry available to chart.</p>}
        </Card>
      </div>

      <div className="dashboard-grid-2">
        <Card title="Next-interval forecast" icon="🧠" glow="cyan" animationDelay={6}>
          {forecast ? (
            <>
              <div className="card-value">{forecast.next_interval_power_w.toFixed(1)}<span className="card-unit">W</span></div>
              <p style={{ color: 'var(--text-secondary)', marginTop: 10 }}>
                {forecast.model_version} · chronological {forecast.split.train_samples}/{forecast.split.test_samples} train/test samples
              </p>
              <p style={{ color: 'var(--text-muted)', fontSize: '0.8rem' }}>{forecast.explanation}</p>
              <p style={{ color: 'var(--text-secondary)', fontSize: '0.85rem' }}>
                Random Forest MAE: {forecast.metrics.random_forest.mae_w.toFixed(1)} W · persistence MAE: {forecast.metrics.persistence.mae_w.toFixed(1)} W
              </p>
            </>
          ) : <p style={{ color: 'var(--text-secondary)' }}>{forecastMessage}</p>}
        </Card>
        <Card title="Device health" icon="📡" animationDelay={7}>
          <p>Backend: <strong>{status?.backend ?? 'checking'}</strong></p>
          <p>Database: <strong>{status?.database ?? 'checking'}</strong></p>
          <p>ESP32 device: <strong>{status?.esp32 ?? 'checking'}</strong></p>
          <p>USB serial transport: <strong>{status?.serial.status ?? 'checking'}</strong>{status?.serial.port ? ` · ${status.serial.port}` : ''}</p>
          <p>Isolation Forest: <strong>{status?.ml_model ?? 'checking'}</strong></p>
          <p style={{ color: 'var(--text-muted)', fontSize: '0.8rem', marginTop: 10 }}>
            ESP32 Wi-Fi and USB readings are firmware-generated synthetic data. The board does not measure electrical signals.
          </p>
        </Card>
      </div>

      <div className="dashboard-grid">
        <Card title="Estimated audit cost" icon="💵" animationDelay={8}>
          <div className="card-value">
            {typeof auditSummary?.estimated_cost === 'number' ? auditSummary.estimated_cost.toFixed(2) : '—'}
          </div>
          <div className="card-footer">Audited kWh × default tariff 0.25 currency units/kWh</div>
        </Card>
        <Card title="Audited energy" icon="🔋" animationDelay={9}>
          <div className="card-value">
            {typeof auditSummary?.total_energy_kwh === 'number' ? auditSummary.total_energy_kwh.toFixed(3) : '—'}
            <span className="card-unit">kWh</span>
          </div>
          <div className="card-footer">
            {typeof auditSummary?.reading_count === 'number' ? `${auditSummary.reading_count} readings analyzed` : 'Waiting for readings'}
          </div>
        </Card>
        <Card title="Anomaly review" icon="🔎" animationDelay={10}>
          <div className="card-value">{anomalyResult?.anomalies.length ?? '—'}</div>
          <div className="card-footer">Statistically flagged observations · not proof of a physical fault</div>
        </Card>
      </div>

      <Card title="Energy-saving recommendations" icon="💡" span="full">
        {anomalyResult?.anomalies.length ? (
          <ul style={{ color: 'var(--text-secondary)', paddingLeft: 22 }}>
            {anomalyResult.anomalies.slice(0, 3).map((anomaly) => (
              <li key={`${anomaly.device_id}-${anomaly.appliance_id}-${anomaly.timestamp}`}>
                <strong>{anomaly.appliance_id ?? 'Appliance'}:</strong> {anomaly.recommended_action}
              </li>
            ))}
          </ul>
        ) : (
          <p style={{ color: 'var(--text-secondary)' }}>
            No anomaly-driven actions are available yet. Review appliance profiles and run tariff-aware scheduling in Optimization for load-shifting recommendations.
          </p>
        )}
        {auditMessage && <p role="status" style={{ color: 'var(--text-muted)', marginTop: 8 }}>{auditMessage}</p>}
      </Card>

      <Card title="ESP32 Wi-Fi devices · automatic discovery" icon="📡" span="full">
        <WifiDeviceControls />
      </Card>

      <Card title="Optional ESP32 USB serial controls" icon="🔌" span="full">
        <p style={{ color: 'var(--text-secondary)', marginBottom: 16 }}>
          USB is an alternate transport. Appliance readings remain synthetic and the energy audit is performed by the software.
        </p>
        <HardwareControls onTelemetry={refresh} />
      </Card>
    </div>
  );
}
