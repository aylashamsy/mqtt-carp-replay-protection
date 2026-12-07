#include <WiFi.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <Preferences.h>
#include <mbedtls/md.h>
#include <time.h>
#include <ctype.h>
#include "secrets.h"

// Experiment firmware: 60-second timestamp window, persistent nonce cache.
// Uses the same authenticated protocol as src/security.py.
#define LED_PIN 23
const char* MQTT_TOPIC = "iot/device/command/physical/esp32";
// Diagnostic-only topic: subscribed to prove callback rejects messages it receives.
const char* TEST_ALTERNATE_TOPIC = "iot/device/command/physical/esp32/alternate";
const long MAX_MESSAGE_AGE = 60;
const int MAX_NONCES = 64;
const char* NVS_NAMESPACE = "replay-nvs-v1";

WiFiClient wifiClient;
PubSubClient mqtt(wifiClient);
Preferences prefs;
unsigned char secretKey[32];

struct NonceEntry {
  String nonce;
  unsigned long expiresAt = 0;
};
NonceEntry entries[MAX_NONCES];

bool loadSecret() {
  if (strlen(HMAC_KEY_HEX) != 64) return false;
  for (int i = 0; i < 32; ++i) {
    char pair[3] = { HMAC_KEY_HEX[i * 2], HMAC_KEY_HEX[i * 2 + 1], '\0' };
    if (!isxdigit((unsigned char)pair[0]) || !isxdigit((unsigned char)pair[1])) return false;
    secretKey[i] = (unsigned char)strtoul(pair, nullptr, 16);
  }
  return true;
}

bool validNonce(const String& nonce) {
  if (nonce.length() != 36) return false;
  for (int i = 0; i < 36; ++i) {
    char c = nonce[i];
    if (i == 8 || i == 13 || i == 18 || i == 23) {
      if (c != '-') return false;
    } else if (!isxdigit((unsigned char)c)) return false;
  }
  return true;
}

String canonicalMessage(const String& command, const String& nonce, unsigned long timestamp) {
  String result;
  result.reserve(256);
  result += "{\"command\":\"";
  result += command;
  result += "\",\"device_id\":\"device_001\",\"nonce\":\"";
  result += nonce;
  result += "\",\"publisher_id\":\"trusted_controller\",\"timestamp\":";
  result += String(timestamp);
  result += ",\"topic\":\"";
  result += MQTT_TOPIC;
  result += "\"}";
  return result;
}

String calculateHmac(const String& data) {
  unsigned char digest[32];
  const mbedtls_md_info_t* info = mbedtls_md_info_from_type(MBEDTLS_MD_SHA256);
  if (info == nullptr) return "";
  if (mbedtls_md_hmac(info, secretKey, sizeof(secretKey),
      (const unsigned char*)data.c_str(), data.length(), digest) != 0) return "";
  char hex[65];
  for (int i = 0; i < 32; ++i) snprintf(hex + 2 * i, 3, "%02x", digest[i]);
  hex[64] = '\0';
  return String(hex);
}

bool secureEqual(const String& a, const String& b) {
  if (a.length() != 64 || b.length() != 64) return false;
  unsigned char difference = 0;
  for (int i = 0; i < 64; ++i) difference |= (unsigned char)(a[i] ^ b[i]);
  return difference == 0;
}

String slotKey(int slot) {
  char key[12];
  snprintf(key, sizeof(key), "nonce%02d", slot);
  return String(key);
}

// NVS is opened once, and a nonce plus expiry is saved as one string value.
// Store before actuating the LED. If persistence fails, reject (fail closed).
// Expired slots can be overwritten, but unexpired records are never evicted.
void loadNonceCache() {
  time_t now = time(nullptr);
  int active = 0;
  for (int i = 0; i < MAX_NONCES; ++i) {
    String saved = prefs.getString(slotKey(i).c_str(), "");
    int separator = saved.indexOf('|');
    if (separator <= 0) continue;
    String expiryText = saved.substring(0, separator);
    String nonce = saved.substring(separator + 1);
    unsigned long expiry = strtoul(expiryText.c_str(), nullptr, 10);
    if (validNonce(nonce) && expiry >= (unsigned long)now) {
      entries[i].nonce = nonce;
      entries[i].expiresAt = expiry;
      ++active;
    }
  }
  Serial.print("NVS_ACTIVE_NONCES: ");
  Serial.println(active);
}

// -2=duplicate, -1=full, otherwise index of available slot.
int findSlot(const String& nonce, unsigned long now) {
  int freeSlot = -1;
  for (int i = 0; i < MAX_NONCES; ++i) {
    if (entries[i].nonce.length() && entries[i].expiresAt < now) {
      entries[i].nonce = "";
      entries[i].expiresAt = 0;
    }
    if (entries[i].nonce == nonce) return -2;
    if (freeSlot < 0 && entries[i].nonce.isEmpty()) freeSlot = i;
  }
  return freeSlot;
}

