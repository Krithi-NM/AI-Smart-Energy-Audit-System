# Migration Plan and Audit

## Existing functionality retained

- FastAPI telemetry ingestion and SQLite persistence.
- Existing synthetic household generator.
- React dashboard, sidebar, charts and device status.
- Existing analytics, forecasting, optimization and report endpoints.

## Modified

- ESP32 firmware now generates deterministic synthetic process channels instead of implying physical measurements.
- Telemetry schema allows software experiment metadata and channel values but rejects voltage/current fabrication.
- README is replaced with software-simulation and research-scope language.
- Dashboard gains `/research` for scenario execution, method comparison and export.

## Added

- Reproducible synthetic scenario and fault-generation engine.
- Evaluation-only ground-truth separation.
- Explainable diagnostics and trust-aware adaptation gate.
- Threshold, cross-channel, naive-adaptive and trust-gate configurations.
- Confusion matrices and research metrics.
- Event-style per-sample results and CSV/JSON export.
- Firmware configuration GET/POST endpoints.

## Removed or not claimed

- No physical hardware sensor claims should be retained in operating documentation.
- The prototype does not use or install real energy meters, INA219, ACS712, Renesas hardware or an external sensor set.
- Existing ML energy-audit functionality remains as legacy functionality but is not evidence for the research conclusion.
