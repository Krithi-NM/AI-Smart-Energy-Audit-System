"""Relational persistence models for telemetry and derived results."""

from sqlalchemy import Boolean, DateTime, Float, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


class Device(Base):
    __tablename__ = "devices"
    device_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    source: Mapped[str] = mapped_column(String(40), nullable=False)
    last_seen: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), default="unknown", nullable=False)
    uptime_seconds: Mapped[int | None] = mapped_column(Integer)
    wifi_rssi_dbm: Mapped[int | None] = mapped_column(Integer)
    firmware_version: Mapped[str | None] = mapped_column(String(40))


class Reading(Base):
    __tablename__ = "readings"
    __table_args__ = (
        UniqueConstraint("device_id", "appliance_id", "timestamp", name="uq_reading_identity_time"),
        Index("ix_readings_timestamp", "timestamp"),
        Index("ix_readings_device_time", "device_id", "timestamp"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    timestamp: Mapped[DateTime] = mapped_column(DateTime(timezone=True), nullable=False)
    device_id: Mapped[str] = mapped_column(String(100), nullable=False)
    appliance_id: Mapped[str] = mapped_column(String(120), nullable=False)
    appliance_category: Mapped[str] = mapped_column(String(80), nullable=False)
    source: Mapped[str] = mapped_column(String(40), nullable=False)
    power_w: Mapped[float] = mapped_column(Float, nullable=False)
    energy_kwh: Mapped[float | None] = mapped_column(Float)
    voltage_v: Mapped[float | None] = mapped_column(Float)
    current_a: Mapped[float | None] = mapped_column(Float)
    operating: Mapped[bool] = mapped_column(Boolean, default=False)
    is_anomaly: Mapped[bool] = mapped_column(Boolean, default=False)
    uptime_seconds: Mapped[int | None] = mapped_column(Integer)
    wifi_rssi_dbm: Mapped[int | None] = mapped_column(Integer)
    firmware_version: Mapped[str | None] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(20), default="online")


class DerivedRecord(Base):
    __tablename__ = "derived_records"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    kind: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    created_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), nullable=False)
    payload: Mapped[str] = mapped_column(String, nullable=False)


class ApplianceProfile(Base):
    __tablename__ = "appliance_profiles"
    appliance_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    device_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(80), nullable=False)
    rated_power_w: Mapped[float | None] = mapped_column(Float)
    flexible: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    operating_start_hour: Mapped[int | None] = mapped_column(Integer)
    operating_end_hour: Mapped[int | None] = mapped_column(Integer)
    minimum_duration_minutes: Mapped[int | None] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String(40), nullable=False)
    updated_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), nullable=False)


class Prediction(Base):
    __tablename__ = "predictions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), nullable=False)
    target_timestamp: Mapped[DateTime] = mapped_column(DateTime(timezone=True), nullable=False)
    model_version: Mapped[str] = mapped_column(String(80), nullable=False)
    predicted_power_w: Mapped[float] = mapped_column(Float, nullable=False)
    metrics_json: Mapped[str] = mapped_column(String, nullable=False)
    source: Mapped[str] = mapped_column(String(40), nullable=False)


class Anomaly(Base):
    __tablename__ = "anomalies"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    timestamp: Mapped[DateTime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    device_id: Mapped[str | None] = mapped_column(String(100))
    appliance_id: Mapped[str | None] = mapped_column(String(120))
    power_w: Mapped[float] = mapped_column(Float, nullable=False)
    severity: Mapped[str] = mapped_column(String(20), nullable=False)
    method: Mapped[str] = mapped_column(String(80), nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    explanation: Mapped[str] = mapped_column(String, nullable=False)
    recommended_action: Mapped[str] = mapped_column(String, nullable=False)
    source: Mapped[str] = mapped_column(String(40), nullable=False)


class AnomalyTestObservation(Base):
    __tablename__ = "anomaly_test_observations"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    test_run_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    timestamp: Mapped[DateTime] = mapped_column(DateTime(timezone=True), nullable=False)
    scenario: Mapped[str] = mapped_column(String(60), nullable=False)
    device_id: Mapped[str] = mapped_column(String(100), nullable=False)
    appliance_id: Mapped[str] = mapped_column(String(120), nullable=False)
    power_w: Mapped[float] = mapped_column(Float, nullable=False)
    data_source: Mapped[str] = mapped_column(String(40), nullable=False)
    ground_truth: Mapped[bool] = mapped_column(Boolean, nullable=False)
    prediction: Mapped[str] = mapped_column(String(20), nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    features_json: Mapped[str] = mapped_column(String, nullable=False)


class OptimizationRecommendation(Base):
    __tablename__ = "optimization_recommendations"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), nullable=False)
    payload: Mapped[str] = mapped_column(String, nullable=False)


class TariffConfiguration(Base):
    __tablename__ = "tariff_configurations"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), default="USD", nullable=False)
    hourly_rates_json: Mapped[str] = mapped_column(String, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    updated_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), nullable=False)


class AuditReport(Base):
    __tablename__ = "audit_reports"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    generated_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), nullable=False)
    source_labels_json: Mapped[str] = mapped_column(String, nullable=False)
    payload: Mapped[str] = mapped_column(String, nullable=False)
