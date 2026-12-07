import { useEffect, useState } from 'react';
import Card from '../components/Card';
import StatusBadge from '../components/StatusBadge';
import {
  fetchAnomalies,
  fetchLatestAnomalyTest,
  fetchMLStatus,
  runAnomalyTests,
  trainAnomalyModel,
  type AnomalyResult,
  type AnomalyTestResult,
} from '../api';

export default function Alerts() {
  const [result, setResult] = useState<AnomalyResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [model, setModel] = useState<Awaited<ReturnType<typeof fetchMLStatus>> | null>(null);
  const [testResult, setTestResult] = useState<AnomalyTestResult | null>(null);
  const [working, setWorking] = useState(false);

  useEffect(() => {
    let active = true;
    const refresh = async () => {
      try {
        const [anomalies, status, latestTest] = await Promise.all([
          fetchAnomalies(),
          fetchMLStatus(),
          fetchLatestAnomalyTest(),
        ]);
        if (active) {
          setResult(anomalies);
          setModel(status);
          setTestResult(latestTest);
          setError('');
        }
      } catch (e) {
        if (active) setError(e instanceof Error ? e.message : 'Anomaly analysis failed.');
      } finally {
        if (active) setLoading(false);
      }
    };
    void refresh();
    const interval = window.setInterval(refresh, 10000);
    return () => { active = false; window.clearInterval(interval); };
  }, []);

  const anomalies = result?.anomalies ?? [];

  const train = async () => {
    setWorking(true);
    setError('');
    try {
      setModel(await trainAnomalyModel());
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Normal-baseline training failed.');
    } finally {
      setWorking(false);
    }
  };

  const runTests = async () => {
    setWorking(true);
    setError('');
    try {
      setTestResult(await runAnomalyTests());
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Injected anomaly testing failed.');
    } finally {
      setWorking(false);
    }
  };

  return (
    <div className="main-content">
      <div className="page-header">
        <h1 className="page-title">Anomaly analysis</h1>
        <p className="page-subtitle">Statistical and Isolation Forest flags describe unusual data patterns, not appliance faults.</p>
        {!loading && <StatusBadge status={anomalies.length ? 'warning' : 'normal'} label={`${anomalies.length} flagged readings`} />}
      </div>

      {error && <Card title="Analysis unavailable" icon="⚠️"><p role="alert">{error}</p></Card>}
      <div className="dashboard-grid-2">
        <Card title="Isolation Forest normal baseline" icon="🧠" glow="cyan">
          <p>Model status: <strong>{model?.trained ? 'trained' : loading ? 'checking' : 'not trained'}</strong></p>
          <p>Normal baseline rows: <strong>{model?.training_samples ?? 0}</strong></p>
          <p>Features: {model?.feature_names.join(', ') ?? 'Power, previous power, difference, rolling statistics, operating state, expected schedule'}</p>
          {model?.trained_at && <p>Saved: {new Date(model.trained_at).toLocaleString()}</p>}
          <button className="btn btn-primary" onClick={() => void train()} disabled={working}>
            {working ? 'Working…' : 'Train from normal readings'}
          </button>
          <p style={{ color: 'var(--text-muted)', marginTop: 10 }}>
            Training excludes records labelled anomalous and never uses injected-test observations.
          </p>
        </Card>
        <Card title="Isolated software anomaly tests" icon="🧪">
          <p>Runs sudden spike, sustained increase, unexpected consumption during an OFF schedule, and historical deviation scenarios.</p>
          <button className="btn btn-secondary" onClick={() => void runTests()} disabled={working || !model?.trained}>
            {working ? 'Working…' : 'Run injected anomaly tests'}
          </button>
          <p style={{ color: 'var(--text-muted)', marginTop: 10 }}>
            Injected observations are stored separately as <code>injected_test</code>; they are not added to ESP32 telemetry or the normal baseline.
          </p>
        </Card>
      </div>
      {testResult && (
        <>
          <div className="dashboard-grid">
            <Card title="Injected-test precision" icon="🎯"><div className="card-value">{(testResult.metrics.precision * 100).toFixed(1)}<span className="card-unit">%</span></div></Card>
            <Card title="Injected-test recall" icon="📡"><div className="card-value">{(testResult.metrics.recall * 100).toFixed(1)}<span className="card-unit">%</span></div></Card>
            <Card title="Injected-test F1" icon="⚖️"><div className="card-value">{testResult.metrics.f1.toFixed(3)}</div></Card>
            <Card title="Test observations" icon="🧾"><div className="card-value">{testResult.observation_count}</div><div className="card-footer">Source: {testResult.data_source}</div></Card>
          </div>
          <Card title="Injected-test confusion matrix" icon="🧮">
            <div className="table-container"><table className="data-table">
              <thead><tr><th>Ground truth</th><th>Predicted normal</th><th>Predicted anomaly</th></tr></thead>
              <tbody>
                <tr><td>Normal</td><td>{testResult.metrics.confusion_matrix.actual_normal.predicted_normal}</td><td>{testResult.metrics.confusion_matrix.actual_normal.predicted_anomaly}</td></tr>
                <tr><td>Anomaly</td><td>{testResult.metrics.confusion_matrix.actual_anomaly.predicted_normal}</td><td>{testResult.metrics.confusion_matrix.actual_anomaly.predicted_anomaly}</td></tr>
              </tbody>
            </table></div>
            <div className="table-container"><table className="data-table">
              <thead><tr><th>Scenario</th><th>Data source</th><th>Ground truth</th><th>Prediction</th><th>Power</th><th>Score</th></tr></thead>
              <tbody>{testResult.observations.map((item, index) => (
                <tr key={`${testResult.test_run_id}-${index}`}>
                  <td>{item.scenario}</td><td>{item.data_source}</td><td>{item.ground_truth ? 'ANOMALY' : 'NORMAL'}</td>
                  <td>{item.prediction}</td><td>{item.power_w.toFixed(1)} W</td><td>{item.score.toFixed(3)}</td>
                </tr>
              ))}</tbody>
            </table></div>
          </Card>
        </>
      )}
      {loading ? (
        <Card><p>Analyzing available readings…</p></Card>
      ) : anomalies.length === 0 && !error ? (
        <Card animationDelay={1}>
          <div className="empty-state">
            <div className="empty-state-icon">ℹ️</div>
            <div className="empty-state-title">{result ? 'No unusual readings flagged' : 'Not enough data'}</div>
            <div className="empty-state-desc">Flags are statistical review prompts only; they do not prove an appliance is faulty or unsafe.</div>
          </div>
        </Card>
      ) : (
        <Card title="Flagged readings" icon="🚨">
          <div className="table-container">
            <table className="data-table">
              <thead><tr><th>Timestamp</th><th>Appliance</th><th>Power</th><th>Method / score</th><th>Explanation</th><th>Suggested review</th></tr></thead>
              <tbody>
                {anomalies.map((record, index) => (
                  <tr key={`${record.timestamp}-${record.appliance_id}-${index}`}>
                    <td>{new Date(record.timestamp).toLocaleString()}</td>
                    <td>{record.appliance_id ?? 'Unassigned'}</td>
                    <td>{record.power_w.toFixed(1)} W</td>
                    <td><StatusBadge status={record.severity === 'high' ? 'critical' : 'warning'} label={`${record.method} · ${record.score.toFixed(3)}`} /></td>
                    <td>{record.explanation}</td>
                    <td>{record.recommended_action}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {result?.evaluation && (
            <p style={{ color: 'var(--text-secondary)', marginTop: 16 }}>
              Synthetic-label evaluation: precision {(result.evaluation.precision * 100).toFixed(1)}% · recall {(result.evaluation.recall * 100).toFixed(1)}% · F1 {result.evaluation.f1.toFixed(3)}.
            </p>
          )}
        </Card>
      )}
    </div>
  );
}
