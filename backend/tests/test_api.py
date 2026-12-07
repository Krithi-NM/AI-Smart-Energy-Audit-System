from datetime import datetime, timezone
import threading
import time


def sample_reading():
    return {
        "device_id": "SIM-001",
        "appliance_id": "SIM-001-FAN",
        "appliance_category": "ceiling_fan",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "source": "simulated",
        "power_w": 55,
        "energy_kwh": 0.001,
        "voltage_v": None,
        "current_a": None,
        "operating": True,
        "is_anomaly": False,
    }


def test_telemetry_ingestion_and_device_list(client):
    response = client.post("/api/readings", json=sample_reading())
    assert response.status_code == 201
    assert response.json()["source"] == "simulated"
    assert client.get("/api/devices").json()[0]["device_id"] == "SIM-001"

def test_empty_readings_support_appliance_profiles_and_audit_report(client):
    assert client.get("/api/appliances").json() == []

    report = client.get("/api/audit-report")
    assert report.status_code == 200
    assert report.json()["summary"]["reading_count"] == 0
    assert report.json()["anomaly_count"] == 0


def test_wifi_telemetry_enters_existing_energy_audit_pipeline(client):
    response = client.post("/api/iot/telemetry", json={
        "device_id": "ESP32-DEVKIT-001",
        "appliance_id": "ESP32-DEVKIT-001-FAN",
        "appliance_category": "fan",
        "source": "esp32_firmware_generated",
        "power_w": 48.5,
        "energy_kwh": 0.0001347,
        "operating": True,
        "firmware_version": "2.0.0-wifi",
        "uptime_seconds": 30,
        "wifi_rssi_dbm": -48,
        "sequence_number": 2,
    })
    assert response.status_code == 201
    assert response.json()["source"] == "esp32_firmware_generated"
    assert response.json()["timestamp"]
    assert response.json()["voltage_v"] is None
    assert response.json()["current_a"] is None

    reading = client.get("/api/readings?device_id=ESP32-DEVKIT-001").json()[0]
    device = client.get("/api/devices/ESP32-DEVKIT-001").json()
    assert reading["power_w"] == 48.5
    assert device["wifi_rssi_dbm"] == -48
    assert device["status"] == "online"


def test_wifi_command_returns_only_after_matching_device_acknowledges(client):
    result = []
    command_thread = threading.Thread(
        target=lambda: result.append(client.post(
            "/api/iot/ESP32-DEVKIT-001/commands",
            json={"action": "BLINK"},
        ))
    )
    command_thread.start()
    try:
        command = None
        deadline = time.monotonic() + 1
        while command is None and time.monotonic() < deadline:
            response = client.get("/api/iot/ESP32-DEVKIT-001/commands/next")
            assert response.status_code == 200
            command = response.json() if response.json()["type"] == "command" else None
            if command is None:
                time.sleep(0.01)

        assert command is not None
        assert command["action"] == "BLINK"
        ack_response = client.post(
            "/api/iot/ESP32-DEVKIT-001/commands/ack",
            json={
                "type": "ack",
                "request_id": command["request_id"],
                "status": "success",
                "led": "OFF",
                "fan": "ON",
                "monitoring": True,
            },
        )
        assert ack_response.status_code == 200
        command_thread.join(timeout=1)
        assert result[0].status_code == 200
        assert result[0].json()["request_id"] == command["request_id"]
        assert result[0].json()["status"] == "success"
    finally:
        command_thread.join(timeout=1)


def test_wifi_voltage_check_relays_value_and_returns_firmware_decision(client):
    for voltage_v, voltage_accepted in ((230, True), (200, False), (1000, False)):
        result = []
        command_thread = threading.Thread(
            target=lambda value=voltage_v: result.append(client.post(
                "/api/iot/ESP32-DEVKIT-001/voltage-check",
                json={"voltage_v": value},
            ))
        )
        command_thread.start()
        try:
            command = None
            deadline = time.monotonic() + 1
            while command is None and time.monotonic() < deadline:
                response = client.get("/api/iot/ESP32-DEVKIT-001/commands/next")
                assert response.status_code == 200
                command = response.json() if response.json()["type"] == "command" else None
                if command is None:
                    time.sleep(0.01)

            assert command is not None
            assert command["action"] == "CHECK_VOLTAGE"
            assert command["voltage_v"] == voltage_v
            ack_response = client.post(
                "/api/iot/ESP32-DEVKIT-001/commands/ack",
                json={
                    "type": "ack",
                    "request_id": command["request_id"],
                    "status": "success",
                    "led": "OFF",
                    "fan": "ON",
                    "monitoring": True,
                    "voltage_v": voltage_v,
                    "voltage_accepted": voltage_accepted,
                },
            )
            assert ack_response.status_code == 200
            command_thread.join(timeout=1)
            assert result[0].status_code == 200
            assert result[0].json()["voltage_v"] == voltage_v
            assert result[0].json()["voltage_accepted"] is voltage_accepted
        finally:
            command_thread.join(timeout=1)

    assert client.post(
        "/api/iot/ESP32-DEVKIT-001/voltage-check",
        json={"voltage_v": 100001},
    ).status_code == 422


