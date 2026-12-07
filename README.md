# MQTT-CARP: MQTT Command Authentication and Replay Attack Protection for IoT Devices

MQTT-CARP is an application-layer security mechanism designed to protect MQTT-controlled IoT devices against replay attacks, message tampering, and outdated commands.

The project combines **HMAC-SHA-256 authentication**, timestamps, and unique nonces to verify MQTT control commands before executing them on an IoT device.

The mechanism was first evaluated using a Python-based MQTT simulation and then implemented on a physical ESP32 controlling an LED.

## 1. Project Motivation

MQTT is widely used in IoT systems because of its lightweight publish/subscribe communication model. However, a device that accepts a previously valid command without checking its freshness may be vulnerable to replay attacks.

In a replay attack, an attacker records a legitimate command and sends the same message again. Even if the message contains a valid authentication tag, the receiving device may execute it repeatedly unless it can identify previously accepted commands.

MQTT-CARP addresses this problem by verifying both the authenticity and the freshness of each command.

## 2. Security Mechanism

Each protected MQTT message includes:

- **Device ID:** Identifies the target device.
- **Publisher ID:** Identifies the sender.
- **Command:** Specifies the requested operation, such as `DEVICE_ON` or `DEVICE_OFF`.
- **Timestamp:** Indicates when the message was created.
- **Nonce:** A unique value generated for each command.
- **HMAC tag:** Authenticates the message and detects unauthorized modifications.

The subscriber verifies the MQTT topic, authentication tag, timestamp, and nonce before executing the command.

A command is accepted only if all required security checks succeed.

## 3. Project Architecture

The prototype consists of a Python-based MQTT publisher, an Eclipse Mosquitto broker, a test attack client, and either a Python subscriber or a physical ESP32 subscriber.

Three ESP32 firmware configurations were evaluated:

| Configuration | Protection mechanism |
|---|---|
| Baseline | Executes commands without application-layer replay protection |
| Protected RAM | Uses HMAC, timestamps, and a volatile nonce cache |
| Protected NVS | Uses HMAC, timestamps, and a persistent nonce cache |

The NVS-based implementation retains accepted nonce information across device restarts, addressing a limitation of volatile RAM storage.

## 4. Project Structure

```text
mqtt-replay-security/
├── src/                 # MQTT clients and security implementation
├── esp32/               # ESP32 firmware implementations
├── experiments/         # Software experiments and security tests
├── physical_tests/      # Physical ESP32 experiment scripts
├── analysis/            # Result analysis and figure generation
├── results/             # Experimental CSV files and figures
├── data/                # Local runtime data and nonce databases
├── requirements.txt     # Python dependencies
├── .env.example         # Example HMAC key configuration
└── .gitignore           # Excluded local and sensitive files
```

The project separates message authentication, experimental execution, embedded firmware, and result analysis to make the experiments easier to understand and reproduce.

## 5. Requirements and Installation

### Software Requirements

- Python with a supported environment for the listed dependencies
- Eclipse Mosquitto MQTT broker
- Arduino IDE with ESP32 board support for physical experiments
- ESP32 development board
- USB cable and an LED connected to the firmware-configured GPIO pin

### Python Environment Setup

Clone the repository and navigate to the project directory:

```bash
git clone https://github.com/YOUR_USERNAME/YOUR_REPOSITORY.git
cd YOUR_REPOSITORY
```

Create a virtual environment:

```bash
python -m venv .venv
```

Activate it on Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

Install the required Python packages:

```bash
python -m pip install -r requirements.txt
```

### Configure the HMAC Key

The protected publisher and subscriber require the same 256-bit shared HMAC key.

Set the `MQTT_HMAC_KEY` environment variable to a 64-character hexadecimal key before running protected components.

For example, in Windows PowerShell:

```powershell
$env:MQTT_HMAC_KEY = Read-Host "Enter the HMAC key"
```

Do not commit real cryptographic keys, Wi-Fi passwords, or other credentials to the repository.

### ESP32 Configuration

The `esp32/` directory contains separate firmware implementations for baseline, protected, restart, NVS, and topic-validation experiments.

Configure the Wi-Fi credentials, MQTT broker address, and shared key using the local `secrets.h` file required by the relevant firmware.

The actual `secrets.h` files are intentionally excluded from Git version control.

## 6. Running the Experiments

The project contains separate scripts for software simulation and physical ESP32 experiments.

### Software Experiments

Main simulation scripts:

