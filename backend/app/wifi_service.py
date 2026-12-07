"""Acknowledged command delivery for ESP32 devices connected over Wi-Fi."""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field


@dataclass
class PendingCommand:
    payload: dict
    event: threading.Event = field(default_factory=threading.Event)
    acknowledgement: dict | None = None


class WifiCommandBroker:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._pending: dict[str, dict[str, PendingCommand]] = {}

    def send_command(
        self,
        device_id: str,
        action: str,
        timeout: float = 8.0,
        voltage_v: float | None = None,
    ) -> dict:
        request_id = uuid.uuid4().hex
        payload: dict[str, str | float] = {
            "type": "command",
            "action": action,
            "request_id": request_id,
        }
        if voltage_v is not None:
            payload["voltage_v"] = voltage_v
        pending = PendingCommand(payload)
        with self._lock:
            self._pending.setdefault(device_id, {})[request_id] = pending
        try:
            if not pending.event.wait(timeout):
                raise TimeoutError(
                    f"ESP32 did not acknowledge {action} within {timeout:g} seconds"
                )
            if pending.acknowledgement is None:
                raise RuntimeError("ESP32 command acknowledgement was not recorded")
            return pending.acknowledgement
        finally:
            with self._lock:
                device_commands = self._pending.get(device_id)
                if device_commands is not None:
                    device_commands.pop(request_id, None)
                    if not device_commands:
                        self._pending.pop(device_id, None)

    def next_command(self, device_id: str) -> dict | None:
        with self._lock:
            commands = self._pending.get(device_id, {})
            return next(
                (command.payload for command in commands.values()
                 if not command.event.is_set()),
                None,
            )

    def acknowledge(self, device_id: str, acknowledgement: dict) -> bool:
        request_id = acknowledgement["request_id"]
        with self._lock:
            pending = self._pending.get(device_id, {}).get(request_id)
            if pending is None or pending.event.is_set():
                return False
            pending.acknowledgement = acknowledgement
            pending.event.set()
            return True
