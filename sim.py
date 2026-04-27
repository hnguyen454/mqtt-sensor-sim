#!/usr/bin/env python3
"""
mqtt-sensor-sim — fake ESP32 sensor nodes publishing temperature/humidity
to an MQTT broker. Designed to drop in next to a real ESP32 firmware that
shares the same JSON schema and topic structure.

Topics:
    {base_topic}/{device_id}/data    -> reading JSON, QoS 1
    {base_topic}/{device_id}/status  -> "online" (retained) / "offline" (LWT)

Usage:
    python sim.py -c config.example.yaml
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import random
import signal
import sys
import threading
import time
from dataclasses import dataclass, field
from typing import Any

import paho.mqtt.client as mqtt
import yaml


log = logging.getLogger("sim")


@dataclass
class SensorConfig:
    device_id: str
    base_temp_c: float = 25.0
    temp_amplitude_c: float = 5.0       # peak-to-peak / 2 over 24h
    base_humidity_pct: float = 60.0
    humidity_amplitude_pct: float = 15.0
    noise_sigma: float = 0.3
    interval_s: float = 5.0


@dataclass
class SimConfig:
    broker: str = "localhost"
    port: int = 1883
    base_topic: str = "home/sensors"
    sensors: list[SensorConfig] = field(default_factory=list)


def make_reading(cfg: SensorConfig, now: float) -> dict[str, Any]:
    """Return a sensor reading with a 24h sinusoidal cycle plus Gaussian noise."""
    phase = (now / 86400.0) * 2.0 * math.pi
    temp = cfg.base_temp_c + cfg.temp_amplitude_c * math.sin(phase) \
        + random.gauss(0.0, cfg.noise_sigma)
    humidity = cfg.base_humidity_pct - cfg.humidity_amplitude_pct * math.sin(phase) \
        + random.gauss(0.0, cfg.noise_sigma)
    humidity = max(0.0, min(100.0, humidity))
    return {
        "device_id": cfg.device_id,
        "ts": int(now),
        "temp_c": round(temp, 2),
        "humidity_pct": round(humidity, 2),
    }


def _build_client(sim: SimConfig, sensor: SensorConfig) -> tuple[mqtt.Client, str, str]:
    status_topic = f"{sim.base_topic}/{sensor.device_id}/status"
    data_topic   = f"{sim.base_topic}/{sensor.device_id}/data"

    client = mqtt.Client(client_id=sensor.device_id, clean_session=True)
    client.will_set(status_topic, "offline", qos=1, retain=True)

    def on_connect(c, _userdata, _flags, rc):
        if rc == 0:
            log.info("[%s] connected to %s:%d", sensor.device_id, sim.broker, sim.port)
            c.publish(status_topic, "online", qos=1, retain=True)
        else:
            log.error("[%s] connect failed rc=%d", sensor.device_id, rc)

    def on_disconnect(_c, _u, rc):
        log.warning("[%s] disconnected rc=%d", sensor.device_id, rc)

    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    return client, data_topic, status_topic


def run_sensor(sim: SimConfig, sensor: SensorConfig, stop: threading.Event) -> None:
    """Reconnect-loop publisher for one simulated sensor."""
    backoff = 1.0
    while not stop.is_set():
        client, data_topic, _ = _build_client(sim, sensor)
        try:
            client.connect(sim.broker, sim.port, keepalive=30)
            client.loop_start()
            backoff = 1.0
            while not stop.is_set():
                payload = make_reading(sensor, time.time())
                client.publish(data_topic, json.dumps(payload), qos=1)
                log.info("[%s] -> %s", sensor.device_id, payload)
                if stop.wait(sensor.interval_s):
                    break
        except (OSError, mqtt.WebsocketConnectionError) as e:
            log.error("[%s] %s — retry in %.1fs", sensor.device_id, e, backoff)
            stop.wait(backoff)
            backoff = min(backoff * 2.0, 30.0)
        finally:
            try:
                client.loop_stop()
                client.disconnect()
            except Exception:
                pass


def load_config(path: str) -> SimConfig:
    with open(path, encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}
    sensors = [SensorConfig(**s) for s in raw.get("sensors", [])]
    return SimConfig(
        broker=raw.get("broker", "localhost"),
        port=int(raw.get("port", 1883)),
        base_topic=raw.get("base_topic", "home/sensors"),
        sensors=sensors,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-c", "--config", default="config.example.yaml")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)-5s %(message)s",
    )

    cfg = load_config(args.config)
    if not cfg.sensors:
        log.error("no sensors configured in %s", args.config)
        return 1

    stop = threading.Event()

    def handle_sig(_sig, _frm):
        log.info("shutting down...")
        stop.set()

    signal.signal(signal.SIGINT, handle_sig)
    signal.signal(signal.SIGTERM, handle_sig)

    threads = [
        threading.Thread(target=run_sensor, args=(cfg, s, stop), daemon=True, name=s.device_id)
        for s in cfg.sensors
    ]
    for t in threads:
        t.start()

    while not stop.is_set():
        stop.wait(0.5)
    for t in threads:
        t.join(timeout=2.0)
    return 0


if __name__ == "__main__":
    sys.exit(main())
