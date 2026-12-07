#include <WiFi.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include "secrets.h"

#define LED_PIN 23

const char* MQTT_TOPIC = "iot/device/command/physical/esp32";
WiFiClient wifiClient;
PubSubClient mqtt(wifiClient);

void reportDecision(const char* decision, const char* reason,
                    unsigned long startUs, const char* command = nullptr) {
  if (strcmp(decision, "ACCEPTED") == 0 && command != nullptr) {
    Serial.print("ACCEPTED | command=");
    Serial.println(command);
  } else {
    Serial.print("REJECTED | reason=");
    Serial.println(reason);
  }
  Serial.print("DEVICE STATE: ");
  Serial.println(digitalRead(LED_PIN) == HIGH ? "ON" : "OFF");
  Serial.print("Processing time (us): ");
  Serial.println(micros() - startUs);
}

void onMessage(char* topic, byte* payload, unsigned int length) {
  const unsigned long startUs = micros();

  if (strcmp(topic, MQTT_TOPIC) != 0) {
    reportDecision("REJECTED", "invalid_topic", startUs);
    return;
  }
  if (length == 0 || length > 512) {
    reportDecision("REJECTED", "invalid_payload_size", startUs);
    return;
  }

  JsonDocument doc;
  if (deserializeJson(doc, payload, length) || !doc.is<JsonObject>()) {
    reportDecision("REJECTED", "invalid_json", startUs);
    return;
  }

  const char* command = doc["command"] | "";
  if (strcmp(command, "DEVICE_ON") == 0) {
    digitalWrite(LED_PIN, HIGH);
    reportDecision("ACCEPTED", "command_executed", startUs, "DEVICE_ON");
  } else if (strcmp(command, "DEVICE_OFF") == 0) {
    digitalWrite(LED_PIN, LOW);
    reportDecision("ACCEPTED", "command_executed", startUs, "DEVICE_OFF");
  } else {
    reportDecision("REJECTED", "unknown_command", startUs);
  }
}

void connectWiFi() {
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.print("Connecting to Wi-Fi");
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println("\nWi-Fi CONNECTED");
  Serial.println(WiFi.localIP());
}

void setup() {
  Serial.begin(115200);
  pinMode(LED_PIN, OUTPUT);
  digitalWrite(LED_PIN, LOW);
  connectWiFi();
  mqtt.setServer(MQTT_SERVER, 1883);
  mqtt.setCallback(onMessage);
  mqtt.setBufferSize(768);
}

void loop() {
  if (WiFi.status() != WL_CONNECTED) connectWiFi();
  if (!mqtt.connected()) {
    Serial.print("Connecting to MQTT...");
    if (mqtt.connect("ESP32_Physical_Baseline")) {
      Serial.println("CONNECTED");
      mqtt.subscribe(MQTT_TOPIC, 0);
    } else {
      Serial.print("FAILED, state=");
      Serial.println(mqtt.state());
      delay(3000);
    }
  }
  mqtt.loop();
}
