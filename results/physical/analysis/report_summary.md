# Physical ESP32 experiment summary

Inputs:
- Baseline: `baseline_esp32_100rounds_20261130_174651.csv`
- Protected: `protected_esp32_100rounds_20261130_173503.csv`

| Firmware | Scenario | Accepted | Rejected | Mean (ms) | Median (ms) | Std (ms) |
|---|---|---:|---:|---:|---:|---:|
| Baseline | Fresh | 100 | 0 | 0.6879 | 0.6870 | 0.0045 |
| Baseline | Replay | 100 | 0 | 0.6994 | 0.6870 | 0.0189 |
| Baseline | Invalid HMAC | 100 | 0 | 0.6894 | 0.6870 | 0.0075 |
| Baseline | Expired | 100 | 0 | 0.7001 | 0.6880 | 0.0209 |
| Protected | Fresh | 100 | 0 | 1.7106 | 1.7065 | 0.0207 |
| Protected | Replay | 0 | 100 | 1.6129 | 1.5795 | 0.0564 |
| Protected | Invalid HMAC | 0 | 100 | 1.5494 | 1.5480 | 0.0080 |
| Protected | Expired | 0 | 100 | 1.6064 | 1.5670 | 0.0592 |

Notes:
- PASS represents agreement with expected behavior, not overall security assurance.
- Times are ESP firmware-reported elapsed values, not end-to-end MQTT latency.
- The two firmware builds may include different serial-print overhead; this limits direct performance attribution.
- These are consecutive device-side experiments, not randomized or concurrently controlled trials.
- RAM-based nonce retention does not survive ESP32 resets; evaluate reboot replay separately.
