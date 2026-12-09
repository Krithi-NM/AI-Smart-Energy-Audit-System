import Card from '../components/Card';
import { demoApplianceProfiles } from '../demoData';

export default function Appliances() {
  return (
    <div className="main-content">
      <div className="page-header">
        <h1 className="page-title">Appliance profiles</h1>
        <p className="page-subtitle">Generated demo profiles based on the shared sample readings.</p>
      </div>
      <Card title={`${demoApplianceProfiles.length} appliance profiles`} icon="🔌">
        <div className="table-container"><table className="data-table">
          <thead><tr><th>Appliance</th><th>Category</th><th>Avg power</th><th>Peak</th><th>Energy</th><th>Standby proxy</th><th>Cluster</th><th>Source</th></tr></thead>
          <tbody>{demoApplianceProfiles.map((item) => (
            <tr key={item.appliance_id}>
              <td>{item.appliance_id}</td>
              <td>{item.category}</td>
              <td>{item.average_power_w.toFixed(1)} W</td>
              <td>{item.peak_power_w.toFixed(1)} W</td>
              <td>{item.estimated_energy_kwh.toFixed(3)} kWh</td>
              <td>{item.standby_estimate_w.toFixed(1)} W</td>
              <td>{item.cluster ?? 0}</td>
              <td>Demo</td>
            </tr>
          ))}</tbody>
        </table></div>
      </Card>
    </div>
  );
}
