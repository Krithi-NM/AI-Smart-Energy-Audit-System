"""FastAPI application for energy telemetry, analytics, and recommendations."""

from __future__ import annotations

import json
import logging
import os
import csv
import io
import asyncio
import queue
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import AsyncIterator, Literal

import pandas as pd
from fastapi import Depends, FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import desc, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.websockets import WebSocketState

from . import analytics, anomaly_pipeline, ml, optimization, research, synthetic
from .database import Base, SessionLocal, engine, get_db
from .models import Anomaly, AnomalyTestObservation, DerivedRecord, Device, Reading
from .schemas import (
    AnomalyTestRequest,
    FirmwareConfigRequest,
    OptimizationRequest,
    ResearchExperimentRequest,
    SerialCommandRequest,
    SerialConnectionRequest,
    SerialTelemetry,
    SimulateRequest,
    Telemetry,
    WifiCommandAck,
    WifiVoltageCheckRequest,
    WifiTelemetry,
)
from .serial_service import SerialManager
from .wifi_service import WifiCommandBroker

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger("energy_audit")
if os.getenv("AUTO_CREATE_SCHEMA", "true").lower() in {"1", "true", "yes"}:
    Base.metadata.create_all(bind=engine)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    await run_in_threadpool(serial_manager.disconnect)


app = FastAPI(
    title="AI Smart Energy Audit & Optimization Platform",
    version="1.0.0",
    lifespan=lifespan,
)
allowed_origins = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in allowed_origins if origin.strip()],
    allow_methods=["*"],
    allow_headers=["*"],
)

_firmware_config: dict[str, dict] = {}


def _persist_serial_telemetry(payload: dict) -> dict:
    incoming = SerialTelemetry.model_validate(payload)
    timestamp = (
        incoming.timestamp.astimezone(timezone.utc)
        if incoming.timestamp is not None
        else datetime.now(timezone.utc)
    )
    db = SessionLocal()
    try:
        previous = db.scalars(
            select(Reading)
            .where(
                Reading.device_id == incoming.device_id,
                Reading.appliance_id == f"{incoming.device_id}-FAN",
            )
            .order_by(desc(Reading.timestamp), desc(Reading.id))
            .limit(1)
        ).first()
        energy_kwh = 0.0
        if previous is not None:
            previous_timestamp = previous.timestamp
            if previous_timestamp.tzinfo is None:
                previous_timestamp = previous_timestamp.replace(tzinfo=timezone.utc)
            elapsed_seconds = (timestamp - previous_timestamp).total_seconds()
            if 0 < elapsed_seconds <= 3600:
                energy_kwh = (
                    (previous.power_w + incoming.power_w) / 2
                    * elapsed_seconds / 3_600_000
                )
        data = Telemetry(
            device_id=incoming.device_id,
            appliance_id=f"{incoming.device_id}-FAN",
            appliance_category="fan",
            timestamp=timestamp,
            source="esp32_usb_serial",
            power_w=incoming.power_w,
            energy_kwh=energy_kwh,
            operating=incoming.operating,
            is_anomaly=False,
            uptime_seconds=incoming.uptime_seconds,
            firmware_version=incoming.firmware_version,
            status="online",
            sequence_number=incoming.sequence_number,
        )
        row = _store_reading(data, db)
        db.commit()
        db.refresh(row)
        detection = None
        if anomaly_pipeline.model_status()["trained"]:
            recent = db.scalars(
                select(Reading)
                .where(
                    Reading.device_id == incoming.device_id,
                    Reading.appliance_id == f"{incoming.device_id}-FAN",
                )
                .order_by(desc(Reading.timestamp), desc(Reading.id))
                .limit(200)
            ).all()
            readings = pd.DataFrame([_record_dict(item) for item in reversed(recent)])
            results = anomaly_pipeline.evaluate_frame(readings)
            if results:
                detection = results[-1]
                if detection["is_anomaly"]:
                    row.is_anomaly = True
                    db.add(Anomaly(
                        timestamp=timestamp,
                        device_id=incoming.device_id,
                        appliance_id=f"{incoming.device_id}-FAN",
                        power_w=incoming.power_w,
                        severity="high" if detection["score"] >= 0.5 else "medium",
                        method="isolation_forest",
                        score=detection["score"],
                        explanation=f"Isolation Forest classified this normal-baseline observation as unusual (score {detection['score']:.3f}).",
                        recommended_action="Review the synthetic telemetry and appliance state; this statistical alert is not a physical-fault diagnosis.",
                        source="esp32_usb_serial",
                    ))
                    db.commit()
        return {
            **_record_dict(row),
            "led_state": incoming.led_state,
            "fan_state": incoming.fan_state,
            "data_source": incoming.data_source,
            "anomaly_detection": detection,
        }
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


