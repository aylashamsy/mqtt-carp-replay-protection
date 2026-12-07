
#include <WiFi.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <mbedtls/md.h>
#include <time.h>
#include "secrets.h"

#define LED_PIN 23

const char* MQTT_TOPIC =
    "iot/device/command/physical/esp32";

const long MAX_MESSAGE_AGE = 10;
const int MAX_NONCES = 256;

WiFiClient wifiClient;
PubSubClient mqtt(wifiClient);

struct NonceEntry {
  String value;
  time_t expiresAt = 0;
};

NonceEntry nonceCache[MAX_NONCES];
unsigned char secretKey[32];

bool loadSecret() {
  if (strlen(HMAC_KEY_HEX) != 64) return false;

  for (int i = 0; i < 32; i++) {
    char pair[3] = {
      HMAC_KEY_HEX[i * 2],
      HMAC_KEY_HEX[i * 2 + 1],
      '\0'
    };

    for (int j = 0; j < 2; j++) {
      char c = pair[j];
      if (!isxdigit((unsigned char)c)) return false;
    }

    secretKey[i] =
        (unsigned char)strtoul(pair, nullptr, 16);
  }
  return true;
}

bool validNonce(const String& nonce) {
  if (nonce.length() != 36) return false;

  for (int i = 0; i < 36; i++) {
    char c = nonce[i];

    if (i == 8 || i == 13 || i == 18 || i == 23) {
      if (c != '-') return false;
    } else {
      if (!isxdigit((unsigned char)c)) return false;
    }
  }
  return true;
}

String calculateHmac(const String& data) {
  unsigned char digest[32];
  char hex[65];

  const mbedtls_md_info_t* info =
      mbedtls_md_info_from_type(MBEDTLS_MD_SHA256);

  if (info == nullptr) return "";

  int result = mbedtls_md_hmac(
      info,
      secretKey, sizeof(secretKey),
      (const unsigned char*)data.c_str(),
      data.length(),
      digest
  );

  if (result != 0) return "";

  for (int i = 0; i < 32; i++) {
    snprintf(hex + i * 2, 3, "%02x", digest[i]);
  }

  hex[64] = '\0';
  return String(hex);
}

bool secureEqual(const String& a, const String& b) {
  if (a.length() != 64 || b.length() != 64)
    return false;

  unsigned char difference = 0;

  for (int i = 0; i < 64; i++) {
    difference |= (unsigned char)(a[i] ^ b[i]);
  }

  return difference == 0;
}

// The exact format used by Python's security.py:
// json.dumps(data, sort_keys=True, separators=(",", ":"))
String canonicalMessage(
    const String& command,
    const String& nonce,
    unsigned long timestamp
) {
  // Every string in this format is fixed or validated:
  // no JSON escaping is required for these values.
  String data;
  data.reserve(256);

  data += "{\"command\":\"";
  data += command;
  data += "\",\"device_id\":\"device_001\"";
  data += ",\"nonce\":\"";
  data += nonce;
  data += "\",\"publisher_id\":\"trusted_controller\"";
  data += ",\"timestamp\":";
  data += String(timestamp);
  data += ",\"topic\":\"";
  data += MQTT_TOPIC;
  data += "\"}";

  return data;
}

// Only expired entries may be removed.
// No eviction of valid nonce records.
int findNonceSlot(const String& nonce, time_t now) {
  int freeSlot = -1;

  for (int i = 0; i < MAX_NONCES; i++) {
    if (nonceCache[i].value.length() > 0 &&
        nonceCache[i].expiresAt < now) {
      nonceCache[i].value = "";
      nonceCache[i].expiresAt = 0;
    }

    if (nonceCache[i].value == nonce)
      return -2;  // Duplicate

    if (freeSlot < 0 &&
        nonceCache[i].value.isEmpty())
      freeSlot = i;
  }

  return freeSlot; // -1 = full
}

