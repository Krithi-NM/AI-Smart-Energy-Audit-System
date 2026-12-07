const API_BASE = (import.meta.env.VITE_API_BASE_URL || '/api').replace(/\/$/, '');

export type DataSource = 'simulated' | 'esp32_firmware_generated' | 'esp32_usb_serial' | 'injected_test';

export interface EnergyRecord {
  id: number;
  timestamp: string;
  device_id: string;
  appliance_id: string;
  appliance_category: string;
  source: DataSource;
  power: number;
  energy: number;
  voltage: null;
  current: null;
  predicted_energy: number | null;
  anomaly: boolean;
  operating: boolean;
}

export interface SystemStatus {
  backend: 'online' | 'offline';
  database: 'connected' | 'unknown';
  esp32: 'online' | 'offline';
  serial: HardwareStatus;
  ml_model: 'available' | 'untrained';
  data_sources: DataSource[];
}

export interface HardwarePort {
  device: string;
  description: string;
  hardware_id: string;
}

export interface HardwareStatus {
  status: 'connected' | 'disconnected' | 'connecting' | 'reconnecting';
  connected: boolean;
  port: string | null;
  baud_rate: number;
  last_error: string | null;
  last_message: Record<string, unknown> | null;
}

export interface HardwareAck {
  type: 'ack';
  request_id: string;
  status: 'success' | 'error';
  led: 'ON' | 'OFF';
  fan: 'ON' | 'OFF';
  monitoring: boolean;
  voltage_v?: number;
  voltage_accepted?: boolean;
  detail?: string;
}

export type HardwareAction =
  | 'LED_ON'
  | 'LED_OFF'
  | 'BLINK'
  | 'SYSTEM_STATUS'
  | 'START_MONITORING'
  | 'STOP_MONITORING'
  | 'REQUEST_TELEMETRY';

export interface AnomalyTestResult {
  test_run_id: string;
  data_source: 'injected_test';
  scenario_count: number;
  observation_count: number;
  metrics: {
    precision: number;
    recall: number;
    f1: number;
    confusion_matrix: {
      actual_normal: { predicted_normal: number; predicted_anomaly: number };
      actual_anomaly: { predicted_normal: number; predicted_anomaly: number };
    };
  };
  observations: Array<{
    scenario: string;
    data_source: 'injected_test';
    ground_truth: boolean;
    prediction: 'NORMAL' | 'ANOMALY';
    power_w: number;
    score: number;
  }>;
}

export interface DeviceRecord {
  device_id: string;
  source: DataSource;
  last_seen: string | null;
  status: string;
  uptime_seconds: number | null;
  wifi_rssi_dbm: number | null;
  firmware_version: string | null;
}

export interface ForecastResult {
  model_version: string;
  split: { method: string; train_samples: number; test_samples: number };
  metrics: Record<string, { mae_w: number; rmse_w: number; mape_percent_nonzero: number | null }>;
  feature_importance: Record<string, number>;
  next_interval_power_w: number;
  explanation: string;
}

export interface AnomalyRecord {
  timestamp: string;
  device_id: string | null;
  appliance_id: string | null;
  power_w: number;
  severity: string;
  method: string;
  score: number;
  explanation: string;
  recommended_action: string;
}

export interface AnomalyResult {
  anomalies: AnomalyRecord[];
  evaluation: { precision: number; recall: number; f1: number; false_positive_rate: number } | null;
}

export interface ApplianceProfile {
  appliance_id: string;
  category: string;
  average_power_w: number;
  peak_power_w: number;
  estimated_energy_kwh: number;
  usage_variability_w: number;
  standby_estimate_w: number;
  source: DataSource | 'unknown';
  explanation: string;
  cluster?: number;
}

export interface ScheduleItem {
  appliance_id: string;
  start_slot: number;
  duration_slots: number;
  power_w: number;
}

export interface OptimizationResult {
  original_schedule: ScheduleItem[];
  optimized_schedule: ScheduleItem[];
  cost_before: number;
  cost_after: number;
  estimated_savings: number;
  savings_percent: number;
  peak_before_w: number;
  peak_after_w: number;
  objective: string;
  assumptions: string;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...init?.headers },
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail = body && typeof body.detail === 'string' ? body.detail : response.statusText;
    throw new Error(`API ${response.status}: ${detail}`);
  }
  return response.json() as Promise<T>;
}

export async function fetchEnergyData(): Promise<EnergyRecord[]> {
  const limitCount = Number.parseInt(localStorage.getItem('setting_dataPoints') || '500', 10);
  const rows = await request<Array<Record<string, unknown>>>(`/readings?limit=${limitCount}`);
  return rows.map((row) => ({
    id: Number(row.id),
    timestamp: String(row.timestamp),
    device_id: String(row.device_id),
    appliance_id: String(row.appliance_id),
    appliance_category: String(row.appliance_category),
    source: row.source as DataSource,
    power: Number(row.power_w),
    energy: Number(row.energy_kwh ?? 0),
    voltage: null,
    current: null,
    predicted_energy: null,
    anomaly: Boolean(row.is_anomaly),
    operating: Boolean(row.operating),
  }));
}

export async function fetchDevices(): Promise<DeviceRecord[]> {
  return request<DeviceRecord[]>('/devices');
}