serial_manager = SerialManager(_persist_serial_telemetry)
app.state.serial_manager = serial_manager
wifi_command_broker = WifiCommandBroker()
app.state.wifi_command_broker = wifi_command_broker


def _record_dict(row: Reading) -> dict:
    timestamp = row.timestamp
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)
    return {
        "id": row.id,
        "timestamp": timestamp.astimezone(timezone.utc).isoformat(),
        "device_id": row.device_id,
        "appliance_id": row.appliance_id,
        "appliance_category": row.appliance_category,
        "source": row.source,
        "power_w": row.power_w,
        "voltage_v": row.voltage_v,
        "current_a": row.current_a,
        "energy_kwh": row.energy_kwh,
        "operating": row.operating,
        "is_anomaly": row.is_anomaly,
        "uptime_seconds": row.uptime_seconds,
        "wifi_rssi_dbm": row.wifi_rssi_dbm,
        "firmware_version": row.firmware_version,
        "status": row.status,
    }


def _frame(db: Session, limit: int = 10_000) -> pd.DataFrame:
    rows = db.scalars(select(Reading).order_by(desc(Reading.timestamp), desc(Reading.id)).limit(limit)).all()
    return pd.DataFrame(
        [_record_dict(row) for row in reversed(rows)],
        columns=(
            "id",
            "timestamp",
            "device_id",
            "appliance_id",
            "appliance_category",
            "source",
            "power_w",
            "voltage_v",
            "current_a",
            "energy_kwh",
            "operating",
            "is_anomaly",
            "uptime_seconds",
            "wifi_rssi_dbm",
            "firmware_version",
            "status",
        ),
    )


def _store_reading(data: Telemetry, db: Session) -> Reading:
    timestamp = data.timestamp.astimezone(timezone.utc)
    device = db.get(Device, data.device_id)
    if device is None:
        device = next((item for item in db.new if isinstance(item, Device) and item.device_id == data.device_id), None)
        if device is None:
            device = Device(device_id=data.device_id, source=data.source)
            db.add(device)
    device.source = data.source
    device.last_seen = timestamp
    device.status = data.status
    device.uptime_seconds = data.uptime_seconds
    device.wifi_rssi_dbm = data.wifi_rssi_dbm
    device.firmware_version = data.firmware_version
    row = Reading(
        timestamp=timestamp,
        device_id=data.device_id,
        appliance_id=data.appliance_id,
        appliance_category=data.appliance_category,
        source=data.source,
        power_w=data.power_w,
        energy_kwh=data.energy_kwh,
        voltage_v=data.voltage_v,
        current_a=data.current_a,
        operating=data.operating,
        is_anomaly=data.is_anomaly,
        uptime_seconds=data.uptime_seconds,
        wifi_rssi_dbm=data.wifi_rssi_dbm,
        firmware_version=data.firmware_version,
        status=data.status,
    )
    db.add(row)
    if data.source == "esp32_firmware_generated" or data.experiment_id:
        db.add(DerivedRecord(
            kind="esp32_research_telemetry",
            created_at=datetime.now(timezone.utc),
            payload=json.dumps({
                "timestamp": timestamp.isoformat(),
                "device_id": data.device_id,
                "experiment_id": data.experiment_id,
                "sample_id": data.sample_id,
                "sequence_number": data.sequence_number,
                "underlying_process_w": data.underlying_process_w,
                "healthy_measurement_w": data.healthy_measurement_w,
                "faulty_measurement_w": data.faulty_measurement_w,
                "diagnostic_classification": data.diagnostic_classification,
                "adaptation_gate_state": data.adaptation_gate_state,
            }),
        ))
    return row