def test_duplicate_telemetry_returns_conflict(client):
    body = sample_reading()
    assert client.post("/api/readings", json=body).status_code == 201
    assert client.post("/api/readings", json=body).status_code == 409


def test_measurement_hardware_fields_cannot_be_fabricated(client):
    body = sample_reading()
    body["voltage_v"] = 230
    response = client.post("/api/readings", json=body)
    assert response.status_code == 422


def test_synthetic_generation_is_labeled_and_idempotent(client):
    request = {"days": 1, "interval_minutes": 60, "household_count": 1, "seed": 71}
    first = client.post("/api/simulate", json=request)
    assert first.status_code == 201
    assert first.json()["inserted"] > 0
    assert first.json()["source"] == "simulated"

    second = client.post("/api/simulate", json=request)
    assert second.status_code == 201
    assert second.json()["inserted"] == 0
    assert second.json()["skipped_existing"] == first.json()["readings_generated"]

    readings = client.get("/api/readings?source=simulated").json()
    assert readings
    assert {reading["source"] for reading in readings} == {"simulated"}
    assert all(reading["voltage_v"] is None and reading["current_a"] is None for reading in readings)


def test_simulation_rejects_excessive_dataset_size(client):
    response = client.post("/api/simulate", json={
        "days": 90,
        "interval_minutes": 1,
        "household_count": 10,
    })
    assert response.status_code == 422


def test_optimization_endpoint_validates_and_persists_recommendation(client):
    response = client.post("/api/optimization/run", json={
        "jobs": [{
            "appliance_id": "washer",
            "power_w": 500,
            "duration_slots": 1,
            "earliest_start": 0,
            "latest_start": 2,
            "flexible": True,
        }],
        "tariffs": [1.0, 0.1, 0.1],
    })
    assert response.status_code == 201
    assert response.json()["cost_after"] < response.json()["cost_before"]
    assert len(client.get("/api/optimization/results").json()) == 1


def test_research_endpoints_validate_inputs_and_reproduce(client):
    assert client.get("/api/research/scenarios").status_code == 200
    assert client.post("/api/research/run", json={
        "scenario": "invalid",
        "seed": 1,
    }).status_code == 422

    request = {
        "scenario": "bias",
        "seed": 123,
        "samples": 300,
        "noise": 1.0,
        "fault_type": "bias",
        "methods": ["threshold", "cross_channel", "naive_adaptive", "trust_gate"],
    }
    first = client.post("/api/research/run", json=request)
    second = client.post("/api/research/run", json=request)
    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["experiments"] == second.json()["experiments"]

    first_experiment = first.json()["experiments"][0]
    experiment_id = first_experiment["experiment_id"]
    json_export = client.get(f"/api/research/exports/{experiment_id}?format=json")
    csv_export = client.get(f"/api/research/exports/{experiment_id}?format=csv")
    assert json_export.status_code == 200
    assert csv_export.status_code == 200
    assert "evidence" in csv_export.text.splitlines()[0]
    assert client.get("/api/research/exports/missing?format=json").status_code == 404
    assert client.get("/api/research/exports/missing?format=xml").status_code == 422


def test_firmware_config_is_partial_and_validated(client):
    device_id = "ESP32-SIM-001"
    assert client.get(f"/api/research/firmware-config/{device_id}").status_code == 200
    valid = client.post(f"/api/research/firmware-config/{device_id}", json={
        "scenario": "bias",
        "seed": 42,
        "fault_type": "bias",
        "fault_magnitude": 20,
        "sample_interval_ms": 1000,
    })
    assert valid.status_code == 200
    assert valid.json()["configuration"]["scenario"] == "bias"
    assert client.post(f"/api/research/firmware-config/{device_id}", json={
        "sample_interval_ms": 50,
    }).status_code == 422
    assert client.post(f"/api/research/firmware-config/{device_id}", json={
        "unknown_field": "value",
    }).status_code == 422
