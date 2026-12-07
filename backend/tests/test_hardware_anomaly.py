from datetime import datetime, timezone
import json
import queue

import pandas as pd

from app import anomaly_pipeline
from app import serial_service
from app.main import app
from app.synthetic import generate_dataset


def test_hardware_api_requires_connected_esp32(client):
    status = client.get("/api/hardware/status")
    assert status.status_code == 200
    assert status.json()["connected"] is False
    assert client.post("/api/hardware/commands", json={"action": "LED_ON"}).status_code == 409


def test_serial_telemetry_is_labeled_and_persisted(client):
    manager = app.state.serial_manager
    payload = {
        "type": "telemetry",
        "device_id": "ESP32-USB-001",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "led_state": "ON",
        "fan_state": "ON",
        "power_w": 6.1,
        "energy_kwh": 0.000001,
        "operating": True,
        "data_source": "synthetic",
        "firmware_version": "1.0.0-usb",
        "uptime_seconds": 10,
        "sequence_number": 1,
    }

    record = manager._on_telemetry(payload)
    assert record["source"] == "esp32_usb_serial"
    assert record["voltage_v"] is None
    assert record["current_a"] is None
    assert record["data_source"] == "synthetic"
    readings = client.get("/api/readings?source=esp32_usb_serial").json()
    assert len(readings) == 1
    assert readings[0]["power_w"] == 6.1


def test_training_excludes_injected_data_and_injected_tests_are_separate(tmp_path, monkeypatch):
    monkeypatch.setenv("ANOMALY_MODEL_PATH", str(tmp_path / "model.joblib"))
    readings = generate_dataset(days=2, interval_minutes=60, household_count=1, seed=35)
    baseline = pd.DataFrame(readings.to_dict(orient="records"))
    baseline["source"] = "simulated"
    baseline.loc[baseline.index[-1], "source"] = "injected_test"

    trained = anomaly_pipeline.train_normal_baseline(baseline)
    assert trained["trained"] is True
    assert trained["training_samples"] >= anomaly_pipeline.MIN_TRAINING_SAMPLES
    assert trained["baseline_source_counts"].get("injected_test", 0) == 0

    result = anomaly_pipeline.run_injected_tests(baseline, samples_per_scenario=2)
    assert result["data_source"] == "injected_test"
    assert result["scenario_count"] == 4
    assert result["observation_count"] == 16
    assert {row["data_source"] for row in result["observations"]} == {"injected_test"}
    assert set(result["metrics"]) >= {"precision", "recall", "f1", "confusion_matrix"}
    off_schedule = [
        row for row in result["observations"]
        if row["scenario"] == "unexpected_off_schedule" and row["ground_truth"]
    ]
    assert off_schedule
    assert all(row["features"]["expected_operating_schedule"] == 0 for row in off_schedule)


def test_anomaly_test_api_persists_results_separately(client, tmp_path, monkeypatch):
    monkeypatch.setenv("ANOMALY_MODEL_PATH", str(tmp_path / "model.joblib"))
    simulated = client.post("/api/simulate", json={
        "days": 1,
        "interval_minutes": 60,
        "household_count": 1,
        "seed": 71,
    })
    assert simulated.status_code == 201
    assert client.post("/api/ml/train").status_code == 200
    response = client.post("/api/anomaly-tests/run", json={"samples_per_scenario": 2})
    assert response.status_code == 200
    assert response.json()["data_source"] == "injected_test"
    latest = client.get("/api/anomaly-tests/latest")
    assert latest.status_code == 200
    assert latest.json()["test_run_id"] == response.json()["test_run_id"]


def test_model_requires_sufficient_normal_baseline(tmp_path, monkeypatch):
    monkeypatch.setenv("ANOMALY_MODEL_PATH", str(tmp_path / "model.joblib"))
    short_frame = pd.DataFrame({
        "timestamp": pd.date_range("2025-01-01", periods=5, freq="h", tz="UTC"),
        "power_w": [10, 11, 10, 12, 10],
        "source": ["simulated"] * 5,
        "is_anomaly": [False] * 5,
    })
    try:
        anomaly_pipeline.train_normal_baseline(short_frame)
    except ValueError as exc:
        assert "At least 30 normal" in str(exc)
    else:
        raise AssertionError("Training should reject an insufficient baseline")


def test_serial_manager_waits_for_matching_esp32_ack(monkeypatch):
    class FakeSerial:
        def __init__(self, port, baudrate, timeout, write_timeout):
            self.port = port
            self.baudrate = baudrate
            self.timeout = timeout
            self.is_open = True
            self.incoming = queue.Queue()
            self.incoming.put(b'{"type":"ready","device_id":"ESP32-USB-001"}\n')

        def readline(self):
            try:
                return self.incoming.get(timeout=self.timeout)
            except queue.Empty:
                return b""

        def write(self, payload):
            command = json.loads(payload.decode("utf-8"))
            self.incoming.put(json.dumps({
                "type": "ack",
                "request_id": command["request_id"],
                "status": "success",
                "led": "ON",
                "fan": "ON",
                "monitoring": False,
            }).encode("utf-8") + b"\n")
            return len(payload)

        def flush(self):
            return None

        def close(self):
            self.is_open = False

    monkeypatch.setattr(serial_service.serial, "Serial", FakeSerial)
    manager = serial_service.SerialManager(lambda _: None, reconnect_interval=0.01)
    try:
        assert manager.connect("COM8")["connected"] is True
        ack = manager.send_command("LED_ON", timeout=1)
        assert ack["type"] == "ack"
        assert ack["status"] == "success"
        assert ack["led"] == "ON"
    finally:
        manager.disconnect()
