import { useState } from 'react';
import Card from '../components/Card';
import { runOptimization, type OptimizationResult } from '../api';

type Job = {
  appliance_id: string;
  power_w: number;
  duration_slots: number;
  earliest_start: number;
  latest_start: number;
  flexible: boolean;
};

const initialJob: Job = {
  appliance_id: 'washing-machine',
  power_w: 500,
  duration_slots: 2,
  earliest_start: 9,
  latest_start: 18,
  flexible: true,
};

export default function Optimization() {
  const [jobs, setJobs] = useState<Job[]>([{ ...initialJob }]);
  const [offPeakRate, setOffPeakRate] = useState(0.12);
  const [standardRate, setStandardRate] = useState(0.24);
  const [peakRate, setPeakRate] = useState(0.42);
  const [result, setResult] = useState<OptimizationResult | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const updateJob = (index: number, patch: Partial<Job>) => {
    setJobs((current) => current.map((job, i) => i === index ? { ...job, ...patch } : job));
  };

  const optimize = async () => {
    setLoading(true);
    setError('');
    try {
      const tariffs = Array.from({ length: 24 }, (_, hour) =>
        hour < 6 ? offPeakRate : hour >= 17 && hour < 22 ? peakRate : standardRate,
      );
      setResult(await runOptimization({ jobs, tariffs, slot_minutes: 60, peak_penalty_per_kw: 0.01 }));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Optimization failed.');
      setResult(null);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="main-content">
      <div className="page-header">
        <h1 className="page-title">Tariff-aware scheduling</h1>
        <p className="page-subtitle">A schedule recommendation from user-provided load and tariff assumptions. It never switches appliances.</p>
      </div>

      <Card title="Flexible appliance jobs" icon="🗓️">
        <div style={{ display: 'grid', gap: 16 }}>
          {jobs.map((job, index) => (
            <div key={`${job.appliance_id}-${index}`} style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(130px, 1fr))', gap: 12, padding: 12, border: '1px solid var(--border-subtle)', borderRadius: 'var(--radius-sm)' }}>
              <label>Appliance ID<input className="form-input" value={job.appliance_id} onChange={(e) => updateJob(index, { appliance_id: e.target.value })} /></label>
              <label>Power (W)<input className="form-input" type="number" min="1" value={job.power_w} onChange={(e) => updateJob(index, { power_w: Number(e.target.value) })} /></label>
              <label>Duration (hours)<input className="form-input" type="number" min="1" max="24" value={job.duration_slots} onChange={(e) => updateJob(index, { duration_slots: Number(e.target.value) })} /></label>
              <label>Earliest start hour<input className="form-input" type="number" min="0" max="23" value={job.earliest_start} onChange={(e) => updateJob(index, { earliest_start: Number(e.target.value) })} /></label>
              <label>Latest start hour<input className="form-input" type="number" min="0" max="23" value={job.latest_start} onChange={(e) => updateJob(index, { latest_start: Number(e.target.value) })} /></label>
              <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}><input type="checkbox" checked={job.flexible} onChange={(e) => updateJob(index, { flexible: e.target.checked })} />Flexible load</label>
              {jobs.length > 1 && <button className="btn btn-ghost" onClick={() => setJobs((current) => current.filter((_, i) => i !== index))}>Remove</button>}
            </div>
          ))}
          <button className="btn btn-secondary" disabled={jobs.length >= 20} onClick={() => setJobs((current) => [...current, { ...initialJob, appliance_id: `load-${current.length + 1}` }])}>Add appliance</button>
        </div>
      </Card>

      <Card title="Illustrative 24-hour tariff (currency units per kWh)" icon="💵">
        <p style={{ color: 'var(--text-secondary)' }}>Off-peak: 00:00–05:59 · standard: 06:00–16:59 · peak: 17:00–21:59 and 22:00–23:59 uses the standard rate.</p>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 12 }}>
          <label>Off-peak rate<input className="form-input" type="number" min="0" step="0.01" value={offPeakRate} onChange={(e) => setOffPeakRate(Number(e.target.value))} /></label>
          <label>Standard rate<input className="form-input" type="number" min="0" step="0.01" value={standardRate} onChange={(e) => setStandardRate(Number(e.target.value))} /></label>
          <label>Peak rate<input className="form-input" type="number" min="0" step="0.01" value={peakRate} onChange={(e) => setPeakRate(Number(e.target.value))} /></label>
        </div>
        <button className="btn btn-primary" style={{ marginTop: 16 }} disabled={loading || jobs.length === 0} onClick={optimize}>{loading ? 'Optimizing…' : 'Compare schedules'}</button>
        {error && <p role="alert" style={{ color: 'var(--status-critical)' }}>{error}</p>}
      </Card>

      {result && (
        <div className="dashboard-grid">
          <Card title="Estimated cost before" icon="🧾"><div className="card-value">{result.cost_before.toFixed(3)}</div></Card>
          <Card title="Estimated cost after" icon="✅"><div className="card-value">{result.cost_after.toFixed(3)}</div></Card>
          <Card title="Estimated savings" icon="📉"><div className="card-value">{result.estimated_savings.toFixed(3)}<span className="card-unit">({result.savings_percent.toFixed(1)}%)</span></div></Card>
          <Card title="Peak demand" icon="⚡"><div className="card-value">{result.peak_before_w.toFixed(0)} → {result.peak_after_w.toFixed(0)}<span className="card-unit">W</span></div></Card>
          <Card title="Schedule comparison" icon="📋">
            {[['Original', result.original_schedule], ['Recommended', result.optimized_schedule]].map(([label, schedule]) => (
              <div key={label as string} style={{ marginBottom: 16 }}>
                <strong>{label as string}</strong>
                {(schedule as OptimizationResult['optimized_schedule']).map((item) => (
                  <p key={`${label}-${item.appliance_id}`}>{item.appliance_id}: {item.start_slot}:00 for {item.duration_slots} hour(s)</p>
                ))}
              </div>
            ))}
            <p style={{ color: 'var(--text-muted)' }}>{result.assumptions} {result.objective}</p>
          </Card>
        </div>
      )}
    </div>
  );
}
