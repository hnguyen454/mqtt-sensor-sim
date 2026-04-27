# mqtt-sensor-sim

Fake ESP32 sensor nodes that publish realistic temperature/humidity readings to an MQTT broker. Useful as a stand-in while you wait for hardware to ship.

## Quickstart

### 1. Install Mosquitto (broker) locally

```bash
# macOS
brew install mosquitto
brew services start mosquitto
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

### 4. Subscribe to verify

```bash
mosquitto_sub -t 'home/sensors/+/data' -v
```

## License

MIT
