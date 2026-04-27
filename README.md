# mqtt-sensor-sim

Fake ESP32 sensor nodes that publish realistic temperature/humidity readings to an MQTT broker. Useful as a stand-in while you wait for hardware to ship — your dashboard, alerting rules, and InfluxDB schema can all be wired up against the simulator and stay unchanged when the real ESP32 firmware takes over.

## Features

- **Multi-device** — spawns one publisher thread per simulated sensor
- **24h sinusoidal cycle** + Gaussian noise (no flat-line readings)
- **MQTT QoS 1** for data, **retained "online" status** + LWT "offline" on disconnect
- **Reconnect with exponential backoff** (1s → 30s) — the same pattern firmware should use
- **Same JSON schema** the real ESP32 will publish, so swapping the simulator out is transparent
- **Graceful shutdown** on SIGINT/SIGTERM

## JSON schema

```json
{
  "device_id": "livingroom-01",
  "ts": 1714200000,
  "temp_c": 25.42,
  "humidity_pct": 58.91
}
```

Topics:
- `{base_topic}/{device_id}/data` — readings, QoS 1
- `{base_topic}/{device_id}/status` — `"online"` (retained) or `"offline"` (LWT)

## Quickstart

### 1. Install Mosquitto (broker) locally

```bash
# macOS
brew install mosquitto
brew services start mosquitto

# Ubuntu / Debian
sudo apt install mosquitto mosquitto-clients
sudo systemctl start mosquitto
```

### 2. Install Python deps

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 3. Run the simulator

```bash
python sim.py -c config.example.yaml
```

You'll see:
```
2026-04-28 10:15:02 INFO  [livingroom-01] connected to localhost:1883
2026-04-28 10:15:02 INFO  [livingroom-01] -> {'device_id': 'livingroom-01', 'ts': 1714200902, 'temp_c': 25.42, 'humidity_pct': 58.91}
```

### 4. Subscribe in another terminal

```bash
mosquitto_sub -t 'home/sensors/+/data' -v
```

You should see live readings flowing.

## Config

Edit `config.example.yaml` (or copy to `config.yaml` — gitignored). Each sensor entry:

| Field | Default | Description |
|---|---|---|
| `device_id` | (required) | Unique MQTT client ID & topic segment |
| `base_temp_c` | 25.0 | Daily-mean temperature |
| `temp_amplitude_c` | 5.0 | Half peak-to-peak swing over 24h |
| `base_humidity_pct` | 60.0 | Daily-mean humidity |
| `humidity_amplitude_pct` | 15.0 | Inverse-correlated with temperature |
| `noise_sigma` | 0.3 | Gaussian noise stddev |
| `interval_s` | 5.0 | Publish period |

## Tests

```bash
python tests/test_reading.py
```

No broker needed — tests only the reading generator.

## What I learned

- **LWT (Last Will and Testament) is the only reliable way to know a device went offline ungracefully.** A sensor that loses power can't publish "offline" — but the broker will, on its behalf, after `keepalive * 1.5` of silence. Set the LWT in `connect()` *before* `connect()` so the broker captures it.
- **Retained + LWT is a common pattern**: publish `"online"` with `retain=True` on connect; LWT publishes `"offline"` with `retain=True` on disconnect. Subscribers get current device status the moment they subscribe — no polling.
- **Gaussian noise > uniform noise** for realistic-looking sensor data. Uniform noise produces histograms that scream "fake" the moment you put them on a Grafana panel.
- **`stop.wait(interval)` beats `time.sleep(interval)`** in the publish loop — Ctrl-C interrupts a `wait()` immediately, but `sleep()` blocks until it returns.
- **Threads, not asyncio**, for this scope: paho-mqtt's sync API is fine, the device count is small, and threads make the "one device fails, others keep going" story trivial.

## Roadmap (when paired with real hardware)

- [ ] Match ESP32 firmware JSON schema bit-for-bit
- [ ] Add fault injection (drop messages, send malformed JSON, disconnect mid-publish)
- [ ] Add a battery-level field once the firmware supports deep sleep
- [ ] Optional TLS to test broker certs without flashing a device

## License

MIT
