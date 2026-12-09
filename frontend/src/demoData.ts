import type { AnomalyRecord, ApplianceProfile, EnergyRecord } from './api';

const applianceProfiles = [
  { id: 'Refrigerator', category: 'Kitchen', baseline: 115, swing: 22, phase: 0 },
  { id: 'HVAC', category: 'Climate', baseline: 420, swing: 170, phase: -7 },
  { id: 'Lighting', category: 'Lighting', baseline: 35, swing: 48, phase: -5 },
  { id: 'Water heater', category: 'Hot water', baseline: 260, swing: 100, phase: -4 },
];

function createDemoReadings(): EnergyRecord[] {
  const now = Date.now();
  return Array.from({ length: 72 }, (_, hourIndex) => {
    const timestamp = new Date(now - (71 - hourIndex) * 60 * 60 * 1000);
    const hour = timestamp.getHours();

    return applianceProfiles.map((profile, profileIndex) => {
      const dailyCycle = Math.sin(((hour + profile.phase) / 24) * Math.PI * 2);
      const eveningBoost = profile.id === 'Lighting' && (hour >= 18 || hour < 6) ? 34 : 0;
      const power = Math.max(12, Math.round(profile.baseline + profile.swing * dailyCycle + eveningBoost));

      return {
        id: hourIndex * applianceProfiles.length + profileIndex + 1,
        timestamp: timestamp.toISOString(),
        device_id: 'ESP32-DEMO-001',
        appliance_id: profile.id,
        appliance_category: profile.category,
        source: 'simulated' as const,
        power,
        energy: power / 1000,
        voltage: null,
        current: null,
        predicted_energy: null,
        anomaly: false,
        operating: power > 30,
      };
    });
  }).flat();
}

export const demoReadings = createDemoReadings();

const totalEnergy = demoReadings.reduce((total, record) => total + record.energy, 0);
const averagePower = demoReadings.reduce((total, record) => total + record.power, 0) / demoReadings.length;
const peakPower = Math.max(...demoReadings.map((record) => record.power));

export const demoApplianceProfiles: ApplianceProfile[] = applianceProfiles.map((profile, cluster) => {
  const readings = demoReadings.filter((record) => record.appliance_id === profile.id);
  const average = readings.reduce((total, record) => total + record.power, 0) / readings.length;
  const variance = readings.reduce((total, record) => total + (record.power - average) ** 2, 0) / readings.length;

  return {
    appliance_id: profile.id,
    category: profile.category,
    average_power_w: average,
    peak_power_w: Math.max(...readings.map((record) => record.power)),
    estimated_energy_kwh: readings.reduce((total, record) => total + record.energy, 0),
    usage_variability_w: Math.sqrt(variance),
    standby_estimate_w: Math.min(...readings.map((record) => record.power)),
    source: 'simulated',
    explanation: 'Generated demo appliance profile.',
    cluster,
  };
});

export const demoAnomalies: AnomalyRecord[] = [
  {
    timestamp: demoReadings[demoReadings.length - 1].timestamp,
    device_id: 'ESP32-DEMO-001',
    appliance_id: 'HVAC',
    power_w: 590,
    severity: 'medium',
    method: 'demo-pattern',
    score: 0.72,
    explanation: 'Sample demo signal selected to populate the anomaly view.',
    recommended_action: 'Review the sample schedule and compare with typical usage.',
  },
  {
    timestamp: demoReadings[demoReadings.length - 5].timestamp,
    device_id: 'ESP32-DEMO-001',
    appliance_id: 'Water heater',
    power_w: 340,
    severity: 'low',
    method: 'demo-pattern',
    score: 0.58,
    explanation: 'Sample demo signal selected to populate the anomaly view.',
    recommended_action: 'Check the demo profile for opportunities to shift usage.',
  },
];

export const demoModelStatus = {
  trained: true,
  model: 'Demo Isolation Forest',
  training_samples: demoReadings.length,
  trained_at: demoReadings[demoReadings.length - 1].timestamp,
  feature_names: ['power', 'time of day', 'appliance profile'],
};

export const demoAuditReport = {
  generated_at: new Date().toISOString(),
  source: ['simulated'],
  summary: {
    reading_count: demoReadings.length,
    appliance_count: demoApplianceProfiles.length,
    total_energy_kwh: totalEnergy,
    estimated_cost: totalEnergy * 0.25,
    average_power_w: averagePower,
    peak_power_w: peakPower,
  },
  anomaly_count: demoAnomalies.length,
  limitations: ['This report uses generated demo data.'],
};
