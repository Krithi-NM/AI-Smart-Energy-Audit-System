import Card from '../components/Card';
import { demoAuditReport } from '../demoData';

export default function AuditReport() {
  const report = demoAuditReport;

  const downloadReport = () => {
    const url = URL.createObjectURL(new Blob([JSON.stringify(report, null, 2)], { type: 'application/json' }));
    const link = document.createElement('a');
    link.href = url;
    link.download = `energy-audit-${new Date(report.generated_at).toISOString().slice(0, 10)}.json`;
    link.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="main-content">
      <div className="page-header">
        <h1 className="page-title">Audit report</h1>
        <p className="page-subtitle">Generated demo audit summary from the same readings shown on the dashboard.</p>
      </div>
      <Card title="Report overview" icon="📄">
        <p>Generated: {new Date(report.generated_at).toLocaleString()}</p>
        <p>Source: Demo readings</p>
        <p>Sample flags: {report.anomaly_count}</p>
        <button className="btn btn-primary" onClick={downloadReport}>Download JSON report</button>
      </Card>
      <Card title="Energy summary" icon="📊"><pre style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{JSON.stringify(report.summary, null, 2)}</pre></Card>
      <Card title="Report data" icon="ℹ️"><p>All figures in this report are generated demo values.</p></Card>
    </div>
  );
}
