# CONTEXT: Runs the isolated MQTT furnace demo and displays readings received by its subscriber.
import argparse
import json
import os
from pathlib import Path
from queue import Empty, Queue
import shutil
import socket
import subprocess
import threading
import time

ROOT = Path(__file__).resolve().parent.parent
RUNTIME = ROOT / "runtime"
ENGINE = ROOT / "engine"
TOPIC = "ipar40/demo/furnace"
HOST = "127.0.0.1"
MQTT_PORT = 18884
GAME_PORT = 17741
STALE_SECONDS = 2.0
WINDOWLESS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def executable(name):
    portable = RUNTIME / "mosquitto" / (name + ".exe")
    installed = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "mosquitto" / (name + ".exe")
    for candidate in (portable, installed):
        if candidate.is_file():
            return str(candidate)
    path = shutil.which(name)
    if path is not None:
        return path
    raise RuntimeError(f"{name} was not found. See the Mosquitto section in README.md.")


def decode(payload):
    frame = json.loads(payload)
    names = ("tick", "captured_ms", "fuel_ticks", "coal_count", "progress_ticks",
             "recipe_ticks", "input_count", "output_count")
    if not isinstance(frame, dict) or frame.get("version") != 1:
        raise ValueError("Unsupported sample version")
    if any(type(frame.get(name)) is not int or frame[name] < 0 for name in names):
        raise ValueError("Invalid furnace counters")
    if type(frame.get("blocked")) is not bool:
        raise ValueError("Invalid furnace output state")
    return frame


def state(frame):
    if frame["blocked"]:
        return "Output blocked"
    if frame["recipe_ticks"] == 0:
        return "Idle"
    if frame["fuel_ticks"] == 0:
        return "Out of fuel"
    return "Smelting"


class Demo:
    def __init__(self, verify):
        self.verify = verify
        self.run_path = RUNTIME / f"run-{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}"
        self.run_path.mkdir(parents=True)
        self.processes = []
        self.files = []
        self.workers = []
        self.active = threading.Event()
        self.active.set()
        self.paused = threading.Event()
        self.messages = Queue()
        self.failure = Queue()
        self.ingress = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def spawn(self, name, command, **kwargs):
        log = (self.run_path / f"{name}.log").open("w", encoding="utf-8")
        self.files.append(log)
        child = subprocess.Popen(command, stderr=log, **kwargs)
        self.processes.append(child)
        return child

    def worker(self, target):
        thread = threading.Thread(target=target, daemon=True)
        self.workers.append(thread)
        thread.start()

    def start(self):
        self.ingress.bind((HOST, GAME_PORT))
        self.ingress.settimeout(0.2)
        pub_exe = executable("mosquitto_pub")
        sub_exe = executable("mosquitto_sub")
        broker_exe = executable("mosquitto")
        with socket.socket() as port_check:
            try:
                port_check.bind((HOST, MQTT_PORT))
            except OSError:
                port_check.bind((HOST, 0))
            port = port_check.getsockname()[1]
        config = self.run_path / "mosquitto.conf"
        config.write_text(
            f"listener {port} {HOST}\nallow_anonymous true\npersistence false\nlog_dest stderr\n",
            encoding="ascii",
        )
        broker = self.spawn("broker", [broker_exe, "-c", str(config)], creationflags=WINDOWLESS)
        until = time.monotonic() + 8
        while time.monotonic() < until:
            if broker.poll() is not None:
                raise RuntimeError("Mosquitto exited on startup. See broker.log.")
            try:
                with socket.create_connection((HOST, port), timeout=0.3):
                    break
            except OSError:
                time.sleep(0.1)
        else:
            raise RuntimeError("Mosquitto did not start listening on loopback.")

        connection = ["-h", HOST, "-p", str(port), "-t", TOPIC, "-q", "1"]
        sub = self.spawn("subscriber", [sub_exe, *connection], stdout=subprocess.PIPE,
                         text=True, encoding="utf-8", creationflags=WINDOWLESS)
        pub = self.spawn("publisher", [pub_exe, *connection, "-l"], stdin=subprocess.PIPE,
                         text=True, encoding="utf-8", creationflags=WINDOWLESS)
        self.worker(lambda: self.bridge(pub))
        self.worker(lambda: self.receive(sub))

        client = RUNTIME / "game-client.exe"
        if not client.is_file():
            raise RuntimeError("Build the coursework client with Build demo.cmd first.")
        env = {
            **os.environ,
            "GAME_ROOT": str(ENGINE),
            "GAME_CONTENT_ROOT": str(ENGINE / "content"),
            "GAME_DATA_ROOT": str(self.run_path / "game-data"),
            "GAME_IPAR40_MODE": "verify" if self.verify else "interactive",
        }
        self.game = self.spawn("game", [str(client), "--ipar40-demo"], cwd=ENGINE, env=env)

    def bridge(self, publisher):
        while self.active.is_set():
            try:
                sample, _ = self.ingress.recvfrom(2048)
                if self.paused.is_set():
                    continue
                frame = decode(sample)
                publisher.stdin.write(json.dumps(frame, separators=(",", ":")) + "\n")
                publisher.stdin.flush()
            except (TimeoutError, ValueError, UnicodeError):
                continue
            except OSError as error:
                if self.active.is_set():
                    self.failure.put(f"MQTT publisher stopped: {error}")
                break

    def receive(self, subscriber):
        with (self.run_path / "received.jsonl").open("w", encoding="utf-8") as log:
            for line in subscriber.stdout:
                try:
                    frame = decode(line)
                except (ValueError, UnicodeError):
                    continue
                seen_ms = time.time_ns() // 1_000_000
                reading = {**frame, "seen_ms": seen_ms,
                           "transport_ms": seen_ms - frame["captured_ms"], "state": state(frame)}
                log.write(json.dumps(reading) + "\n")
                self.messages.put((time.monotonic(), reading))
        if self.active.is_set():
            self.failure.put("MQTT subscriber stopped. See subscriber.log.")

    def close(self):
        self.active.clear()
        self.ingress.close()
        for process in reversed(self.processes):
            if process.poll() is None:
                process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        for worker in self.workers:
            worker.join(timeout=1)
        for log in self.files:
            log.close()


