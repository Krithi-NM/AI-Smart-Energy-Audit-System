#include <ArduinoJson.h>
#include <HTTPClient.h>
#include <WiFi.h>
#include <math.h>

constexpr uint32_t SERIAL_BAUD_RATE = 115200;
constexpr uint8_t LED_PIN = 2;
constexpr uint8_t LED_ON_LEVEL = HIGH;
constexpr uint8_t LED_OFF_LEVEL = LOW;
constexpr uint32_t TELEMETRY_INTERVAL_MS = 10000;
constexpr uint32_t COMMAND_POLL_INTERVAL_MS = 500;
constexpr size_t INPUT_BUFFER_SIZE = 512;
constexpr float MIN_ACCEPTED_VOLTAGE_V = 220.0f;
constexpr float MAX_ACCEPTED_VOLTAGE_V = 240.0f;

const char *DEVICE_ID = "ESP32-DEVKIT-001";
const char *FIRMWARE_VERSION = "2.0.0-wifi";
const char *WIFI_SSID = "5108";
const char *WIFI_PASSWORD = "krithiiii";
const char *BACKEND_BASE_URL = "http://10.37.226.25:8000";

char inputBuffer[INPUT_BUFFER_SIZE];
size_t inputLength = 0;
bool inputOverflow = false;
bool ledOn = false;
bool fanOn = true;
bool monitoring = true;
bool blinkActive = false;
bool blinkOutputOn = false;
uint8_t blinkTransitionsRemaining = 0;
bool wifiWasConnected = false;
uint32_t lastBlinkMs = 0;
uint32_t lastTelemetryMs = 0;
uint32_t previousWifiSampleMs = 0;
uint32_t previousSerialSampleMs = 0;
uint32_t lastCommandPollMs = 0;
uint32_t lastWifiRetryMs = 0;
uint32_t sequenceNumber = 0;
String lastHandledRequestId;
String lastAcknowledgement;

void sendDocument(JsonDocument &document) {
  serializeJson(document, Serial);
  Serial.println();
}

void sendAck(const char *requestId, const char *status, const char *detail = nullptr) {
  StaticJsonDocument<256> response;
  response["type"] = "ack";
  response["request_id"] = requestId;
  response["status"] = status;
  response["led"] = ledOn ? "ON" : "OFF";
  response["fan"] = fanOn ? "ON" : "OFF";
  response["monitoring"] = monitoring;
  if (detail != nullptr) {
    response["detail"] = detail;
  }
  sendDocument(response);
}

void sendWifiStatus(const char *state) {
  StaticJsonDocument<192> status;
  status["type"] = "wifi_status";
  status["state"] = state;
  status["wifi_status_code"] = static_cast<int>(WiFi.status());
  if (WiFi.status() == WL_CONNECTED) {
    status["ip"] = WiFi.localIP().toString();
    status["rssi_dbm"] = WiFi.RSSI();
  }
  sendDocument(status);
}

void updateLed() {
  const bool outputOn = blinkActive ? blinkOutputOn : ledOn;
  digitalWrite(LED_PIN, outputOn ? LED_ON_LEVEL : LED_OFF_LEVEL);
}

void startBlink() {
  blinkActive = true;
  blinkOutputOn = false;
  blinkTransitionsRemaining = 6;
  lastBlinkMs = millis();
  updateLed();
}

void updateBlink() {q
  if (!blinkActive || millis() - lastBlinkMs < 180) {
    return;
  }
  lastBlinkMs = millis();
  blinkOutputOn = !blinkOutputOn;
  if (--blinkTransitionsRemaining == 0) {
    blinkActive = false;
  }
  updateLed();
}

float syntheticPowerW(const char *appliance, uint32_t nowMs, bool &operating) {
  const uint32_t hour = (nowMs / 3600000UL) % 24;
  if (strcmp(appliance, "FAN") == 0) {
    operating = hour >= 8 && hour < 23 && (nowMs / 30000UL) % 5 != 0;
    return operating ? 48.0f + 2.0f * sinf(static_cast<float>(nowMs) / 7000.0f) : 0.6f;
  }
  if (strcmp(appliance, "REFRIGERATOR") == 0) {
    operating = (nowMs / 60000UL) % 4 != 0;
    return operating ? 105.0f + 4.0f * sinf(static_cast<float>(nowMs) / 9000.0f) : 1.8f;
  }
  operating = hour >= 18 && hour < 23;
  return operating ? 72.0f : 0.2f;
}

