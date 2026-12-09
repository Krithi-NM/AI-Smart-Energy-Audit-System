import { useState } from 'react';
import Card from '../components/Card';
import type { OptimizationResult, ScheduleItem } from '../api';

type Job = {
  appliance_id: string;
  power_w: number;
  duration_slots: number;
  current_start: number;
  earliest_start: number;
  latest_start: number;
  flexible: boolean;
};

function getScheduleCost(schedule: ScheduleItem[], tariffs: number[]): number {
  return schedule.reduce((cost, item) => {
    let itemCost = 0;
    for (let hour = 0; hour < item.duration_slots; hour++) {
      itemCost += (item.power_w / 1000) * tariffs[item.start_slot + hour];
    }
    return cost + itemCost;
  }, 0);
}

function getPeakPower(schedule: ScheduleItem[]): number {
  const hourlyLoads = Array.from({ length: 24 }, () => 0);
  for (const item of schedule) {
    for (let hour = 0; hour < item.duration_slots; hour++) {
      hourlyLoads[item.start_slot + hour] += item.power_w;
    }
  }
  return Math.max(...hourlyLoads);
}

function calculateOptimization(jobs: Job[], tariffs: number[]): OptimizationResult {
  const originalSchedule = jobs.map((job) => {
    const duration = Math.max(1, Math.min(24, Math.round(job.duration_slots)));
    const maxStart = 24 - duration;
    return {
      appliance_id: job.appliance_id,
      power_w: Math.max(0, job.power_w),
      duration_slots: duration,
      start_slot: Math.max(0, Math.min(maxStart, Math.round(job.current_start))),
    };
  });

  const optimizedSchedule = jobs.map((job, index) => {
    const original = originalSchedule[index];
    if (!job.flexible) return original;
    const maxStart = 24 - original.duration_slots;
    const earliest = Math.max(0, Math.min(maxStart, Math.round(job.earliest_start)));
    const latest = Math.max(earliest, Math.min(maxStart, Math.round(job.latest_start)));
    let bestStart = earliest;
    let bestCost = Number.POSITIVE_INFINITY;
    for (let start = earliest; start <= latest; start++) {
      const candidate = { ...original, start_slot: start };
      const cost = getScheduleCost([candidate], tariffs);
      if (cost < bestCost) {
        bestCost = cost;
        bestStart = start;
      }
    }
    return { ...original, start_slot: bestStart };
  });

  const costBefore = getScheduleCost(originalSchedule, tariffs);
  const costAfter = getScheduleCost(optimizedSchedule, tariffs);
  const estimatedSavings = Math.max(0, costBefore - costAfter);
  return {
    original_schedule: originalSchedule,
    optimized_schedule: optimizedSchedule,
    cost_before: costBefore,
    cost_after: costAfter,
    estimated_savings: estimatedSavings,
    savings_percent: costBefore ? (estimatedSavings / costBefore) * 100 : 0,
    peak_before_w: getPeakPower(originalSchedule),
    peak_after_w: getPeakPower(optimizedSchedule),
    objective: 'Minimize demo tariff cost within each appliance time window.',
    assumptions: 'Generated demo schedule and illustrative tariff inputs.',
  };
}

const initialJob: Job = {
  appliance_id: 'washing-machine',
  power_w: 500,
  duration_slots: 2,
  current_start: 18,
  earliest_start: 0,
  latest_start: 22,
  flexible: true,
};

