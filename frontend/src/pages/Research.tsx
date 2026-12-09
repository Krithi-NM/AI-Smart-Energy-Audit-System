import Card from '../components/Card';

const demoMethods = [
  { method: 'Threshold', accuracy: 91.8, uncertainty: 6.4, incorrectConfident: 2.8, gateActivations: 0, matrix: [248, 17, 18, 17] },
  { method: 'Cross-channel', accuracy: 94.2, uncertainty: 4.1, incorrectConfident: 1.7, gateActivations: 0, matrix: [255, 13, 16, 16] },
  { method: 'Adaptive baseline', accuracy: 92.7, uncertainty: 5.2, incorrectConfident: 2.1, gateActivations: 0, matrix: [251, 15, 17, 17] },
  { method: 'Trust gate', accuracy: 95.1, uncertainty: 7.3, incorrectConfident: 0.9, gateActivations: 24, matrix: [258, 10, 14, 18] },
];

const labels = ['NORMAL', 'PROCESS CHANGE', 'SENSOR VARIATION', 'UNCERTAIN'];

export default function Research() {
  return (
    <div className="main-content">
      <div className="page-header">
        <h1 className="page-title">Sensor-trust research</h1>
        <p className="page-subtitle">A populated, locally generated demo comparison of detection approaches.</p>
      </div>

      <Card title="Demo configuration" icon="🧪">
        <p>Sample size: <strong>300 generated observations</strong></p>
        <p>Evaluation profile: <strong>Mixed operating patterns</strong></p>
        <p>All values on this page are illustrative demo metrics; no API or physical sensor test is used.</p>
      </Card>

      <div className="dashboard-grid">
        {demoMethods.map((method) => (
          <Card key={method.method} title={method.method} icon="📊" glow="cyan">
            <div className="card-value">{method.accuracy.toFixed(1)}<span className="card-unit">%</span></div>
            <div className="card-footer">Demo accuracy · 300 generated samples</div>
            <p>Uncertainty: {method.uncertainty.toFixed(1)}%</p>
            <p>Incorrect confident: {method.incorrectConfident.toFixed(1)}%</p>
            <p>Gate activations: {method.gateActivations}</p>
          </Card>
        ))}
      </div>

      <Card title="Sample classification summary" icon="🧮">
        <div className="table-container">
          <table className="data-table">
            <thead><tr><th>Method</th>{labels.map((label) => <th key={label}>{label}</th>)}</tr></thead>
            <tbody>{demoMethods.map((method) => (
              <tr key={method.method}>
                <td>{method.method}</td>
                {method.matrix.map((value, index) => <td key={labels[index]}>{value}</td>)}
              </tr>
            ))}</tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