def verify(demo):
    end = time.monotonic() + 110
    first_cooking = None
    output = None
    while time.monotonic() < end:
        if not demo.failure.empty():
            raise RuntimeError(demo.failure.get())
        if demo.game.poll() is not None:
            raise RuntimeError("Game exited before the end-to-end check. See game.log.")
        try:
            arrived, frame = demo.messages.get(timeout=0.25)
        except Empty:
            continue
        if frame["fuel_ticks"] > 0 and frame["coal_count"] == 0 and frame["progress_ticks"] > 0:
            first_cooking = first_cooking or frame
        if first_cooking and frame["output_count"] == 1 and frame["input_count"] == 0:
            output = frame
            break
    if output is None:
        raise RuntimeError("Timed out waiting for coal consumption, smelting progress and ingot output.")
    demo.paused.set()
    # Allow the last in-flight broker message to arrive, then watch the subscriber time out.
    latest = arrived
    cutoff = time.monotonic() + STALE_SECONDS + 1
    while time.monotonic() < cutoff:
        try:
            latest, _ = demo.messages.get(timeout=0.1)
        except Empty:
            pass
    if time.monotonic() - latest < STALE_SECONDS:
        raise RuntimeError("MQTT readings continued after the bridge was paused.")
    result = {"coal_consumed": True, "first_progress_ticks": first_cooking["progress_ticks"],
              "output_count": output["output_count"], "telemetry_became_stale": True,
              "first_transport_ms": first_cooking["transport_ms"],
              "output_transport_ms": output["transport_ms"]}
    (demo.run_path / "result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result))


def monitor(demo):
    import tkinter as tk
    from furnace_monitor import FurnaceMonitor

    window = tk.Tk()
    FurnaceMonitor(window, demo, TOPIC, STALE_SECONDS)
    window.mainloop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="Run the native furnace through the MQTT smoke check.")
    args = parser.parse_args()
    demo = Demo(args.verify)
    print(f"Session logs: {demo.run_path}", flush=True)
    try:
        demo.start()
        if args.verify:
            verify(demo)
        else:
            monitor(demo)
    finally:
        demo.close()


if __name__ == "__main__":
    main()