bool postWifiJson(const String &url, const String &payload) {
  if (WiFi.status() != WL_CONNECTED) {
    StaticJsonDocument<192> result;
    result["type"] = "wifi_http";
    result["url"] = url;
    result["success"] = false;
    result["error"] = "wifi_disconnected";
    sendDocument(result);
    return false;
  }
  WiFiClient client;
  HTTPClient http;
  http.setTimeout(1800);
  if (!http.begin(client, url)) {
    StaticJsonDocument<192> result;
    result["type"] = "wifi_http";
    result["url"] = url;
    result["success"] = false;
    result["error"] = "http_begin_failed";
    sendDocument(result);
    return false;
  }
  http.addHeader("Content-Type", "application/json");
  const int statusCode = http.POST(payload);
  StaticJsonDocument<384> result;
  result["type"] = "wifi_http";
  result["url"] = url;
  result["status_code"] = statusCode;
  result["success"] = statusCode >= 200 && statusCode < 300;
  if (statusCode < 200 || statusCode >= 300) {
    result["response"] = http.getString().substring(0, 120);
  }
  sendDocument(result);
  http.end();
  return statusCode >= 200 && statusCode < 300;
}

void sendWifiTelemetry() {
  if (WiFi.status() != WL_CONNECTED) {
    return;
  }
  const uint32_t nowMs = millis();
  const uint32_t elapsedMs = previousWifiSampleMs == 0
      ? TELEMETRY_INTERVAL_MS
      : nowMs - previousWifiSampleMs;
  const uint32_t boundedElapsedMs = elapsedMs > 3600000UL ? 3600000UL : elapsedMs;
  const char *appliances[] = {"FAN", "REFRIGERATOR", "LIGHTING"};
  const char *categories[] = {"fan", "refrigerator", "lighting"};

  for (size_t index = 0; index < 3; index++) {
    bool operating = false;
    const float powerW = syntheticPowerW(appliances[index], nowMs, operating);
    StaticJsonDocument<384> telemetry;
    telemetry["device_id"] = DEVICE_ID;
    telemetry["appliance_id"] = String(DEVICE_ID) + "-" + appliances[index];
    telemetry["appliance_category"] = categories[index];
    telemetry["source"] = "esp32_firmware_generated";
    telemetry["power_w"] = powerW;
    telemetry["energy_kwh"] = powerW * static_cast<float>(boundedElapsedMs) / 3600000000.0f;
    telemetry["operating"] = operating;
    telemetry["is_anomaly"] = false;
    telemetry["uptime_seconds"] = nowMs / 1000;
    telemetry["wifi_rssi_dbm"] = WiFi.RSSI();
    telemetry["firmware_version"] = FIRMWARE_VERSION;
    telemetry["status"] = "online";
    telemetry["sequence_number"] = sequenceNumber++;
    String payload;
    serializeJson(telemetry, payload);
    postWifiJson(String(BACKEND_BASE_URL) + "/api/iot/telemetry", payload);
  }
  previousWifiSampleMs = nowMs;
}

void sendSerialTelemetry() {
  const uint32_t nowMs = millis();
  bool operating = false;
  const float powerW = syntheticPowerW("FAN", nowMs, operating);
  const uint32_t elapsedMs = previousSerialSampleMs == 0
      ? TELEMETRY_INTERVAL_MS
      : nowMs - previousSerialSampleMs;
  const uint32_t boundedElapsedMs = elapsedMs > 3600000UL ? 3600000UL : elapsedMs;
  const float reportedPowerW = fanOn ? powerW : (ledOn ? 0.2f : 0.0f);

  StaticJsonDocument<384> telemetry;
  telemetry["type"] = "telemetry";
  telemetry["device_id"] = DEVICE_ID;
  telemetry["led_state"] = ledOn ? "ON" : "OFF";
  telemetry["fan_state"] = fanOn ? "ON" : "OFF";
  telemetry["power_w"] = reportedPowerW;
  telemetry["energy_kwh"] = reportedPowerW * static_cast<float>(boundedElapsedMs) / 3600000000.0f;
  telemetry["operating"] = operating && fanOn;
  telemetry["data_source"] = "synthetic";
  telemetry["firmware_version"] = FIRMWARE_VERSION;
  telemetry["uptime_seconds"] = nowMs / 1000;
  telemetry["sequence_number"] = sequenceNumber++;
  sendDocument(telemetry);
  previousSerialSampleMs = nowMs;
}