@app.get("/api/health")
def health(db: Session = Depends(get_db)):
    db.execute(select(1))
    return {
        "status": "ok",
        "database": "connected",
        "data_sources": ["simulated", "esp32_firmware_generated", "esp32_usb_serial", "injected_test"],
    }


@app.get("/api/hardware/ports")
def hardware_ports():
    return [
        {"device": item.device, "description": item.description, "hardware_id": item.hardware_id}
        for item in serial_manager.list_ports()
    ]


@app.get("/api/hardware/status")
def hardware_status():
    return serial_manager.status()


@app.post("/api/hardware/connect")
async def hardware_connect(request: SerialConnectionRequest):
    try:
        return await run_in_threadpool(serial_manager.connect, request.port)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.post("/api/hardware/disconnect")
async def hardware_disconnect():
    return await run_in_threadpool(serial_manager.disconnect)


@app.post("/api/hardware/commands")
async def hardware_command(request: SerialCommandRequest):
    try:
        acknowledgement = await run_in_threadpool(serial_manager.send_command, request.action)
    except TimeoutError as exc:
        raise HTTPException(status_code=504, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if acknowledgement.get("type") != "ack":
        raise HTTPException(status_code=502, detail="ESP32 returned an invalid command acknowledgement")
    if acknowledgement.get("status") != "success":
        raise HTTPException(status_code=409, detail=acknowledgement)
    return acknowledgement


@app.post("/api/iot/{device_id}/commands")
async def wifi_hardware_command(device_id: str, request: SerialCommandRequest):
    try:
        acknowledgement = await run_in_threadpool(
            wifi_command_broker.send_command,
            device_id,
            request.action,
        )
    except TimeoutError as exc:
        raise HTTPException(status_code=504, detail=str(exc)) from exc
    if acknowledgement.get("status") != "success":
        raise HTTPException(status_code=409, detail=acknowledgement)
    return acknowledgement


@app.post("/api/iot/{device_id}/voltage-check")
async def wifi_voltage_check(device_id: str, request: WifiVoltageCheckRequest):
    try:
        acknowledgement = await run_in_threadpool(
            wifi_command_broker.send_command,
            device_id,
            "CHECK_VOLTAGE",
            voltage_v=request.voltage_v,
        )
    except TimeoutError as exc:
        raise HTTPException(status_code=504, detail=str(exc)) from exc
    if acknowledgement.get("status") != "success":
        raise HTTPException(status_code=409, detail=acknowledgement)
    if (
        acknowledgement.get("voltage_v") != request.voltage_v
        or not isinstance(acknowledgement.get("voltage_accepted"), bool)
    ):
        raise HTTPException(
            status_code=502,
            detail="ESP32 returned an invalid voltage-check acknowledgement",
        )
    return acknowledgement


@app.get("/api/iot/{device_id}/commands/next")
def next_wifi_hardware_command(device_id: str):
    return wifi_command_broker.next_command(device_id) or {"type": "idle"}


@app.post("/api/iot/{device_id}/commands/ack")
def acknowledge_wifi_hardware_command(device_id: str, acknowledgement: WifiCommandAck):
    if not wifi_command_broker.acknowledge(device_id, acknowledgement.model_dump()):
        raise HTTPException(status_code=404, detail="No matching pending command")
    return {"accepted": True, "request_id": acknowledgement.request_id}


@app.websocket("/api/ws/hardware")
async def hardware_events(websocket: WebSocket):
    await websocket.accept()
    subscriber = serial_manager.subscribe()
    try:
        await websocket.send_json({"type": "connection", **serial_manager.status()})
        while True:
            try:
                message = await run_in_threadpool(subscriber.get, True, 1)
            except queue.Empty:
                try:
                    await asyncio.wait_for(websocket.receive_text(), timeout=0.01)
                except asyncio.TimeoutError:
                    pass
                continue
            await websocket.send_json(message)
    except (WebSocketDisconnect, RuntimeError):
        logger.debug("Hardware WebSocket disconnected")
    finally:
        serial_manager.unsubscribe(subscriber)
        if websocket.client_state != WebSocketState.DISCONNECTED:
            await websocket.close()


@app.post("/api/readings", status_code=201)
def post_reading(data: Telemetry, db: Session = Depends(get_db)):
    if data.timestamp is None:
        raise HTTPException(status_code=422, detail="timestamp is required for reading ingestion")
    row = _store_reading(data, db)
    try:
        db.commit()
        db.refresh(row)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="A reading for this device, appliance, and timestamp already exists") from exc
    return _record_dict(row)


