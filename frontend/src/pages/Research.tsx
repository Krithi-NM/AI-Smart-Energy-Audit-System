import { useEffect, useState } from 'react';
import Card from '../components/Card';
import { fetchResearchScenarios, runResearchExperiment, type ResearchResult } from '../api';

export default function Research() {
  const [scenarios, setScenarios] = useState<Array<{ id: string; fault_type: string; description: string }>>([]);
  const [scenario, setScenario] = useState('combined');
  const [faultType, setFaultType] = useState('bias');
  const [seed, setSeed] = useState(42);
  const [magnitude, setMagnitude] = useState(20);
  const [result, setResult] = useState<ResearchResult | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    fetchResearchScenarios()
      .then((value) => setScenarios(value.scenarios))
      .catch((e: unknown) => setError(e instanceof Error ? e.message : 'Could not load scenarios'));
  }, []);

  const run = async () => {
    setRunning(true);
    setError('');
    try {
      const payload = await runResearchExperiment({
        scenario, seed, samples: 300, noise: 1, fault_type: faultType,
        fault_onset: 120, fault_duration: 100, fault_magnitude: magnitude,
        drift_rate: 0.25, process_change_onset: 180,
        process_change_magnitude: 25, stale_interval: 5,
        methods: ['threshold', 'cross_channel', 'naive_adaptive', 'trust_gate'],
      });
      setResult(payload);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Experiment failed');
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="main-content">
      <div className="page-header">
        <h1 className="page-title">Sensor-trust research</h1>
        <p className="page-subtitle">Software-only simulated telemetry · ESP32 or laptop-generated</p>
        <p style={{ color: 'var(--status-warning)', maxWidth: 900 }}>
          No physical energy measurements or sensor faults are performed. Ground-truth labels are evaluation-only.
        </p>
      </div>

      {error && <Card title="Experiment issue" icon="⚠️"><p role="alert">{error}</p></Card>}

      <div className="dashboard-grid-2">
        <Card title="Scenario controls" icon="🧪">
          <label>Scenario
            <select value={scenario} onChange={(e) => {
              setScenario(e.target.value);
              const chosen = scenarios.find((item) => item.id === e.target.value);
              if (chosen) setFaultType(chosen.fault_type);
            }}>
              {scenarios.map((item) => <option key={item.id} value={item.id}>{item.id}: {item.description}</option>)}
            </select>
          </label>
          <label>Fault type
            <select value={faultType} onChange={(e) => setFaultType(e.target.value)}>
              {['none', 'drift', 'bias', 'stuck', 'noise', 'missing', 'stale'].map((item) => <option key={item}>{item}</option>)}
            </select>
          </label>
          <label>Random seed
            <input type="number" value={seed} min="0" onChange={(e) => setSeed(Number(e.target.value))} />
          </label>
          <label>Fault magnitude
            <input type="number" value={magnitude} min="0" onChange={(e) => setMagnitude(Number(e.target.value))} />
          </label>
          <button className="btn btn-primary" onClick={run} disabled={running}>
            {running ? 'Running experiment…' : 'Run comparable configurations'}
          </button>
        </Card>
        <Card title="Research limitations" icon="🛡️">
          <p>Values are synthetic research units, not volts, amperes, wattage, temperature, or real energy.</p>
          <p>No hardware other than an ESP32 DevKit V1 and laptop is required.</p>
          <p>Results demonstrate behavior only under the configured simulation assumptions.</p>
        </Card>
      </div>

      {result && (
        <>
          <div className="dashboard-grid">
            {result.experiments.map((experiment) => (
              <Card key={experiment.experiment_id} title={experiment.method} icon="📊" animationDelay={1}>
                <div className="card-value">{(experiment.metrics.accuracy * 100).toFixed(1)}<span className="card-unit">%</span></div>
                <div className="card-footer">Accuracy · {experiment.sample_count} synthetic samples</div>
                <p>Uncertainty: {(experiment.metrics.uncertainty_rate * 100).toFixed(1)}%</p>
                <p>Incorrect confident: {(experiment.metrics.incorrect_confident_diagnosis_rate * 100).toFixed(1)}%</p>
                <p>Gate activations: {experiment.adaptation.gate_activation_count}</p>
              </Card>
            ))}
          </div>
          {result.experiments.map((experiment) => (
            <Card key={`${experiment.experiment_id}-matrix`} title={`${experiment.method} confusion matrix`} icon="🧮">
              <table style={{ width: '100%', borderCollapse: 'collapse', color: 'var(--text-primary)' }}>
                <thead><tr><th style={{ textAlign: 'left' }}>Actual \\ Predicted</th>{['NORMAL', 'PROCESS_CHANGE', 'SENSOR_FAULT', 'UNCERTAIN'].map((label) => <th key={label}>{label}</th>)}</tr></thead>
                <tbody>
                  {['NORMAL', 'PROCESS_CHANGE', 'SENSOR_FAULT', 'UNCERTAIN'].map((actual) => (
                    <tr key={actual}><td>{actual}</td>{['NORMAL', 'PROCESS_CHANGE', 'SENSOR_FAULT', 'UNCERTAIN'].map((predicted) => (
                      <td key={predicted}>{experiment.metrics.confusion_matrix[actual]?.[predicted] ?? 0}</td>
                    ))}</tr>
                  ))}
                </tbody>
              </table>
              <div style={{ display: 'flex', gap: 8, marginTop: 12 }}>
                <a className="btn" href={`/api/research/exports/${experiment.experiment_id}?format=csv`}>Export CSV</a>
                <a className="btn" href={`/api/research/exports/${experiment.experiment_id}?format=json`}>Export JSON</a>
              </div>
            </Card>
          ))}
        </>
      )}
    </div>
  );
}