void executeCommand(const char *action, const char *requestId) {
  if (strcmp(action, "LED_ON") == 0) {
    blinkActive = false;
    ledOn = true;
    updateLed();
    sendAck(requestId, "success");
  } else if (strcmp(action, "LED_OFF") == 0) {
    blinkActive = false;
    ledOn = false;
    updateLed();
    sendAck(requestId, "success");
  } else if (strcmp(action, "BLINK") == 0) {
    startBlink();
    sendAck(requestId, "success");
  } else if (strcmp(action, "SYSTEM_STATUS") == 0 ||
             strcmp(action, "GET_SYSTEM_STATUS") == 0) {
    sendAck(requestId, "success");
  } else if (strcmp(action, "START_MONITORING") == 0) {
    monitoring = true;
    lastTelemetryMs = millis();
    sendAck(requestId, "success");
  } else if (strcmp(action, "STOP_MONITORING") == 0) {
    monitoring = false;
    sendAck(requestId, "success");
  } else if (strcmp(action, "REQUEST_TELEMETRY") == 0) {
    sendAck(requestId, "success");
    sendSerialTelemetry();
    sendWifiTelemetry();
  } else {
    sendAck(requestId, "error", "unsupported_action");
  }
}

void processSerialLine() {
  inputBuffer[inputLength] = '\0';
  StaticJsonDocument<512> command;
  const DeserializationError error = deserializeJson(command, inputBuffer);
  if (error) {
    StaticJsonDocument<160> response;
    response["type"] = "error";
    response["status"] = "error";
    response["detail"] = "invalid_json";
    sendDocument(response);
  } else {
    const char *type = command["type"] | "";
    const char *requestId = command["request_id"] | "";
    if (strcmp(type, "command") == 0 && requestId[0] != '\0') {
      executeCommand(command["action"] | "", requestId);
    }
  }
  inputLength = 0;
  inputOverflow = false;
}

void handleWifiCommand(const JsonDocument &command) {
  const char *type = command["type"] | "";
  const char *requestId = command["request_id"] | "";
  const char *action = command["action"] | "";
  if (strcmp(type, "command") != 0 || requestId[0] == '\0') {
    return;
  }

  if (lastHandledRequestId == requestId && lastAcknowledgement.length() > 0) {
    postWifiJson(
        String(BACKEND_BASE_URL) + "/api/iot/" + DEVICE_ID + "/commands/ack",
        lastAcknowledgement);
    return;
  }

  StaticJsonDocument<256> response;
  response["type"] = "ack";
  response["request_id"] = requestId;
  if (strcmp(action, "LED_ON") == 0) {
    blinkActive = false;
    ledOn = true;
    updateLed();
    response["status"] = "success";
  } else if (strcmp(action, "LED_OFF") == 0) {
    blinkActive = false;
    ledOn = false;
    updateLed();
    response["status"] = "success";
  } else if (strcmp(action, "BLINK") == 0) {
    startBlink();
    response["status"] = "success";
  } else if (strcmp(action, "CHECK_VOLTAGE") == 0) {
    blinkActive = false;
    ledOn = false;
    updateLed();
    if (!command["voltage_v"].is<float>()) {
      response["status"] = "error";
      response["detail"] = "invalid_voltage";
    } else {
      const float voltageV = command["voltage_v"].as<float>();
      const bool accepted = isfinite(voltageV) &&
          voltageV >= MIN_ACCEPTED_VOLTAGE_V &&
          voltageV <= MAX_ACCEPTED_VOLTAGE_V;
      response["status"] = "success";
      response["voltage_v"] = voltageV;
      response["voltage_accepted"] = accepted;
      response["detail"] = accepted ? "voltage_accepted" : "voltage_rejected";
      if (accepted) {
        startBlink();
      }
    }
  } else if (strcmp(action, "SYSTEM_STATUS") == 0) {
    response["status"] = "success";
  } else if (strcmp(action, "START_MONITORING") == 0) {
    monitoring = true;
    lastTelemetryMs = millis();
    response["status"] = "success";
  } else if (strcmp(action, "STOP_MONITORING") == 0) {
    monitoring = false;
    response["status"] = "success";
  } else if (strcmp(action, "REQUEST_TELEMETRY") == 0) {
    response["status"] = "success";
    lastTelemetryMs = millis() - TELEMETRY_INTERVAL_MS;
  } else {
    response["status"] = "error";
    response["detail"] = "unsupported_action";
  }
  response["led"] = ledOn ? "ON" : "OFF";
  response["fan"] = fanOn ? "ON" : "OFF";
  response["monitoring"] = monitoring;
  lastHandledRequestId = requestId;
  serializeJson(response, lastAcknowledgement);
  postWifiJson(
      String(BACKEND_BASE_URL) + "/api/iot/" + DEVICE_ID + "/commands/ack",
      lastAcknowledgement);
}