export default function Optimization() {
  const [jobs, setJobs] = useState<Job[]>([{ ...initialJob }]);
  const [offPeakRate, setOffPeakRate] = useState(3.25);
  const [standardRate, setStandardRate] = useState(6);
  const [peakRate, setPeakRate] = useState(9.5);
  const tariffs = Array.from({ length: 24 }, (_, hour) =>
    hour < 6 ? offPeakRate : hour >= 17 && hour < 22 ? peakRate : standardRate,
  );
  const result = calculateOptimization(jobs, tariffs);

  const updateJob = (index: number, patch: Partial<Job>) => {
    setJobs((current) => current.map((job, i) => i === index ? { ...job, ...patch } : job));
  };

  return (
    <div className="main-content">
      <div className="page-header">
        <h1 className="page-title">Tariff-aware scheduling</h1>
        <p className="page-subtitle">Demo schedule and tariff comparison · updates as you edit the inputs</p>
      </div>

      <Card title="Flexible appliance jobs" icon="🗓️">
        <div style={{ display: 'grid', gap: 16 }}>
          {jobs.map((job, index) => (
            <div key={`${job.appliance_id}-${index}`} style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(130px, 1fr))', gap: 12, padding: 12, border: '1px solid var(--border-subtle)', borderRadius: 'var(--radius-sm)' }}>
              <label>Appliance ID<input className="form-input" value={job.appliance_id} onChange={(e) => updateJob(index, { appliance_id: e.target.value })} /></label>
              <label>Power (W)<input className="form-input" type="number" min="1" value={job.power_w} onChange={(e) => updateJob(index, { power_w: Number(e.target.value) })} /></label>
              <label>Duration (hours)<input className="form-input" type="number" min="1" max="24" value={job.duration_slots} onChange={(e) => updateJob(index, { duration_slots: Number(e.target.value) })} /></label>
              <label>Current start hour<input className="form-input" type="number" min="0" max="23" value={job.current_start} onChange={(e) => updateJob(index, { current_start: Number(e.target.value) })} /></label>
              <label>Earliest start hour<input className="form-input" type="number" min="0" max="23" value={job.earliest_start} onChange={(e) => updateJob(index, { earliest_start: Number(e.target.value) })} /></label>
              <label>Latest start hour<input className="form-input" type="number" min="0" max="23" value={job.latest_start} onChange={(e) => updateJob(index, { latest_start: Number(e.target.value) })} /></label>
              <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}><input type="checkbox" checked={job.flexible} onChange={(e) => updateJob(index, { flexible: e.target.checked })} />Flexible load</label>
              {jobs.length > 1 && <button className="btn btn-ghost" onClick={() => setJobs((current) => current.filter((_, i) => i !== index))}>Remove</button>}
            </div>
          ))}
          <button className="btn btn-secondary" disabled={jobs.length >= 20} onClick={() => setJobs((current) => [...current, { ...initialJob, appliance_id: `load-${current.length + 1}` }])}>Add appliance</button>
        </div>
      </Card>

      <Card title="Illustrative 24-hour tariff (₹ per kWh)" icon="💵">
        <p style={{ color: 'var(--text-secondary)' }}>Demo rates · off-peak: 00:00–05:59 · standard: 06:00–16:59 · peak: 17:00–21:59.</p>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 12 }}>
          <label>Off-peak rate (₹)<input className="form-input" type="number" min="0" step="0.01" value={offPeakRate} onChange={(e) => setOffPeakRate(Number(e.target.value))} /></label>
          <label>Standard rate (₹)<input className="form-input" type="number" min="0" step="0.01" value={standardRate} onChange={(e) => setStandardRate(Number(e.target.value))} /></label>
          <label>Peak rate (₹)<input className="form-input" type="number" min="0" step="0.01" value={peakRate} onChange={(e) => setPeakRate(Number(e.target.value))} /></label>
        </div>
      </Card>

      <div className="dashboard-grid">
          <Card title="Estimated cost before" icon="🧾"><div className="card-value">₹{result.cost_before.toFixed(2)}</div></Card>
          <Card title="Estimated cost after" icon="✅"><div className="card-value">₹{result.cost_after.toFixed(2)}</div></Card>
          <Card title="Estimated savings" icon="📉"><div className="card-value">₹{result.estimated_savings.toFixed(2)}<span className="card-unit">({result.savings_percent.toFixed(1)}%)</span></div></Card>
          <Card title="Peak demand" icon="⚡"><div className="card-value">{result.peak_before_w.toFixed(0)} → {result.peak_after_w.toFixed(0)}<span className="card-unit">W</span></div></Card>
          <Card title="Schedule comparison" icon="📋">
            {[
              { label: 'Original', schedule: result.original_schedule },
              { label: 'Recommended', schedule: result.optimized_schedule },
            ].map(({ label, schedule }) => (
              <div key={label} style={{ marginBottom: 16 }}>
                <strong>{label}</strong>
                {schedule.map((item) => (
                  <p key={`${label}-${item.appliance_id}`}>{item.appliance_id}: {item.start_slot}:00 for {item.duration_slots} hour(s)</p>
                ))}
              </div>
            ))}
            <p style={{ color: 'var(--text-muted)' }}>{result.assumptions} {result.objective}</p>
          </Card>
      </div>
    </div>
  );
}
