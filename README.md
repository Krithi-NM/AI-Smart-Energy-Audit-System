# AI Smart Energy Audit System

This repository is a locally operated energy-audit and sensor-trust research prototype. It uses the existing FastAPI/React application and supports ESP32 DevKit V1 synthetic telemetry and acknowledged control over Wi-Fi, with USB serial retained as an optional transport.

> **ESP32 Wi-Fi and USB firmware report synthetic appliance power and energy, not physical measurements.** There is no current or voltage sensor. No physical sensor fault is induced. The UI and database distinguish firmware-generated data, other simulations, and injected software tests.

## Why anomaly attribution matters

An anomaly is evidence that data differs from expectation, but it does not prove that the underlying process changed or that a sensor channel was corrupted. During an adaptation period, continuously learned baselines can absorb corrupted readings. This prototype therefore separates:

- the underlying simulated process;
- healthy simulated measurements;
- faulty simulated measurements;
- diagnostic inputs;
- evaluation-only ground truth.

Ground-truth labels are never passed to the diagnostic classifier.

## Architecture

```mermaid
graph LR
    UI[Existing React dashboard] -->|HTTP commands and WebSocket events| API[FastAPI backend]
    API -->|HTTP command queue and acknowledgement| ESP32[ESP32 DevKit V1 over Wi-Fi]
    ESP32 -->|synthetic appliance telemetry| API
    API -->|Optional PySerial newline-delimited JSON| ESP32
    API -->|validated readings and separate test records| Store[(SQLite)]
    API -->|cost analysis, anomaly detection, forecasting, recommendations| UI
```

## Hardware restrictions

USB integration requires:

- one ESP32 DevKit V1;
- one laptop/PC;
- a USB data cable.

The firmware uses GPIO 2 for the onboard LED by default; change `LED_PIN` in the sketch if your board uses another pin. Its fan power and energy values are explicitly synthetic. The serial protocol is newline-delimited JSON at 115200 baud. PySerial stays in FastAPI; the browser never opens a COM port.

## Install and start (Windows PowerShell)

```powershell
cd .\backend
..\..\.venv\Scripts\python.exe -m pip install -r requirements.txt
..\..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

If you do not have the repository-level `.venv`, replace the executable with your Python environment's `python.exe`. PySerial is declared in `backend/requirements.txt`. API documentation is at `http://127.0.0.1:8000/docs`.

In a second terminal:

```powershell
cd .\frontend
npm install
npm run dev -- --host 127.0.0.1
```

Open `http://127.0.0.1:5173`. The dashboard includes the audit results, Wi-Fi device status and acknowledged communication demo, plus optional USB serial controls. The Alerts page includes baseline training and isolated anomaly tests. Allow the backend through the laptop firewall on the trusted private Wi-Fi network; use the laptop's LAN IPv4 address in the firmware, not `127.0.0.1`.

## Upload the ESP32 firmware

1. Install the Arduino IDE ESP32 board support and select **ESP32 Dev Module** (or the matching DevKit V1 board).
2. Install the **ArduinoJson** library using Arduino IDE Library Manager.
3. Open `iot/hardware/energy-monitor/energy-monitor.ino`.
4. Set `WIFI_SSID`, `WIFI_PASSWORD`, and `BACKEND_BASE_URL` to your Wi-Fi credentials and laptop's private LAN IPv4 address (for example `http://192.168.1.10:8000`). The laptop and ESP32 must be on the same reachable network.
5. If needed, change `LED_PIN` (default GPIO 2), then select the board's USB COM port and upload the sketch.

The firmware:

- sends synthetic fan, refrigerator, and lighting readings to `POST /api/iot/telemetry`; these enter the same readings database and existing analysis pipeline as other data;
- polls `GET /api/iot/{device_id}/commands/next` and posts execution results to `/api/iot/{device_id}/commands/ack`;
- supports `BLINK`, `LED_ON`, `LED_OFF`, `SYSTEM_STATUS`, `START_MONITORING`, `STOP_MONITORING`, and `REQUEST_TELEMETRY`;
- retries an unacknowledged command and caches its last acknowledgement to avoid repeating an already-executed action;
- reports firmware version, uptime, Wi-Fi RSSI, and sequence numbers. The backend assigns a timestamp when firmware has no synchronized clock.