@app.post("/api/iot/telemetry", status_code=201)
def post_wifi_telemetry(data: WifiTelemetry, db: Session = Depends(get_db)):
    timestamp = data.timestamp or datetime.now(timezone.utc)
    telemetry = Telemetry(
        **data.model_dump(exclude={"timestamp"}),
        timestamp=timestamp,
    )
    row = _store_reading(telemetry, db)
    try:
        db.commit()
        db.refresh(row)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="A reading for this device, appliance, and timestamp already exists",
        ) from exc
    return _record_dict(row)


@app.get("/api/readings")
def get_readings(
    limit: int = Query(default=500, ge=1, le=10_000),
    offset: int = Query(default=0, ge=0),
    source: str | None = None,
    device_id: str | None = None,
    db: Session = Depends(get_db),
):
    query = select(Reading).order_by(desc(Reading.timestamp)).offset(offset).limit(limit)
    if source:
        if source not in ("simulated", "esp32_firmware_generated", "esp32_usb_serial"):
            raise HTTPException(status_code=422, detail="Unsupported data source")
        query = query.where(Reading.source == source)
    if device_id:
        query = query.where(Reading.device_id == device_id)
    rows = db.scalars(query).all()
    return [_record_dict(row) for row in reversed(rows)]


@app.post("/api/simulate", status_code=201)
def simulate(request: SimulateRequest, db: Session = Depends(get_db)):
    try:
        frame = synthetic.generate_dataset(
            days=request.days,
            interval_minutes=request.interval_minutes,
            household_count=request.household_count,
            seed=request.seed,
        )
        records = frame.to_dict(orient="records")
        for device_id, group in frame.groupby("device_id"):
            latest = group.iloc[-1]
            device = db.get(Device, device_id)
            if device is None:
                device = Device(device_id=device_id, source="simulated")
                db.add(device)
            device.source = "simulated"
            device.last_seen = latest["timestamp"].to_pydatetime()
            device.status = "offline"
            device.uptime_seconds = None
            device.wifi_rssi_dbm = None
            device.firmware_version = None

        values = [
            {
                "timestamp": row["timestamp"].to_pydatetime(),
                "device_id": row["device_id"],
                "appliance_id": row["appliance_id"],
                "appliance_category": row["appliance_category"],
                "source": "simulated",
                "power_w": row["power_w"],
                "energy_kwh": row["energy_kwh"],
                "voltage_v": None,
                "current_a": None,
                "operating": row["operating"],
                "is_anomaly": row["is_anomaly"],
                "status": "offline",
            }
            for row in records
        ]
        dialect = db.get_bind().dialect.name
        if dialect == "sqlite":
            from sqlalchemy.dialects.sqlite import insert as dialect_insert
        elif dialect == "postgresql":
            from sqlalchemy.dialects.postgresql import insert as dialect_insert
        else:
            raise RuntimeError(f"Unsupported database dialect for idempotent simulation: {dialect}")
        statement = dialect_insert(Reading).values(values).on_conflict_do_nothing(
            index_elements=["device_id", "appliance_id", "timestamp"]
        )
        result = db.execute(statement)
        db.commit()
        inserted = result.rowcount or 0
    except Exception:
        db.rollback()
        logger.exception("Synthetic dataset ingestion failed")
        raise
    return {
        "inserted": inserted,
        "skipped_existing": len(frame) - inserted,
        "source": "simulated",
        "seed": request.seed,
        "readings_generated": len(frame),
    }