export async function fetchStatus(): Promise<SystemStatus> {
  const [health, devices, serial, model] = await Promise.all([
    request<{ status: string; database: string; data_sources: DataSource[] }>('/health'),
    fetchDevices(),
    fetchHardwareStatus(),
    fetchMLStatus(),
  ]);
  const recentEsp32 = devices.some(
    (device) =>
      (device.source === 'esp32_firmware_generated' || device.source === 'esp32_usb_serial') &&
      device.last_seen !== null &&
      Date.now() - new Date(device.last_seen).getTime() < 120_000,
  );
  return {
    backend: health.status === 'ok' ? 'online' : 'offline',
    ml_model: model.trained ? 'available' : 'untrained',
    database: health.database === 'connected' ? 'connected' : 'unknown',
    esp32: serial.connected || recentEsp32 ? 'online' : 'offline',
    serial,
    data_sources: health.data_sources,
  };
}

export async function fetchHardwarePorts(): Promise<HardwarePort[]> {
  return request<HardwarePort[]>('/hardware/ports');
}

export async function fetchHardwareStatus(): Promise<HardwareStatus> {
  return request<HardwareStatus>('/hardware/status');
}

export async function connectHardware(port: string | null): Promise<HardwareStatus> {
  return request<HardwareStatus>('/hardware/connect', {
    method: 'POST',
    body: JSON.stringify({ port }),
  });
}

export async function disconnectHardware(): Promise<HardwareStatus> {
  return request<HardwareStatus>('/hardware/disconnect', { method: 'POST' });
}

export async function sendHardwareCommand(action: HardwareAction): Promise<HardwareAck> {
  return request<HardwareAck>('/hardware/commands', {
    method: 'POST',
    body: JSON.stringify({ action }),
  });
}

export async function sendWifiCommand(
  deviceId: string,
  action: HardwareAction,
): Promise<HardwareAck> {
  return request<HardwareAck>(`/iot/${encodeURIComponent(deviceId)}/commands`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  });
}

export async function sendWifiVoltageCheck(
  deviceId: string,
  voltageV: number,
): Promise<HardwareAck> {
  return request<HardwareAck>(`/iot/${encodeURIComponent(deviceId)}/voltage-check`, {
    method: 'POST',
    body: JSON.stringify({ voltage_v: voltageV }),
  });
}

export async function fetchDevice(deviceId: string): Promise<DeviceRecord> {
  return request<DeviceRecord>(`/devices/${encodeURIComponent(deviceId)}`);
}

export async function fetchMLStatus(): Promise<{
  trained: boolean;
  model: string;
  training_samples: number;
  trained_at: string | null;
  feature_names: string[];
}> {
  return request('/ml/status');
}

export async function trainAnomalyModel(): Promise<Awaited<ReturnType<typeof fetchMLStatus>>> {
  return request('/ml/train', { method: 'POST' });
}

export async function runAnomalyTests(
  samplesPerScenario = 8,
): Promise<AnomalyTestResult> {
  return request('/anomaly-tests/run', {
    method: 'POST',
    body: JSON.stringify({ samples_per_scenario: samplesPerScenario }),
  });
}

export async function fetchLatestAnomalyTest(): Promise<AnomalyTestResult | null> {
  return request('/anomaly-tests/latest');
}

export function hardwareWebSocketUrl(): string {
  const url = new URL(API_BASE, window.location.href);
  url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:';
  url.pathname = `${url.pathname.replace(/\/$/, '')}/ws/hardware`;
  return url.toString();
}

export async function fetchAnomalies(): Promise<AnomalyResult> {
  return request<AnomalyResult>('/anomalies');
}

export async function fetchForecast(): Promise<ForecastResult> {
  return request<ForecastResult>('/forecast');
}

export async function runSimulation(
  options: { days?: number; interval_minutes?: number; household_count?: number; seed?: number } = {},
): Promise<{ inserted: number; skipped_existing: number; readings_generated: number; source: DataSource; seed: number }> {
  return request('/simulate', { method: 'POST', body: JSON.stringify(options) });
}

export async function runOptimization(body: {
  jobs: Array<{
    appliance_id: string;
    power_w: number;
    duration_slots: number;
    earliest_start: number;
    latest_start: number;
    flexible: boolean;
  }>;
  tariffs: number[];
  slot_minutes?: number;
  peak_penalty_per_kw?: number;
}): Promise<OptimizationResult> {
  return request<OptimizationResult>('/optimization/run', { method: 'POST', body: JSON.stringify(body) });
}

export async function fetchApplianceProfiles(): Promise<ApplianceProfile[]> {
  return request<ApplianceProfile[]>('/appliances');
}

export async function fetchAuditReport(): Promise<{
  generated_at: string;
  source: DataSource[];
  summary: Record<string, unknown>;
  anomaly_count: number;
  limitations: string[];
}> {
  return request('/audit-report');
}

export interface ResearchExperiment {
  experiment_id: string;
  method: string;
  sample_count: number;
  metrics: {
    accuracy: number;
    confusion_matrix: Record<string, Record<string, number>>;
    per_class: Record<string, { precision: number; recall: number; f1: number }>;
    detection_latency_samples: number | null;
    uncertainty_rate: number;
    incorrect_confident_diagnosis_rate: number;
  };
  adaptation: {
    gate_activation_count: number;
    gate_duration_samples: number;
  };
  results: Array<Record<string, unknown>>;
}

export interface ResearchResult {
  generated_at: string;
  configuration: Record<string, unknown>;
  experiments: ResearchExperiment[];
  honesty: string;
}

export async function runResearchExperiment(body: Record<string, unknown>): Promise<ResearchResult> {
  return request('/research/run', { method: 'POST', body: JSON.stringify(body) });
}

export async function fetchResearchScenarios(): Promise<{
  scenarios: Array<{ id: string; fault_type: string; description: string }>;
  methods: string[];
  classification_labels: string[];
}> {
  return request('/research/scenarios');
}
