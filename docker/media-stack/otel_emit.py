#!/usr/bin/env python3
"""Minimal zero-dependency OTLP/HTTP JSON metrics & logs emitter.

Sends gauge metrics to `<endpoint>/v1/metrics` and structured log records to
`<endpoint>/v1/logs` (default: http://127.0.0.1:4318). Always fails open so
instrumentation never interrupts automation scripts if OTel is unavailable.
"""

from __future__ import annotations

import json
import os
import socket
import time
import urllib.error
import urllib.request
from typing import Any

DEFAULT_OTLP_ENDPOINT = "http://127.0.0.1:4318"
SEVERITY_NUMBERS = {
    "DEBUG": 5,
    "INFO": 9,
    "WARN": 13,
    "WARNING": 13,
    "ERROR": 17,
}


def _endpoint() -> str | None:
    if os.environ.get("OTEL_SDK_DISABLED", "").strip().lower() in ("1", "true", "yes"):
        return None
    base = os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT", DEFAULT_OTLP_ENDPOINT).strip()
    return base.rstrip("/") if base else None


def _any_value(value: Any) -> dict[str, Any]:
    if isinstance(value, bool):
        return {"boolValue": value}
    if isinstance(value, int):
        return {"intValue": str(value)}
    if isinstance(value, float):
        return {"doubleValue": value}
    return {"stringValue": str(value)}


def _kv_list(attrs: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not attrs:
        return []
    return [{"key": str(k), "value": _any_value(v)} for k, v in attrs.items() if v is not None]


def _resource(service_name: str) -> dict[str, Any]:
    return {
        "attributes": _kv_list(
            {
                "service.name": service_name,
                "host.name": socket.gethostname(),
            }
        )
    }


def _post_json(url: str, payload: dict[str, Any], timeout: float = 2.0) -> bool:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout):
            return True
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


def emit_gauges(
    service_name: str,
    metrics: dict[str, int | float],
    attributes: dict[str, Any] | None = None,
) -> bool:
    """Emit one or more numeric gauge data points to OTLP/HTTP /v1/metrics."""
    base = _endpoint()
    if not base or not metrics:
        return False

    now_ns = str(time.time_ns())
    dp_attrs = _kv_list(attributes)
    otel_metrics: list[dict[str, Any]] = []
    for name, val in metrics.items():
        dp: dict[str, Any] = {"timeUnixNano": now_ns}
        if dp_attrs:
            dp["attributes"] = dp_attrs
        if isinstance(val, bool) or isinstance(val, int):
            dp["asInt"] = str(int(val))
        else:
            dp["asDouble"] = float(val)
        otel_metrics.append({"name": name, "gauge": {"dataPoints": [dp]}})

    payload = {
        "resourceMetrics": [
            {
                "resource": _resource(service_name),
                "scopeMetrics": [
                    {
                        "scope": {"name": service_name},
                        "metrics": otel_metrics,
                    }
                ],
            }
        ]
    }
    return _post_json(f"{base}/v1/metrics", payload)


def emit_log(
    service_name: str,
    body: str,
    severity: str = "INFO",
    attributes: dict[str, Any] | None = None,
) -> bool:
    """Emit a structured log record to OTLP/HTTP /v1/logs."""
    base = _endpoint()
    if not base:
        return False

    sev_text = severity.upper()
    sev_num = SEVERITY_NUMBERS.get(sev_text, 9)
    now_ns = str(time.time_ns())
    record: dict[str, Any] = {
        "timeUnixNano": now_ns,
        "observedTimeUnixNano": now_ns,
        "severityNumber": sev_num,
        "severityText": sev_text,
        "body": {"stringValue": body},
    }
    if attributes:
        record["attributes"] = _kv_list(attributes)

    payload = {
        "resourceLogs": [
            {
                "resource": _resource(service_name),
                "scopeLogs": [
                    {
                        "scope": {"name": service_name},
                        "logRecords": [record],
                    }
                ],
            }
        ]
    }
    return _post_json(f"{base}/v1/logs", payload)