@app.get("/api/devices")
def get_devices(db: Session = Depends(get_db)):
    return [{
        "device_id": d.device_id, "source": d.source, "last_seen": _utc_iso(d.last_seen),
        "status": d.status, "uptime_seconds": d.uptime_seconds, "wifi_rssi_dbm": d.wifi_rssi_dbm,
        "firmware_version": d.firmware_version,
    } for d in db.scalars(select(Device).order_by(Device.device_id)).all()]


@app.get("/api/devices/{device_id}")
def get_device(device_id: str, db: Session = Depends(get_db)):
    device = db.get(Device, device_id)
    if device is None:
        raise HTTPException(status_code=404, detail="Device not found")
    return {
        "device_id": device.device_id, "source": device.source,
        "last_seen": _utc_iso(device.last_seen),
        "status": device.status, "uptime_seconds": device.uptime_seconds,
        "wifi_rssi_dbm": device.wifi_rssi_dbm, "firmware_version": device.firmware_version,
    }


def _utc_iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


@app.get("/api/analytics/summary")
def analytics_summary(tariff_per_kwh: float = Query(default=0.25, ge=0), db: Session = Depends(get_db)):
    frame = _frame(db)
    return analytics.summarize(frame, tariff_per_kwh=tariff_per_kwh)


@app.get("/api/analytics/consumption")
def analytics_consumption(period: str = Query(default="hour", pattern="^(hour|day|week|month)$"), db: Session = Depends(get_db)):
    frame = analytics.clean_readings(_frame(db))
    if frame.empty:
        return {"period": period, "items": [], "source": "mixed_or_empty"}
    floors = {"hour": "h", "day": "D", "week": "W", "month": "MS"}
    frame["period"] = frame["timestamp"].dt.to_period(floors[period]).dt.start_time
    grouped = frame.groupby("period").agg(
        average_power_w=("power_w", "mean"),
        energy_kwh=("energy_kwh", "sum"),
    ).reset_index()
    return {
        "period": period,
        "items": [
            {
                "timestamp": row.period.isoformat(),
                "average_power_w": float(row.average_power_w),
                "energy_kwh": float(row.energy_kwh),
            }
            for row in grouped.itertuples()
        ],
        "source": sorted(frame["source"].unique().tolist()),
    }


@app.get("/api/forecast")
def get_forecast(db: Session = Depends(get_db)):
    try:
        return ml.forecast_evaluate(_frame(db))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/anomalies")
def get_anomalies(db: Session = Depends(get_db)):
    frame = _frame(db)
    detection = ml.detect_anomalies(frame) if anomaly_pipeline.model_status()["trained"] else {
        "anomalies": [],
        "evaluation": None,
    }
    known = {
        (row.device_id, row.appliance_id, _utc_iso(row.timestamp), row.method)
        for row in db.scalars(select(Anomaly)).all()
    }
    try:
        for item in detection["anomalies"]:
            identity = (
                item["device_id"],
                item["appliance_id"],
                item["timestamp"],
                item["method"],
            )
            if identity in known:
                record = db.scalars(
                    select(Reading).where(
                        Reading.device_id == item["device_id"],
                        Reading.appliance_id == item["appliance_id"],
                        Reading.timestamp == datetime.fromisoformat(item["timestamp"]),
                    )
                ).first()
                if record is not None and not record.is_anomaly:
                    record.is_anomaly = True
                continue
            record = db.scalars(
                select(Reading).where(
                    Reading.device_id == item["device_id"],
                    Reading.appliance_id == item["appliance_id"],
                    Reading.timestamp == datetime.fromisoformat(item["timestamp"]),
                )
            ).first()
            if record is not None:
                record.is_anomaly = True
            db.add(Anomaly(
                timestamp=datetime.fromisoformat(item["timestamp"]),
                device_id=item["device_id"],
                appliance_id=item["appliance_id"],
                power_w=item["power_w"],
                severity=item["severity"],
                method=item["method"],
                score=item["score"],
                explanation=item["explanation"],
                recommended_action=item["recommended_action"],
                source=item["source"],
            ))
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("Could not persist Isolation Forest anomaly history")
        raise
    rows = db.scalars(
        select(Anomaly).order_by(desc(Anomaly.timestamp), desc(Anomaly.id)).limit(500)
    ).all()
    return {
        "anomalies": [{
            "timestamp": _utc_iso(row.timestamp),
            "device_id": row.device_id,
            "appliance_id": row.appliance_id,
            "power_w": row.power_w,
            "severity": row.severity,
            "method": row.method,
            "score": row.score,
            "explanation": row.explanation,
            "recommended_action": row.recommended_action,
        } for row in rows],
        "evaluation": detection["evaluation"],
    }