The onboard LED is a communication demonstration only. Energy cost, anomaly review, forecasting, and recommendations operate on the appliance readings in the software; the board does not perform the audit or measure electrical signals. The estimated cost uses the application's default tariff assumption unless a different tariff is supplied in the analysis tools.

## Connect and exercise the hardware

1. Start the backend bound to `0.0.0.0` and the frontend on the laptop.
2. Flash the firmware with the correct Wi-Fi credentials and laptop LAN address. The board sends appliance readings every ten seconds; the dashboard shows device response and ingested audit data.
3. Use **Blink LED · communication demo** to send a Wi-Fi command. The UI reports success only after the device executes it and its acknowledgement reaches the backend. A timeout or failed request is shown as no response.
4. The optional USB serial section remains available for COM-port connection and its existing controls. The firmware supports serial commands and reports synthetic serial telemetry as before.

The backend must be reachable from the ESP32 over the local network. The only physical output controlled by this sketch is the onboard LED; all appliance energy readings remain synthetic.

## Train Isolation Forest and run software tests

1. Generate normal baseline rows from the Dashboard's synthetic demo-data action, or collect enough ESP32 Wi-Fi/USB telemetry while its normal synthetic firmware is running. The model requires at least 30 normal, non-injected rows.
2. Open **Alerts** and click **Train from normal readings**. Rows already labelled anomalous and all `injected_test` rows are excluded. The fitted Isolation Forest and normal operating-hour schedule are saved at `backend/model_artifacts/isolation_forest.joblib` (override with `ANOMALY_MODEL_PATH`).
3. Click **Run injected anomaly tests**. Four controlled software scenarios are run: sudden power spike, sustained increase, unexpected consumption during an OFF schedule, and historical deviation. The endpoint returns precision, recall, F1, and a confusion matrix.
4. The test records are stored in the separate `anomaly_test_observations` table and tagged `injected_test`; they are not inserted into ESP32 telemetry or used as normal training rows. Live firmware readings are scored against the saved normal model and flagged anomalies are persisted for the Alerts page.

The classifier's anomaly score is a statistical review signal, not proof of an appliance fault. Operating schedules are inferred from the baseline data.

## Existing sensor-trust research

Use the dashboard or:

```text
POST /api/research/run
{
  "scenario": "combined",
  "seed": 42,
  "samples": 300,
  "noise": 1.0,
  "fault_type": "bias",
  "fault_onset": 120,
  "fault_duration": 100,
  "fault_magnitude": 20,
  "process_change_onset": 180,
  "process_change_magnitude": 25,
  "methods": ["threshold", "cross_channel", "naive_adaptive", "trust_gate"]
}
```

Configurations are evaluated on the same generated samples. Export with:

- `GET /api/research/exports/{experiment_id}?format=csv`
- `GET /api/research/exports/{experiment_id}?format=json`

## Diagnostic and adaptation behavior

The lightweight, explainable policy uses window mean, variance, rate of change, flatline duration, missing/stale state, inter-channel residual, prediction error and persistence. It reports:

- `NORMAL`
- `LIKELY_PROCESS_CHANGE`
- `LIKELY_SENSOR_FAULT`
- `UNCERTAIN`

The trust-aware gate freezes affected-channel baseline updates for suspected faults or abstention. Releasing the gate resumes EWMA learning only after the relevant signal returns to a trusted state; the implementation is deliberately simple and does not reset the baseline abruptly.

## Comparable configurations

1. Fixed-threshold/basic quality checks.
2. Cross-channel consistency.
3. Naive continuously adaptive EWMA baseline.
4. Trust-aware EWMA baseline with adaptation gating.

## Metrics

The backend reports accuracy, per-class precision/recall/F1, confusion matrices, detection latency, uncertainty rate, incorrect confident diagnosis rate and gate activation count/duration. Add repeated seeds to characterize stability; no target result is presented as an achieved result.

## Limitations and physical verification

- Synthetic data is not a measurement of appliance electricity, and its values cannot validate energy accuracy.
- Wi-Fi reachability, command/acknowledgement logic, reconnection behavior, LED polarity, and telemetry need to be verified on the user's actual ESP32 and network. This repository change has not been physically tested on hardware.
- It does not establish physical fault ageing, safety-critical reliability, industrial certification or NAMUR NE 107 compliance.
- It does not demonstrate universal distinction between process changes and sensor faults.
- Results only support claims under the stated synthetic assumptions.

## Repository migration

See `docs/MIGRATION_PLAN.md` for retained, modified and removed functionality.