void reject(const char* reason, unsigned long start) {
  Serial.print("REJECTED | reason=");
  Serial.println(reason);
  Serial.print("DEVICE STATE: ");
  Serial.println(digitalRead(LED_PIN) ? "ON" : "OFF");
  Serial.print("Processing time (us): ");
  Serial.println(micros() - start);
}

void onMessage(char* topic, byte* payload,
               unsigned int length) {

  unsigned long start = micros();

  if (String(topic) != MQTT_TOPIC) {
    reject("invalid_topic", start);
    return;
  }

  if (length == 0 || length > 512) {
    reject("invalid_payload_size", start);
    return;
  }

  JsonDocument doc;
  if (deserializeJson(doc, payload, length)) {
    reject("invalid_json", start);
    return;
  }

  if (!doc["command"].is<const char*>() ||
      !doc["device_id"].is<const char*>() ||
      !doc["publisher_id"].is<const char*>() ||
      !doc["nonce"].is<const char*>() ||
      !doc["tag"].is<const char*>() ||
      !doc["timestamp"].is<unsigned long>()) {
    reject("invalid_fields", start);
    return;
  }

  String command = doc["command"].as<String>();
  String device = doc["device_id"].as<String>();
  String publisher = doc["publisher_id"].as<String>();
  String nonce = doc["nonce"].as<String>();
  String tag = doc["tag"].as<String>();
  unsigned long timestamp =
      doc["timestamp"].as<unsigned long>();

  if ((command != "DEVICE_ON" &&
       command != "DEVICE_OFF") ||
      device != "device_001" ||
      publisher != "trusted_controller" ||
      !validNonce(nonce)) {
    reject("invalid_fields", start);
    return;
  }

  String canonical =
      canonicalMessage(command, nonce, timestamp);

  String expectedTag = calculateHmac(canonical);

  // 1. HMAC verification
  if (!secureEqual(tag, expectedTag)) {
    reject("invalid_hmac", start);
    return;
  }

  // 2. Timestamp verification
  time_t now = time(nullptr);

  long long age =
      (long long)now - (long long)timestamp;

  if (now < 1700000000 ||
      age < 0 ||
      age > MAX_MESSAGE_AGE) {
    reject("timestamp_out_of_range", start);
    return;
  }

  // 3. Nonce verification
  int slot = findNonceSlot(nonce, now);

  if (slot == -2) {
    reject("duplicate_nonce", start);
    return;
  }

  if (slot == -1) {
    reject("nonce_cache_full", start);
    return;
  }

  // Reserve nonce before executing the command.
  nonceCache[slot].value = nonce;
  nonceCache[slot].expiresAt =
      (time_t)timestamp + MAX_MESSAGE_AGE;

  digitalWrite(
      LED_PIN,
      command == "DEVICE_ON" ? HIGH : LOW
  );

  Serial.print("ACCEPTED | command=");
  Serial.println(command);
  Serial.print("DEVICE STATE: ");
  Serial.println(digitalRead(LED_PIN) ? "ON" : "OFF");
  Serial.print("Processing time (us): ");
  Serial.println(micros() - start);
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

  if (!loadSecret()) {
    Serial.println("ERROR: Invalid HMAC key");
    while (true) delay(1000);
  }

  connectWiFi();

  configTime(0, 0, "pool.ntp.org", "time.google.com");

  Serial.print("Synchronizing clock");

  while (time(nullptr) < 1700000000) {
    Serial.print(".");
    delay(500);
  }

  Serial.println("\nClock synchronized");

  mqtt.setServer(MQTT_SERVER, 1883);
  mqtt.setCallback(onMessage);
  mqtt.setBufferSize(768);
}

void loop() {
  if (WiFi.status() != WL_CONNECTED) {
    connectWiFi();
  }

  if (!mqtt.connected()) {
    Serial.print("Connecting to MQTT...");

    if (mqtt.connect("ESP32_Physical_Protected")) {
      Serial.println("CONNECTED");
      mqtt.subscribe(MQTT_TOPIC, 0);
    } else {
      Serial.println(mqtt.state());
      delay(3000);
    }
  }

  mqtt.loop();
}