@app.get("/api/ml/status")
def get_ml_status():
    return anomaly_pipeline.model_status()


@app.post("/api/ml/train")
def train_anomaly_model(db: Session = Depends(get_db)):
    try:
        return anomaly_pipeline.train_normal_baseline(_frame(db))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/anomaly-tests/run")
def run_anomaly_tests(request: AnomalyTestRequest, db: Session = Depends(get_db)):
    try:
        result = anomaly_pipeline.run_injected_tests(
            _frame(db),
            scenarios=request.scenarios,
            samples_per_scenario=request.samples_per_scenario,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    try:
        for item in result["observations"]:
            db.add(AnomalyTestObservation(
                test_run_id=result["test_run_id"],
                timestamp=datetime.fromisoformat(item["timestamp"]),
                scenario=item["scenario"],
                device_id=item["device_id"],
                appliance_id=item["appliance_id"],
                power_w=item["power_w"],
                data_source=item["data_source"],
                ground_truth=item["ground_truth"],
                prediction=item["prediction"],
                score=item["score"],
                features_json=json.dumps(item["features"]),
            ))
        db.add(DerivedRecord(
            kind="anomaly_test",
            created_at=datetime.now(timezone.utc),
            payload=json.dumps(result),
        ))
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("Could not persist injected anomaly test results")
        raise
    return result


@app.get("/api/anomaly-tests/latest")
def latest_anomaly_test(db: Session = Depends(get_db)):
    row = db.scalars(
        select(DerivedRecord)
        .where(DerivedRecord.kind == "anomaly_test")
        .order_by(desc(DerivedRecord.created_at))
        .limit(1)
    ).first()
    return json.loads(row.payload) if row else None


@app.get("/api/appliances")
def get_appliance_profiles(db: Session = Depends(get_db)):
    return ml.profile_appliances(_frame(db))


@app.post("/api/optimization/run", status_code=201)
def run_optimization(request: OptimizationRequest, db: Session = Depends(get_db)):
    try:
        result = optimization.optimize_schedule(
            [job.model_dump() for job in request.jobs],
            request.tariffs,
            request.slot_minutes,
            request.peak_penalty_per_kw,
        )
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    db.add(DerivedRecord(kind="optimization", created_at=datetime.now(timezone.utc), payload=json.dumps(result)))
    db.commit()
    return result


@app.get("/api/optimization/results")
def optimization_results(db: Session = Depends(get_db)):
    rows = db.scalars(select(DerivedRecord).where(DerivedRecord.kind == "optimization").order_by(desc(DerivedRecord.created_at)).limit(50)).all()
    return [{"created_at": row.created_at.isoformat(), **json.loads(row.payload)} for row in rows]


@app.get("/api/audit-report")
def audit_report(db: Session = Depends(get_db)):
    frame = _frame(db)
    summary = analytics.summarize(frame)
    anomalies = ml.detect_anomalies(frame)
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": sorted(frame["source"].unique().tolist()) if not frame.empty else [],
        "summary": summary,
        "anomaly_count": len(anomalies["anomalies"]),
        "limitations": ["All current readings are synthetic; no electrical sensing hardware is installed.", "Anomaly flags indicate unusual data patterns, not confirmed physical faults."],
    }


