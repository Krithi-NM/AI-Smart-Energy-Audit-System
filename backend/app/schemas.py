"""Validated API request and telemetry contracts."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Telemetry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    device_id: str = Field(min_length=1, max_length=100)
    appliance_id: str = Field(min_length=1, max_length=120)
    appliance_category: str = Field(min_length=1, max_length=80)
    timestamp: datetime
    source: Literal["simulated", "esp32_firmware_generated", "esp32_usb_serial"]
    power_w: float = Field(ge=0, le=100_000)
    energy_kwh: float | None = Field(default=None, ge=0)
    voltage_v: None = None
    current_a: None = None
    operating: bool = False
    is_anomaly: bool = False
    uptime_seconds: int | None = Field(default=None, ge=0)
    wifi_rssi_dbm: int | None = Field(default=None, ge=-120, le=0)
    firmware_version: str | None = Field(default=None, max_length=40)
    status: Literal["online", "degraded", "offline"] = "online"
    experiment_id: str | None = Field(default=None, max_length=120)
    sample_id: int | None = Field(default=None, ge=0)
    sequence_number: int | None = Field(default=None, ge=0)
    underlying_process_w: float | None = Field(default=None, ge=0)
    healthy_measurement_w: float | None = Field(default=None, ge=0)
    faulty_measurement_w: float | None = Field(default=None, ge=0)
    diagnostic_classification: str | None = Field(default=None, max_length=40)
    adaptation_gate_state: Literal["enabled", "disabled", "active", "recovery"] | None = None

    @field_validator("timestamp")
    @classmethod
    def timestamp_must_be_timezone_aware(cls, value: datetime | None) -> datetime | None:
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("timestamp must include a timezone")
        return value

    @model_validator(mode="after")
    def validate_source_fields(self):
        if self.source == "esp32_firmware_generated" and not self.firmware_version:
            raise ValueError("firmware_version is required for ESP32-generated telemetry")
        return self


class WifiTelemetry(Telemetry):
    source: Literal["esp32_firmware_generated"] = "esp32_firmware_generated"
    timestamp: datetime | None = None

class SimulateRequest(BaseModel):
    days: int = Field(default=1, ge=1, le=90)
    interval_minutes: Literal[1, 5, 15, 60] = 15
    household_count: int = Field(default=1, ge=1, le=10)
    seed: int = 42

    @model_validator(mode="after")
    def bound_generated_readings(self):
        expected = self.days * 24 * 60 // self.interval_minutes * self.household_count * 10
        if expected > 100_000:
            raise ValueError("Simulation would exceed the 100,000-reading limit; reduce days or household_count")
        return self


class ResearchExperimentRequest(BaseModel):
    scenario: Literal["normal", "process_change", "drift", "bias", "stuck", "noise", "missing", "stale", "common_mode", "combined"] = "combined"
    seed: int = Field(default=42, ge=0, le=2_147_483_647)
    samples: int = Field(default=300, ge=30, le=5000)
    noise: float = Field(default=1.0, ge=0.1, le=10)
    fault_type: Literal["none", "drift", "bias", "stuck", "noise", "missing", "stale"] = "bias"
    fault_onset: int = Field(default=120, ge=0)
    fault_duration: int = Field(default=100, ge=1, le=5000)
    fault_magnitude: float = Field(default=20.0, ge=0, le=1000)
    drift_rate: float = Field(default=0.25, ge=0, le=100)
    process_change_onset: int = Field(default=180, ge=0)
    process_change_magnitude: float = Field(default=25.0, ge=0, le=1000)
    stale_interval: int = Field(default=5, ge=1, le=100)
    methods: list[Literal["threshold", "cross_channel", "naive_adaptive", "trust_gate"]] = Field(
        default=["threshold", "cross_channel", "naive_adaptive", "trust_gate"],
        min_length=1,
        max_length=4,
    )


class FirmwareConfigRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario: Literal["normal", "process_change", "drift", "bias", "stuck", "noise", "missing", "stale", "common_mode", "combined"] | None = None
    seed: int | None = Field(default=None, ge=0, le=2_147_483_647)
    sample_interval_ms: int | None = Field(default=None, ge=100, le=3600000)
    fault_type: Literal["none", "drift", "bias", "stuck", "noise", "missing", "stale"] | None = None
    fault_onset: int | None = Field(default=None, ge=0)
    fault_duration: int | None = Field(default=None, ge=1, le=5000)
    fault_magnitude: float | None = Field(default=None, ge=0, le=1000)
    process_change_onset: int | None = Field(default=None, ge=0)
    process_change_magnitude: float | None = Field(default=None, ge=0, le=1000)
    drift_rate: float | None = Field(default=None, ge=0, le=100)


class SerialConnectionRequest(BaseModel):
    port: str | None = Field(default=None, min_length=1, max_length=128)


class SerialCommandRequest(BaseModel):
    action: Literal[
        "LED_ON",
        "LED_OFF",
        "BLINK",
        "SYSTEM_STATUS",
        "START_MONITORING",
        "STOP_MONITORING",
        "REQUEST_TELEMETRY",
    ]


class WifiVoltageCheckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    voltage_v: float = Field(ge=0, le=100_000, allow_inf_nan=False)


class WifiCommandAck(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["ack"]
    request_id: str = Field(min_length=1, max_length=64)
    status: Literal["success", "error"]
    led: Literal["ON", "OFF"]
    fan: Literal["ON", "OFF"]
    monitoring: bool
    voltage_v: float | None = Field(default=None, ge=0, le=100_000, allow_inf_nan=False)
    voltage_accepted: bool | None = None
    detail: str | None = Field(default=None, max_length=200)


class SerialTelemetry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["telemetry"]
    device_id: str = Field(min_length=1, max_length=100)
    timestamp: datetime | None = None
    led_state: Literal["ON", "OFF"]
    fan_state: Literal["ON", "OFF"]
    power_w: float = Field(ge=0, le=100_000, allow_inf_nan=False)
    energy_kwh: float = Field(ge=0, allow_inf_nan=False)
    operating: bool
    data_source: Literal["synthetic"]
    firmware_version: str = Field(min_length=1, max_length=40)
    uptime_seconds: int = Field(ge=0)
    sequence_number: int = Field(ge=0)

    @field_validator("timestamp")
    @classmethod
    def timestamp_must_be_timezone_aware(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return value
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("timestamp must include a timezone")
        return value


class AnomalyTestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenarios: list[Literal[
        "sudden_power_spike",
        "sustained_increase",
        "unexpected_off_schedule",
        "historical_deviation",
    ]] = Field(default=[
        "sudden_power_spike",
        "sustained_increase",
        "unexpected_off_schedule",
        "historical_deviation",
    ], min_length=1, max_length=4)
    samples_per_scenario: int = Field(default=8, ge=1, le=100)


class OptimizationJob(BaseModel):
    model_config = ConfigDict(extra="forbid")

    appliance_id: str = Field(min_length=1, max_length=120)
    power_w: float = Field(gt=0, le=100_000, allow_inf_nan=False)
    duration_slots: int = Field(ge=1, le=48)
    earliest_start: int = Field(ge=0, le=47)
    latest_start: int = Field(ge=0, le=47)
    flexible: bool = True

    @model_validator(mode="after")
    def validate_window(self):
        if self.latest_start < self.earliest_start:
            raise ValueError("latest_start must be >= earliest_start")
        return self


TariffRate = Annotated[float, Field(ge=0, allow_inf_nan=False)]


class OptimizationRequest(BaseModel):
    jobs: list[OptimizationJob] = Field(max_length=20)
    tariffs: list[TariffRate] = Field(min_length=1, max_length=48)
    slot_minutes: int = Field(default=60, gt=0, le=1440)
    peak_penalty_per_kw: float = Field(default=0.01, ge=0, allow_inf_nan=False)
