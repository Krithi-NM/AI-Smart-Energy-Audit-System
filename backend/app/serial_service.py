"""USB serial transport for newline-delimited ESP32 JSON messages."""

from __future__ import annotations

import json
import logging
import queue
import threading
import time
import uuid
from dataclasses import dataclass
from typing import Callable

import serial
from serial.tools import list_ports

logger = logging.getLogger("energy_audit.serial")


@dataclass(frozen=True)
class PortInfo:
    device: str
    description: str
    hardware_id: str


class SerialManager:
    def __init__(
        self,
        on_telemetry: Callable[[dict], dict | None],
        baudrate: int = 115200,
        reconnect_interval: float = 2.0,
    ) -> None:
        self._on_telemetry = on_telemetry
        self._baudrate = baudrate
        self._reconnect_interval = reconnect_interval
        self._lock = threading.RLock()
        self._connect_lock = threading.Lock()
        self._write_lock = threading.Lock()
        self._port: serial.Serial | None = None
        self._selected_port: str | None = None
        self._desired = False
        self._state = "disconnected"
        self._reader: threading.Thread | None = None
        self._pending: dict[str, queue.Queue] = {}
        self._subscribers: set[queue.Queue] = set()
        self._last_message: dict | None = None
        self._last_error: str | None = None
        self._ready_event = threading.Event()

    @staticmethod
    def list_ports() -> list[PortInfo]:
        return [
            PortInfo(item.device, item.description, item.hwid)
            for item in list_ports.comports()
        ]

    @staticmethod
    def auto_detect_port() -> str:
        ports = SerialManager.list_ports()
        known_usb_serial = ("10C4:", "1A86:", "0403:", "303A:")
        candidates = [
            item.device
            for item in ports
            if any(vendor in item.hardware_id.upper() for vendor in known_usb_serial)
        ]
        if len(candidates) == 1:
            return candidates[0]
        if len(ports) == 1:
            return ports[0].device
        if not ports:
            raise RuntimeError("No serial ports are currently available")
        raise RuntimeError("Could not uniquely identify the ESP32; select a COM port manually")

    def status(self) -> dict:
        with self._lock:
            is_open = self._port is not None and self._port.is_open
            return {
                "status": "connected" if is_open else self._state,
                "connected": is_open,
                "port": self._selected_port,
                "baud_rate": self._baudrate,
                "last_error": self._last_error,
                "last_message": self._last_message,
            }

    def connect(self, port: str | None) -> dict:
        with self._connect_lock:
            return self._connect(port)

    def _connect(self, port: str | None) -> dict:
        selected = port.strip() if port else self.auto_detect_port()
        if not selected or len(selected) > 128:
            raise ValueError("A valid COM port must be selected")
        with self._lock:
            if self._port is not None and self._port.is_open and self._selected_port == selected:
                return self.status()
        self.disconnect()
        with self._lock:
            self._selected_port = selected
            self._desired = True
            self._state = "connecting"
            self._last_error = None
            self._ready_event.clear()
        try:
            self._open_port()
        except (serial.SerialException, OSError) as exc:
            with self._lock:
                self._desired = False
                self._selected_port = None
                self._state = "disconnected"
                self._last_error = str(exc)
            raise RuntimeError(f"Could not open {selected}: {exc}") from exc
        with self._lock:
            self._reader = threading.Thread(
                target=self._reader_loop,
                name="esp32-serial-reader",
                daemon=True,
            )
            self._reader.start()
        if not self._ready_event.wait(timeout=5.0):
            self.disconnect()
            raise RuntimeError(f"{selected} opened, but no ESP32 ready frame was received")
        self._publish({"type": "connection", **self.status()})
        return self.status()

    def disconnect(self) -> dict:
        with self._lock:
            self._desired = False
            port = self._port
            reader = self._reader
            self._port = None
            self._selected_port = None
            self._state = "disconnected"
            self._reader = None
            self._ready_event.clear()
            if port is not None:
                try:
                    port.close()
                except (serial.SerialException, OSError):
                    logger.exception("Failed to close ESP32 serial port")
            for pending in self._pending.values():
                try:
                    pending.put_nowait({"type": "error", "detail": "Serial connection was closed"})
                except queue.Full:
                    logger.debug("Pending command already has a response")
        if reader is not None and reader is not threading.current_thread():
            reader.join(timeout=1.0)
        result = self.status()
        self._publish({"type": "connection", **result})
        return result

    def send_command(self, action: str, timeout: float = 5.0) -> dict:
        request_id = uuid.uuid4().hex
        response_queue: queue.Queue = queue.Queue(maxsize=1)
        with self._lock:
            port = self._port
            if port is None or not port.is_open or not self._desired:
                raise RuntimeError("ESP32 is not connected")
            self._pending[request_id] = response_queue
        try:
            payload = json.dumps({
                "type": "command",
                "action": action,
                "request_id": request_id,
            }, separators=(",", ":")).encode("utf-8") + b"\n"
            with self._write_lock:
                port.write(payload)
                port.flush()
            try:
                response = response_queue.get(timeout=timeout)
            except queue.Empty as exc:
                raise TimeoutError(f"ESP32 did not acknowledge {action} within {timeout:g} seconds") from exc
            if response.get("type") == "error":
                raise RuntimeError(response.get("detail", "Serial connection failed"))
            return response
        except (serial.SerialException, OSError) as exc:
            raise RuntimeError(f"Serial command failed: {exc}") from exc
        finally:
            with self._lock:
                self._pending.pop(request_id, None)

    def subscribe(self) -> queue.Queue:
        subscriber: queue.Queue = queue.Queue(maxsize=100)
        with self._lock:
            self._subscribers.add(subscriber)
        return subscriber

    def unsubscribe(self, subscriber: queue.Queue) -> None:
        with self._lock:
            self._subscribers.discard(subscriber)

    def _open_port(self) -> None:
        with self._lock:
            selected = self._selected_port
            if not self._desired or not selected:
                return
            self._state = "connecting"
        opened = serial.Serial(selected, self._baudrate, timeout=0.25, write_timeout=2)
        with self._lock:
            if not self._desired:
                opened.close()
                return
            old_port = self._port
            self._port = opened
            self._state = "connected"
            self._last_error = None
        if old_port is not None and old_port is not opened:
            old_port.close()
        logger.info("Connected to ESP32 serial port %s", selected)

    def _reader_loop(self) -> None:
        while True:
            with self._lock:
                if not self._desired:
                    break
                port = self._port
                selected = self._selected_port
            if port is None:
                try:
                    self._open_port()
                    self._publish({"type": "connection", **self.status()})
                    port = self._port
                except (serial.SerialException, OSError) as exc:
                    with self._lock:
                        self._state = "reconnecting"
                        self._last_error = str(exc)
                    time.sleep(self._reconnect_interval)
                    continue
            try:
                raw = port.readline()
                if not raw:
                    continue
                message = json.loads(raw.decode("utf-8").strip())
                if not isinstance(message, dict):
                    raise ValueError("Serial JSON frame must be an object")
                self._handle_message(message)
            except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
                logger.warning("Ignoring invalid ESP32 serial frame: %s", exc)
                self._publish({"type": "serial_error", "detail": str(exc)})
            except (serial.SerialException, OSError) as exc:
                logger.warning("ESP32 serial connection %s was interrupted: %s", selected, exc)
                with self._lock:
                    if self._port is port:
                        self._port = None
                    if self._desired:
                        self._state = "reconnecting"
                        self._last_error = str(exc)
                try:
                    port.close()
                except (serial.SerialException, OSError):
                    logger.debug("Serial port already closed")
                self._publish({"type": "connection", **self.status()})
                time.sleep(self._reconnect_interval)
        logger.debug("ESP32 serial reader stopped")

    def _handle_message(self, message: dict) -> None:
        with self._lock:
            self._last_message = message
        if message.get("type") == "ready":
            self._ready_event.set()
            self._publish(message)
            return
        if message.get("type") == "ack":
            request_id = message.get("request_id")
            if isinstance(request_id, str):
                with self._lock:
                    pending = self._pending.get(request_id)
                if pending is not None:
                    try:
                        pending.put_nowait(message)
                    except queue.Full:
                        logger.debug("Duplicate acknowledgement for request %s", request_id)
            self._publish(message)
            return
        if message.get("type") == "telemetry":
            try:
                persisted = self._on_telemetry(message)
                if persisted is not None:
                    message["database_record"] = persisted
            except Exception:
                logger.exception("Could not persist ESP32 telemetry")
                self._publish({"type": "telemetry_error", "detail": "Telemetry failed validation or persistence"})
                return
        self._publish(message)

    def _publish(self, message: dict) -> None:
        with self._lock:
            subscribers = list(self._subscribers)
        for subscriber in subscribers:
            try:
                subscriber.put_nowait(message)
            except queue.Full:
                try:
                    subscriber.get_nowait()
                    subscriber.put_nowait(message)
                except (queue.Empty, queue.Full):
                    logger.debug("Dropping a WebSocket event for a slow subscriber")