@app.get("/api/research/scenarios")
def research_scenarios():
    return {
        "scenarios": [
            {"id": "normal", "fault_type": "none", "description": "Stable synthetic process and measurements."},
            {"id": "process_change", "fault_type": "none", "description": "Genuine change in the underlying synthetic process."},
            {"id": "drift", "fault_type": "drift", "description": "Growing offset in one simulated measurement."},
            {"id": "bias", "fault_type": "bias", "description": "Constant offset in one simulated measurement."},
            {"id": "stuck", "fault_type": "stuck", "description": "One simulated measurement freezes."},
            {"id": "noise", "fault_type": "noise", "description": "Excessive noise on one simulated measurement."},
            {"id": "missing", "fault_type": "missing", "description": "Dropped simulated samples."},
            {"id": "stale", "fault_type": "stale", "description": "Repeated or stale simulated samples."},
            {"id": "common_mode", "fault_type": "bias", "description": "Ambiguous corruption affecting multiple channels."},
            {"id": "combined", "fault_type": "bias", "description": "Process change and sensor fault overlap."},
        ],
        "methods": [
            "threshold",
            "cross_channel",
            "naive_adaptive",
            "trust_gate",
        ],
        "classification_labels": [
            "NORMAL",
            "LIKELY_PROCESS_CHANGE",
            "LIKELY_SENSOR_FAULT",
            "UNCERTAIN",
        ],
    }


@app.get("/api/research/firmware-config/{device_id}")
def get_firmware_config(device_id: str):
    return _firmware_config.get(device_id, {
        "scenario": "normal",
        "seed": 42,
        "sample_interval_ms": 1000,
        "fault_type": "none",
        "fault_onset": 120,
        "fault_duration": 100,
        "fault_magnitude": 20.0,
    })


@app.post("/api/research/firmware-config/{device_id}")
def set_firmware_config(device_id: str, config: FirmwareConfigRequest):
    values = config.model_dump(exclude_none=True)
    _firmware_config[device_id] = {**_firmware_config.get(device_id, {}), **values}
    return {"device_id": device_id, "configuration": _firmware_config[device_id]}


@app.post("/api/research/run")
def run_research(request: ResearchExperimentRequest, db: Session = Depends(get_db)):
    config = request.model_dump()
    methods = config.pop("methods")
    experiments = [research.run_experiment(config, method) for method in methods]
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "configuration": config,
        "experiments": experiments,
        "honesty": "Every value is from a reproducible software simulation. No actual physical measurements or sensor faults are involved.",
    }
    db.add(DerivedRecord(
        kind="research_experiment",
        created_at=datetime.now(timezone.utc),
        payload=json.dumps(payload),
    ))
    db.commit()
    return payload


@app.get("/api/research/exports/{experiment_id}")
def export_research(experiment_id: str, format: Literal["json", "csv"] = "json", db: Session = Depends(get_db)):
    rows = db.scalars(
        select(DerivedRecord)
        .where(DerivedRecord.kind == "research_experiment")
        .order_by(desc(DerivedRecord.created_at))
        .limit(500)
    ).all()
    if not rows:
        raise HTTPException(status_code=404, detail="No research experiment has been run")
    experiment = None
    for row in rows:
        payload = json.loads(row.payload)
        experiment = next(
            (item for item in payload["experiments"] if item["experiment_id"] == experiment_id),
            None,
        )
        if experiment is not None:
            break
    if experiment is None:
        raise HTTPException(status_code=404, detail="Experiment not found")
    if format == "json":
        return Response(
            content=json.dumps(experiment, indent=2),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{experiment_id}.json"'},
        )

    output = io.StringIO()
    fieldnames = [
        "sample", "classification", "confidence", "trust", "gate_enabled",
        "baseline_enabled", "baseline_value", "gate_active", "gate_reason",
        "evidence", "ground_truth", "healthy_measurement_a",
        "faulty_measurement_a", "underlying_process_a",
    ]
    writer = csv.DictWriter(output, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(experiment["results"])
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{experiment_id}.csv"'},
    )
