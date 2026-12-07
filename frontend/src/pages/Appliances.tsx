import { useEffect, useState } from 'react';
import Card from '../components/Card';
import { fetchApplianceProfiles, type ApplianceProfile } from '../api';

export default function Appliances() {
  const [profiles, setProfiles] = useState<ApplianceProfile[]>([]);
  const [error, setError] = useState('');

  useEffect(() => {
    fetchApplianceProfiles()
      .then(setProfiles)
      .catch((e: unknown) => setError(e instanceof Error ? e.message : 'Appliance profiles are unavailable.'));
  }, []);

  return (
    <div className="main-content">
      <div className="page-header">
        <h1 className="page-title">Appliance profiles</h1>
        <p className="page-subtitle">Observed synthetic or firmware-generated power profiles; standby is a low-percentile proxy, not a measured appliance state.</p>
      </div>
      {error && <Card title="Could not load profiles" icon="⚠️"><p role="alert">{error}</p></Card>}
      <Card title={`${profiles.length} appliance profiles`} icon="🔌">
        {profiles.length ? <div className="table-container"><table className="data-table">
          <thead><tr><th>Appliance</th><th>Category</th><th>Avg power</th><th>Peak</th><th>Energy</th><th>Standby proxy</th><th>Cluster</th><th>Source</th></tr></thead>
          <tbody>{profiles.map((item) => (
            <tr key={item.appliance_id}>
              <td>{item.appliance_id}</td><td>{item.category}</td><td>{item.average_power_w.toFixed(1)} W</td>
              <td>{item.peak_power_w.toFixed(1)} W</td><td>{item.estimated_energy_kwh.toFixed(4)} kWh</td>
              <td>{item.standby_estimate_w.toFixed(1)} W</td><td>{item.cluster ?? '—'}</td><td>{item.source}</td>
            </tr>
          ))}</tbody>
        </table></div> : <p>No profiles yet. Generate synthetic data from the dashboard to populate this view.</p>}
      </Card>
    </div>
  );
}
