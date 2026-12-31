#!/usr/bin/env python3
"""Ship journald warning/error logs and Docker container crash/restart telemetry to OTel."""

from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
import urllib.request
from typing import Any

# Harmless ffmpeg subtitle-extraction banner/progress lines written to Jellyfin stderr
JELLYFIN_FFMPEG_NOISE_RE = re.compile(
    r"^(?:"
    r"ffmpeg version |"
    r"\s+built with |"
    r"\s+configuration: |"
    r"\s+lib(?:av|sw|post)\w+\s+|"
    r"(?:Input|Output) #\d+, |"
    r"\s+Metadata:|"
    r"\s+Duration: |"
    r"\s+Stream #\d+:\d+|"
    r"Stream mapping:|"
    r"\s+encoder\s*:|"
    r"\s+(?:DURATION|ENCODER|BPS|NUMBER_OF_FRAMES|NUMBER_OF_BYTES|_STATISTICS_|title)\s*:|"
    r"Press \[q\] to stop|"
    r"size=\s*\d+|"
    r"\[out#\d+/"
    r")"
)


ROMARR_LEVEL_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2},\d+\s+(DEBUG|INFO|WARNING|ERROR|CRITICAL)\s+"
)
ROMARR_HEALTH_OK_RE = re.compile(r'"GET /api/health HTTP/1\.[01]"\s+200\b')
ROMARR_SEVERITY_MAP: dict[str, tuple[int, str]] = {
    "DEBUG": (5, "DEBUG"),
    "INFO": (9, "INFO"),
    "WARNING": (13, "WARN"),
    "ERROR": (17, "ERROR"),
    "CRITICAL": (21, "FATAL"),
}


def is_benign_container_stderr(cname: str, msg: str) -> bool:
    """Filter routine INFO/DEBUG/LOG messages written to stderr by containers.

    Docker's journald log driver assigns syslog priority 3 (err) to all
    container stderr regardless of the application's actual log level.
    """
    if cname == "loki":
        return "level=info" in msg or "level=debug" in msg
    if cname == "otel-collector":
        return "\tinfo\t" in msg or "\tdebug\t" in msg
    if cname == "prometheus":
        return "level=INFO" in msg or "level=DEBUG" in msg
    if cname == "romarr":
        return (
            " INFO " in msg
            or " DEBUG " in msg
            or msg.startswith("ROMarr: starting as ")
        )
    if cname == "bazarr":
        return " :  INFO " in msg or " :  DEBUG " in msg
    if cname == "immich_postgres":
        return "] LOG:  " in msg
    if cname == "jellyfin":
        return bool(JELLYFIN_FFMPEG_NOISE_RE.search(msg))
    return False

OTLP_ENDPOINT = os.environ.get("OTLP_ENDPOINT", "http://127.0.0.1:4318").rstrip("/")
HOST_NAME = os.environ.get("HOST_NAME", "nixos")

STOP_EVENT = threading.Event()

# Syslog priority -> (OTel severityNumber, severityText)
SEVERITY_MAP: dict[str, tuple[int, str]] = {
    "0": (21, "FATAL"),  # emerg
    "1": (21, "FATAL"),  # alert
    "2": (21, "FATAL"),  # crit
    "3": (17, "ERROR"),  # err
    "4": (13, "WARN"),  # warning
    "5": (9, "INFO"),  # notice
    "6": (9, "INFO"),  # info
    "7": (5, "DEBUG"),  # debug
}


def otlp_attr(key: str, value: Any) -> dict[str, Any]:
    if isinstance(value, bool):
        return {"key": key, "value": {"boolValue": value}}
    if isinstance(value, int):
        return {"key": key, "value": {"intValue": str(value)}}
    if isinstance(value, float):
        return {"key": key, "value": {"doubleValue": value}}
    return {"key": key, "value": {"stringValue": str(value)}}


def post_otlp(path: str, payload: dict[str, Any]) -> None:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"{OTLP_ENDPOINT}{path}",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            resp.read()
    except Exception as exc:
        sys.stderr.write(f"[crash-otel-shipper] OTLP {path} error: {exc}\n")
        sys.stderr.flush()


def send_log_batch(service_name: str, records: list[dict[str, Any]]) -> None:
    if not records:
        return
    payload = {
        "resourceLogs": [
            {
                "resource": {
                    "attributes": [
                        otlp_attr("service.name", service_name),
                        otlp_attr("host.name", HOST_NAME),
                    ]
                },
                "scopeLogs": [
                    {
                        "scope": {"name": "crash-otel-shipper"},
                        "logRecords": records,
                    }
                ],
            }
        ]
    }
    post_otlp("/v1/logs", payload)


