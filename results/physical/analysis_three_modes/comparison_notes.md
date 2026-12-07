# ESP32 three-firmware comparison

Input files:
- baseline: `baseline_esp32_100rounds_20261130_174651.csv`
- protected: `protected_esp32_100rounds_20261130_173503.csv`
- nvs: `nvs_esp32_100rounds_20261201_200620.csv`

| Firmware | Scenario | Accepted | Rejected | Mean (ms) | Median (ms) |
|---|---|---:|---:|---:|---:|
| baseline | fresh | 100 | 0 | 0.6879 | 0.6870 |
| baseline | replay | 100 | 0 | 0.6994 | 0.6870 |
| baseline | invalid_hmac | 100 | 0 | 0.6894 | 0.6870 |
| baseline | expired_or_future | 100 | 0 | 0.7001 | 0.6880 |
| protected | fresh | 100 | 0 | 1.7106 | 1.7065 |
| protected | replay | 0 | 100 | 1.6129 | 1.5795 |
| protected | invalid_hmac | 0 | 100 | 1.5494 | 1.5480 |
| protected | expired_or_future | 0 | 100 | 1.6064 | 1.5670 |
| nvs | fresh | 100 | 0 | 6.0761 | 4.9915 |
| nvs | replay | 0 | 100 | 1.6532 | 1.6395 |
| nvs | invalid_hmac | 0 | 100 | 1.4807 | 1.4760 |
| nvs | expired_or_future | 0 | 100 | 1.5258 | 1.4935 |

**Measurement caveats:**
- Values are ESP firmware-reported processing times, not MQTT end-to-end latency.
- NVS has a 60-second validity window and 64-slot nonce storage; original RAM used 10 seconds and a 256-slot cache.
- Serial logging/other firmware implementation differences mean the timing deltas are descriptive, not isolated NVS overhead.
- Flash wear and persistence after unexpected power loss have not been quantified.
- A PASS indicates expected test behavior, not complete device security.
