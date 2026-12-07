# ESP32 DevKit V1 Wi-Fi Integration

## Scope

The energy audit runs in the existing FastAPI/React software. The ESP32 is a Wi-Fi telemetry source and bidirectional communication demonstration; it does not measure voltage, current, or real appliance power. Firmware-generated fan, refrigerator, and lighting readings are explicitly labelled synthetic and are stored with the existing audit readings.

## Configure and flash

1. Install ESP32 board support in Arduino IDE and select **ESP32 Dev Module** (or the matching DevKit V1 board).
2. Install the **ArduinoJson** library.
3. Open `iot/hardware/energy-monitor/energy-monitor.ino`.
4. Set `WIFI_SSID`, `WIFI_PASSWORD`, and `BACKEND_BASE_URL` to the Wi-Fi network and the laptop's private LAN IPv4 address, for example `http://192.168.1.10:8000`.
5. Connect the laptop and ESP32 to the same reachable network. Flash the sketch over USB. GPIO 2 is the default onboard LED pin.

## Start the application

Start FastAPI so it accepts connections from the ESP32:

```powershell
cd .\backend
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Allow inbound access to port 8000 on the trusted private network if the laptop firewall prompts. Do not use `127.0.0.1` for the device's backend URL: that address refers to the ESP32 itself. Start the frontend as described in the repository README and open its dashboard.

## Data and command flow

- Every ten seconds the firmware posts separate synthetic appliance readings to `POST /api/iot/telemetry`. The backend stores them as `esp32_firmware_generated`; existing analytics, estimated cost, anomaly detection, forecasts, and recommendations consume the same readings.
- The dashboard automatically lists devices registered by `esp32_firmware_generated` telemetry; no USB or COM port is needed for Wi-Fi control. A device appears after its first successful telemetry post and is considered online while its latest report is recent. This is protocol-based discovery, not a scan of every client on the Wi-Fi network; devices must send telemetry to this backend.
- The firmware polls `GET /api/iot/{device_id}/commands/next` for dashboard commands and posts the outcome to `POST /api/iot/{device_id}/commands/ack`.
- The dashboard waits for the matching acknowledgement. If it does not arrive before timeout or the device has stopped reporting, the dashboard shows that the ESP32 is not responding.
- **Blink LED · communication demo** provides visible proof of a backend-to-device command. LED control is not the energy audit.
- The existing optional USB serial controls remain available. Voltage and current are null for both transports.

If Wi-Fi data is not appearing, verify the SSID/password and backend URL in the sketch, confirm the laptop and board are on the same network, and allow inbound backend traffic through the laptop firewall. Confirm that the firmware is posting telemetry and note the device ID it sends; the dashboard uses that ID for subsequent commands.