void pollWifiCommand() {
  if (WiFi.status() != WL_CONNECTED) {
    return;
  }
  WiFiClient client;
  HTTPClient http;
  http.setTimeout(1800);
  const String url = String(BACKEND_BASE_URL) + "/api/iot/" + DEVICE_ID + "/commands/next";
  if (!http.begin(client, url)) {
    return;
  }
  const int statusCode = http.GET();
  String responseBody;
  if (statusCode == HTTP_CODE_OK) {
    responseBody = http.getString();
  }
  http.end();
  if (statusCode == HTTP_CODE_OK) {
    StaticJsonDocument<384> command;
    const DeserializationError error = deserializeJson(command, responseBody);
    if (!error) {
      handleWifiCommand(command);
    }
  }
}

void connectWifi() {
  if (WiFi.status() == WL_CONNECTED) {
    return;
  }
  if (strcmp(WIFI_SSID, "YOUR_WIFI_SSID") == 0) {
    sendWifiStatus("not_configured");
    lastWifiRetryMs = millis();
    return;
  }
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  lastWifiRetryMs = millis();
  sendWifiStatus("connecting");
}

void setup() {
  Serial.begin(SERIAL_BAUD_RATE);
  pinMode(LED_PIN, OUTPUT);
  updateLed();
  delay(100);

  StaticJsonDocument<192> ready;
  ready["type"] = "ready";
  ready["device_id"] = DEVICE_ID;
  ready["firmware_version"] = FIRMWARE_VERSION;
  ready["baud_rate"] = SERIAL_BAUD_RATE;
  ready["led_pin"] = LED_PIN;
  ready["data_source"] = "synthetic";
  sendDocument(ready);
  connectWifi();
}

void loop() {
  while (Serial.available() > 0) {
    const char value = static_cast<char>(Serial.read());
    if (value == '\n') {
      if (!inputOverflow && inputLength > 0) {
        processSerialLine();
      } else {
        inputLength = 0;
        inputOverflow = false;
      }
    } else if (value != '\r') {
      if (inputLength + 1 < INPUT_BUFFER_SIZE) {
        inputBuffer[inputLength++] = value;
      } else {
        inputOverflow = true;
      }
    }
  }

  const uint32_t nowMs = millis();
  updateBlink();
  const bool wifiConnected = WiFi.status() == WL_CONNECTED;
  if (wifiConnected != wifiWasConnected) {
    sendWifiStatus(wifiConnected ? "connected" : "disconnected");
    wifiWasConnected = wifiConnected;
  }
  if (!wifiConnected && nowMs - lastWifiRetryMs >= 10000) {
    connectWifi();
  }
  if (WiFi.status() == WL_CONNECTED && nowMs - lastCommandPollMs >= COMMAND_POLL_INTERVAL_MS) {
    lastCommandPollMs = nowMs;
    pollWifiCommand();
  }
  if (monitoring && nowMs - lastTelemetryMs >= TELEMETRY_INTERVAL_MS) {
    lastTelemetryMs = nowMs;
    sendSerialTelemetry();
    sendWifiTelemetry();
  }
}
