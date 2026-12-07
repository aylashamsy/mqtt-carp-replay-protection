#ifndef SECRETS_EXAMPLE_H
#define SECRETS_EXAMPLE_H

// Wi-Fi network credentials
#define WIFI_SSID "YOUR_WIFI_NAME"
#define WIFI_PASSWORD "YOUR_WIFI_PASSWORD"

// MQTT broker address on the local network
#define MQTT_SERVER "192.168.1.100"

// Replace with the same 256-bit key used by the Python publisher.
// The key must contain exactly 64 hexadecimal characters.
#define HMAC_KEY_HEX "REPLACE_WITH_64_HEX_CHARACTERS"

#endif