```bash
python -m experiments.run_experiments_baseline
python -m experiments.run_experiments
```

The baseline subscriber does not enforce application-layer replay protection. The protected subscriber verifies HMAC tags, timestamps, and nonce freshness.

Additional scripts under `experiments/` examine clock skew, expired timestamps, repeated legitimate commands, nonce capacity, MQTT topic substitution, and replay behavior after restarting the subscriber.

### Physical ESP32 Experiments

Physical experiments require the appropriate ESP32 firmware to be uploaded, the MQTT broker to be available, and the correct serial port and network settings to be configured.

Main test scripts include:

```bash
python -m physical_tests.run_physical_baseline
python -m physical_tests.run_physical_100
python -m physical_tests.run_physical_nvs
```

Other scripts under `physical_tests/` evaluate replay protection after an ESP32 restart, NVS capacity, QoS 1 application-level republication, and MQTT topic allowlist enforcement.

These commands are entry points for the experiments; successful execution depends on the corresponding firmware, broker, serial port, and test configuration.

## 7. Experimental Results

The security mechanism was evaluated using four primary scenarios:

1. **Fresh command:** A legitimate command with a valid authentication tag and unused nonce.
2. **Replay attack:** An unchanged copy of an already accepted command.
3. **Invalid HMAC:** A modified or incorrectly authenticated command.
4. **Expired or future timestamp:** A command outside the configured validity window.

Each ESP32 firmware configuration processed 100 messages for each scenario, producing 400 test decisions per configuration.

### Physical ESP32 Results

| Firmware | Accepted | Rejected | Mean processing time |
|---|---:|---:|---:|
| Baseline | 400 | 0 | 0.6942 ms |
| Protected RAM | 100 | 300 | 1.6198 ms |
| Protected NVS | 100 | 300 | 2.6839 ms |

All 1,200 physical test decisions matched their expected outcomes.

The baseline accepted every message, including the replayed, tampered, and expired commands. Both protected implementations accepted the 100 legitimate commands and rejected all 300 attack-related messages in their respective experiments.

The protected configurations introduced additional processing time because they performed authentication, freshness checks, and nonce management.

The RAM-protected main experiment used a 10-second timestamp validity window, while the NVS experiment used a 60-second window. Therefore, the timing measurements describe the tested configurations and should not be interpreted as a perfectly isolated comparison of RAM and flash-write overhead.

### Restart Replay Protection

A separate restart experiment examined whether nonce records remained available after an ESP32 reboot.

The RAM-based implementation lost its nonce records and accepted a previously executed command again while its timestamp remained valid.

The NVS-based implementation restored the stored nonce after reboot and rejected the old command as `duplicate_nonce`.

These were separate controlled experiments with a 60-second validity window, not a statistical series of paired restart trials.

### Additional Tests

- **NVS capacity:** 64 valid commands were accepted, while an additional valid command was rejected when the active nonce cache was full. A previously used nonce was also rejected.
- **QoS 1:** Republishing the same signed application payload resulted in a duplicate-nonce rejection. This test did not measure automatic MQTT protocol retransmission.
- **Topic allowlist:** A message delivered on an unauthorized topic was rejected before execution.

## 8. Limitations

This project evaluates a research prototype in a controlled local MQTT environment.

The experiments do not establish production-level security or cover every possible attack scenario.

Important limitations include:

- No direct integration with commercial smart-home ecosystems.
- No comprehensive evaluation of TLS or production broker authorization.
- No full investigation of secure key provisioning or key rotation.
- Limited NVS storage capacity and potential flash-memory wear.
- No systematic testing of simultaneous command arrivals or power loss during flash writes.
- Restart behavior evaluated through individual controlled experiments rather than large-scale repeated trials.

The processing-time measurements cover device-side message handling and should not be interpreted as end-to-end MQTT network latency.

## 9. Conclusion

MQTT-CARP demonstrates how HMAC-SHA-256, timestamps, and unique nonces can be combined to protect MQTT-controlled IoT devices against replay attacks and invalid commands.

The physical ESP32 experiments showed that both protected implementations rejected all tested replay attempts while continuing to accept legitimate commands.

The restart experiments also demonstrated why nonce storage matters. RAM offers lower measured processing time in the tested configurations but loses its state after a reboot. Persistent NVS storage preserved nonce information across restarts, at the cost of additional processing time and limited active storage capacity.

The project provides a practical comparison of unprotected, volatile, and persistent replay-protection implementations on a resource-constrained IoT prototype.