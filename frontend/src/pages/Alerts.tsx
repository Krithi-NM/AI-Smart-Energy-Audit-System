import Card from '../components/Card';
import StatusBadge from '../components/StatusBadge';
import { demoAnomalies, demoModelStatus } from '../demoData';

export default function Alerts() {
  return (
    <div className="main-content">
      <div className="page-header">
        <h1 className="page-title">Anomaly analysis</h1>
        <p className="page-subtitle">Generated demo signals and sample model status.</p>
        <StatusBadge status="warning" label={`${demoAnomalies.length} demo signals`} />
      </div>

      <div className="dashboard-grid-2">
        <Card title="Demo anomaly models" icon="🧠" glow="cyan">
          <p>Model status: <StatusBadge status="online" label="Trained · demo" /></p>
          <p>Algorithms: <strong>Isolation Forest + Random Forest</strong></p>
          <p>Training rows: <strong>{demoModelStatus.training_samples}</strong></p>
          <p>Features: {demoModelStatus.feature_names.join(', ')}</p>
          <p>Updated: {new Date(demoModelStatus.trained_at).toLocaleString()}</p>
        </Card>
        <Card title="Demo signal summary" icon="📊">
          <div className="card-value">{demoAnomalies.length}</div>
          <div className="card-footer">Generated sample signals</div>
        </Card>
      </div>

      <Card title="Demo signals" icon="🚨">
        <div className="table-container">
          <table className="data-table">
            <thead><tr><th>Timestamp</th><th>Appliance</th><th>Power</th><th>Method / score</th><th>Explanation</th><th>Suggested review</th></tr></thead>
            <tbody>{demoAnomalies.map((record, index) => (
              <tr key={`${record.timestamp}-${record.appliance_id}-${index}`}>
                <td>{new Date(record.timestamp).toLocaleString()}</td>
                <td>{record.appliance_id ?? 'Unassigned'}</td>
                <td>{record.power_w.toFixed(1)} W</td>
                <td><StatusBadge status={record.severity === 'high' ? 'critical' : 'warning'} label={`${record.method} · ${record.score.toFixed(3)}`} /></td>
                <td>{record.explanation}</td>
                <td>{record.recommended_action}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
        <p style={{ color: 'var(--text-muted)', marginTop: 12, fontSize: '0.8rem' }}>
          Demo signals are displayed locally and are not written to telemetry.
        </p>
      </Card>
    </div>
  );
}
