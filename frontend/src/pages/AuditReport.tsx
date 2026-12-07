import { useEffect, useState } from 'react';
import Card from '../components/Card';
import { fetchAuditReport } from '../api';

type Report = Awaited<ReturnType<typeof fetchAuditReport>>;

export default function AuditReport() {
  const [report, setReport] = useState<Report | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    fetchAuditReport()
      .then(setReport)
      .catch((e: unknown) => setError(e instanceof Error ? e.message : 'Audit report is unavailable.'));
  }, []);

  const downloadReport = () => {
    if (!report) return;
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
        <p className="page-subtitle">Summary, data-source labels, anomaly count, and known limitations.</p>
      </div>
      {error && <Card title="Report unavailable" icon="⚠️"><p role="alert">{error}</p></Card>}
      {report && <>
        <Card title="Report overview" icon="📄">
          <p>Generated: {new Date(report.generated_at).toLocaleString()}</p>
          <p>Sources: {report.source.length ? report.source.join(', ') : 'No readings'}</p>
          <p>Statistically flagged readings: {report.anomaly_count}</p>
          <button className="btn btn-primary" onClick={downloadReport}>Download JSON report</button>
        </Card>
        <Card title="Energy summary" icon="📊"><pre style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{JSON.stringify(report.summary, null, 2)}</pre></Card>
        <Card title="Limitations" icon="ℹ️"><ul>{report.limitations.map((item) => <li key={item}>{item}</li>)}</ul></Card>
      </>}
    </div>
  );
}