def journal_tailer() -> None:
    """Tail journalctl warning+ logs (kernel, systemd, docker) and ship to Loki via OTLP."""
    while not STOP_EVENT.is_set():
        proc = subprocess.Popen(
            ["journalctl", "-f", "-n", "150", "-o", "json", "-p", "warning"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
        batch: list[dict[str, Any]] = []
        last_flush = time.monotonic()
        try:
            assert proc.stdout is not None
            for line in proc.stdout:
                if STOP_EVENT.is_set():
                    break
                line = line.strip()
                if not line:
                    continue
                try:
                    entry = json.loads(line)
                except json.JSONDecodeError:
                    continue

                raw_msg = entry.get("MESSAGE", "")
                if isinstance(raw_msg, list):
                    msg = bytes(raw_msg).decode("utf-8", errors="replace")
                else:
                    msg = str(raw_msg)
                if not msg:
                    continue

                # Avoid feedback loop from our own stderr warnings and routine INFO/LOG stderr lines
                unit = str(entry.get("_SYSTEMD_UNIT") or "")
                ident = str(entry.get("SYSLOG_IDENTIFIER") or "")
                cname = str(entry.get("CONTAINER_NAME") or "")
                if "crash-otel-shipper" in unit or "crash-otel-shipper" in ident:
                    continue
                if cname and is_benign_container_stderr(cname, msg):
                    continue

                prio = str(entry.get("PRIORITY", "4"))
                sev_num, sev_text = SEVERITY_MAP.get(prio, (13, "WARN"))
                ts_us = entry.get("__REALTIME_TIMESTAMP")
                time_ns = (
                    str(int(ts_us) * 1000) if ts_us else str(time.time_ns())
                )

                attrs = [
                    otlp_attr("journal.priority", prio),
                    otlp_attr(
                        "journal.transport", str(entry.get("_TRANSPORT") or "")
                    ),
                ]
                if unit:
                    attrs.append(otlp_attr("systemd.unit", unit))
                if ident:
                    attrs.append(otlp_attr("syslog.identifier", ident))
                if cname:
                    attrs.append(otlp_attr("container.name", cname))

                prefix = cname or unit or ident or str(entry.get("_TRANSPORT") or "system")
                batch.append(
                    {
                        "timeUnixNano": time_ns,
                        "severityNumber": sev_num,
                        "severityText": sev_text,
                        "body": {"stringValue": f"[{prefix}] {msg}"},
                        "attributes": attrs,
                    }
                )

                now = time.monotonic()
                if len(batch) >= 50 or (now - last_flush) >= 3.0:
                    send_log_batch("journald", batch)
                    batch = []
                    last_flush = now
        finally:
            if batch:
                send_log_batch("journald", batch)
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
        if not STOP_EVENT.is_set():
            time.sleep(5)


def romarr_log_tailer() -> None:
    """Tail ROMarr container logs from journald and ship to Loki under service.name=romarr."""
    while not STOP_EVENT.is_set():
        proc = subprocess.Popen(
            ["journalctl", "-f", "-n", "200", "-o", "json", "CONTAINER_NAME=romarr"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
        batch: list[dict[str, Any]] = []
        last_flush = time.monotonic()
        try:
            assert proc.stdout is not None
            for line in proc.stdout:
                if STOP_EVENT.is_set():
                    break
                line = line.strip()
                if not line:
                    continue
                try:
                    entry = json.loads(line)
                except json.JSONDecodeError:
                    continue

                raw_msg = entry.get("MESSAGE", "")
                if isinstance(raw_msg, list):
                    msg = bytes(raw_msg).decode("utf-8", errors="replace")
                else:
                    msg = str(raw_msg)
                if not msg or ROMARR_HEALTH_OK_RE.search(msg):
                    continue

                match = ROMARR_LEVEL_RE.match(msg)
                if match:
                    sev_num, sev_text = ROMARR_SEVERITY_MAP[match.group(1)]
                elif msg.startswith("ROMarr: starting as "):
                    sev_num, sev_text = (9, "INFO")
                else:
                    sev_num, sev_text = (17, "ERROR")

                ts_us = entry.get("__REALTIME_TIMESTAMP")
                time_ns = (
                    str(int(ts_us) * 1000) if ts_us else str(time.time_ns())
                )

                batch.append(
                    {
                        "timeUnixNano": time_ns,
                        "severityNumber": sev_num,
                        "severityText": sev_text,
                        "body": {"stringValue": msg},
                        "attributes": [otlp_attr("container.name", "romarr")],
                    }
                )

                now = time.monotonic()
                if len(batch) >= 50 or (now - last_flush) >= 3.0:
                    send_log_batch("romarr", batch)
                    batch = []
                    last_flush = now
        finally:
            if batch:
                send_log_batch("romarr", batch)
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
        if not STOP_EVENT.is_set():
            time.sleep(5)


def docker_event_watcher() -> None:
    """Stream Docker container die, oom, and health_status events to Loki via OTLP."""
    while not STOP_EVENT.is_set():
        proc = subprocess.Popen(
            [
                "docker",
                "events",
                "--format",
                "{{json .}}",
                "--filter",
                "type=container",
                "--filter",
                "event=die",
                "--filter",
                "event=oom",
                "--filter",
                "event=health_status",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
        try:
            assert proc.stdout is not None
            for line in proc.stdout:
                if STOP_EVENT.is_set():
                    break
                line = line.strip()
                if not line:
                    continue
                try:
                    ev = json.loads(line)
                except json.JSONDecodeError:
                    continue

                action = str(ev.get("Action") or ev.get("status") or "")
                actor = ev.get("Actor") or {}
                ev_attrs = actor.get("Attributes") or {}
                name = str(ev_attrs.get("name") or ev.get("id", "")[:12])
                exit_code = str(ev_attrs.get("exitCode") or "")
                image = str(ev_attrs.get("image") or ev.get("from") or "")

                # Ignore healthy transitions; keep unhealthy, oom, and all die events
                if action == "health_status: healthy":
                    continue

                is_error = (
                    action == "oom"
                    or "unhealthy" in action
                    or (action == "die" and exit_code not in ("", "0"))
                )
                sev_num = 17 if is_error else 13
                sev_text = "ERROR" if is_error else "WARN"
                ts_ns = str(ev.get("timeNano") or time.time_ns())

                msg = f"container={name} event={action}"
                if exit_code:
                    msg += f" exit_code={exit_code}"
                if image:
                    msg += f" image={image}"

                send_log_batch(
                    "docker-crashes",
                    [
                        {
                            "timeUnixNano": ts_ns,
                            "severityNumber": sev_num,
                            "severityText": sev_text,
                            "body": {"stringValue": msg},
                            "attributes": [
                                otlp_attr("container.name", name),
                                otlp_attr("docker.event", action),
                                otlp_attr("docker.exit_code", exit_code),
                                otlp_attr("container.image", image),
                            ],
                        }
                    ],
                )
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
        if not STOP_EVENT.is_set():
            time.sleep(5)


def docker_state_poller() -> None:
    """Poll Docker container restart counts, OOMKilled flags, and running state every 30s."""
    while not STOP_EVENT.is_set():
        try:
            ids_out = subprocess.check_output(
                ["docker", "ps", "-aq"], text=True, timeout=10
            ).strip()
            if ids_out:
                ids = ids_out.splitlines()
                raw = subprocess.check_output(
                    ["docker", "inspect", *ids], text=True, timeout=15
                )
                containers = json.loads(raw)
                now_ns = str(time.time_ns())

                restart_pts = []
                oom_pts = []
                running_pts = []
                exit_pts = []

                for c in containers:
                    name = str(c.get("Name") or "").lstrip("/")
                    state = c.get("State") or {}
                    status = str(state.get("Status") or "")
                    restarts = int(c.get("RestartCount") or 0)
                    oom = 1 if state.get("OOMKilled") else 0
                    running = 1 if state.get("Running") else 0
                    exit_code = int(state.get("ExitCode") or 0)

                    attrs = [
                        otlp_attr("container_name", name),
                        otlp_attr("status", status),
                    ]
                    restart_pts.append(
                        {"timeUnixNano": now_ns, "asInt": str(restarts), "attributes": attrs}
                    )
                    oom_pts.append(
                        {"timeUnixNano": now_ns, "asInt": str(oom), "attributes": attrs}
                    )
                    running_pts.append(
                        {"timeUnixNano": now_ns, "asInt": str(running), "attributes": attrs}
                    )
                    exit_pts.append(
                        {"timeUnixNano": now_ns, "asInt": str(exit_code), "attributes": attrs}
                    )

                payload = {
                    "resourceMetrics": [
                        {
                            "resource": {
                                "attributes": [
                                    otlp_attr("service.name", "docker-state"),
                                    otlp_attr("host.name", HOST_NAME),
                                ]
                            },
                            "scopeMetrics": [
                                {
                                    "scope": {"name": "crash-otel-shipper"},
                                    "metrics": [
                                        {
                                            "name": "docker_container_restart_count",
                                            "gauge": {"dataPoints": restart_pts},
                                        },
                                        {
                                            "name": "docker_container_oom_killed",
                                            "gauge": {"dataPoints": oom_pts},
                                        },
                                        {
                                            "name": "docker_container_running",
                                            "gauge": {"dataPoints": running_pts},
                                        },
                                        {
                                            "name": "docker_container_exit_code",
                                            "gauge": {"dataPoints": exit_pts},
                                        },
                                    ],
                                }
                            ],
                        }
                    ]
                }
                post_otlp("/v1/metrics", payload)
        except Exception as exc:
            sys.stderr.write(f"[crash-otel-shipper] docker state poll error: {exc}\n")
            sys.stderr.flush()

        STOP_EVENT.wait(30)


def main() -> int:
    def _stop(_signum: int, _frame: Any) -> None:
        STOP_EVENT.set()

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)

    threads = [
        threading.Thread(target=journal_tailer, name="journal-tailer", daemon=True),
        threading.Thread(target=romarr_log_tailer, name="romarr-logs", daemon=True),
        threading.Thread(target=docker_event_watcher, name="docker-events", daemon=True),
        threading.Thread(target=docker_state_poller, name="docker-poller", daemon=True),
    ]
    for t in threads:
        t.start()

    while not STOP_EVENT.is_set():
        STOP_EVENT.wait(1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