void reject(const char* reason, unsigned long start) {
  Serial.print("REJECTED | reason="); Serial.println(reason);
  Serial.print("DEVICE STATE: "); Serial.println(digitalRead(LED_PIN) ? "ON" : "OFF");
  Serial.print("Processing time (us): "); Serial.println(micros() - start);
}

void onMessage(char* topic, byte* payload, unsigned int length) {
  unsigned long start = micros();
  if (strcmp(topic, MQTT_TOPIC) != 0) { reject("invalid_topic", start); return; }
  if (length == 0 || length > 512) { reject("invalid_payload_size", start); return; }
  JsonDocument doc;
  if (deserializeJson(doc, payload, length)) { reject("invalid_json", start); return; }
  if (!doc["command"].is<const char*>() || !doc["device_id"].is<const char*>() ||
      !doc["publisher_id"].is<const char*>() || !doc["nonce"].is<const char*>() ||
      !doc["tag"].is<const char*>() || !doc["timestamp"].is<unsigned long>()) {
    reject("invalid_fields", start); return;
  }
  String command = doc["command"].as<String>();
  String device = doc["device_id"].as<String>();
  String publisher = doc["publisher_id"].as<String>();
  String nonce = doc["nonce"].as<String>();
  String tag = doc["tag"].as<String>();
  unsigned long timestamp = doc["timestamp"].as<unsigned long>();
  if ((command != "DEVICE_ON" && command != "DEVICE_OFF") ||
      device != "device_001" || publisher != "trusted_controller" || !validNonce(nonce)) {
    reject("invalid_fields", start); return;
  }
  String expected = calculateHmac(canonicalMessage(command, nonce, timestamp));
  if (!secureEqual(tag, expected)) { reject("invalid_hmac", start); return; }
  time_t now = time(nullptr);
  long long age = (long long)now - (long long)timestamp;
  if (now < 1700000000 || age < 0 || age > MAX_MESSAGE_AGE) {
    reject("timestamp_out_of_range", start); return;
  }
  int slot = findSlot(nonce, (unsigned long)now);
  if (slot == -2) { reject("duplicate_nonce", start); return; }
  if (slot == -1) { reject("nonce_cache_full", start); return; }

  // Persist nonce and expiry in NVS BEFORE executing a command.
  unsigned long expiry = timestamp + MAX_MESSAGE_AGE;
  String record = String(expiry) + "|" + nonce;
  if (prefs.putString(slotKey(slot).c_str(), record) != record.length()) {
    reject("nvs_write_failed", start);
    return;
  }
  entries[slot].nonce = nonce;
  entries[slot].expiresAt = expiry;
  digitalWrite(LED_PIN, command == "DEVICE_ON" ? HIGH : LOW);
  Serial.print("ACCEPTED | command="); Serial.println(command);
  Serial.print("DEVICE STATE: "); Serial.println(digitalRead(LED_PIN) ? "ON" : "OFF");
  Serial.print("Processing time (us): "); Serial.println(micros() - start);
}

void connectWiFi() {
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.print("Connecting to Wi-Fi");
  while (WiFi.status() != WL_CONNECTED) { delay(500); Serial.print("."); }
  Serial.println("\nWi-Fi CONNECTED");
  Serial.println(WiFi.localIP());
}

void setup() {
  Serial.begin(115200);
  pinMode(LED_PIN, OUTPUT);
  digitalWrite(LED_PIN, LOW);
  if (!loadSecret()) {
    Serial.println("ERROR: Invalid HMAC key");
    while (true) delay(1000);
  }
  connectWiFi();
  configTime(0, 0, "pool.ntp.org", "time.google.com");
  Serial.print("Synchronizing clock");
  while (time(nullptr) < 1700000000) { delay(500); Serial.print("."); }
  Serial.println("\nClock synchronized");
  if (!prefs.begin(NVS_NAMESPACE, false)) {
    Serial.println("ERROR: NVS initialization failed");
    while (true) delay(1000);
  }
  loadNonceCache();
  mqtt.setServer(MQTT_SERVER, 1883);
  mqtt.setCallback(onMessage);
  mqtt.setBufferSize(768);
}

void loop() {
  if (WiFi.status() != WL_CONNECTED) connectWiFi();
  if (!mqtt.connected()) {
    Serial.print("Connecting to MQTT...");
    if (mqtt.connect("ESP32_Physical_Topic_Test")) {
      Serial.println("CONNECTED");
      if (!mqtt.subscribe(MQTT_TOPIC, 0)) Serial.println("MQTT_SUBSCRIBE_FAILED");
      if (!mqtt.subscribe(TEST_ALTERNATE_TOPIC, 0)) Serial.println("ALT_TOPIC_SUBSCRIBE_FAILED");
      else Serial.println("ALT_TOPIC_SUBSCRIBED");
    } else {
      Serial.print("FAILED, state="); Serial.println(mqtt.state());
      delay(3000);
    }
  }
  mqtt.loop();
}
