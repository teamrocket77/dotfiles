#!/usr/bin/env python3
"""Scan /kyogre/roms with ClamAV and VirusTotal hash lookups."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

try:
    import otel_emit
except ImportError:
    otel_emit = None

ROM_ROOT = Path(os.environ.get("ROM_ROOT", "/kyogre/roms"))
STATE_DIR = Path(os.environ.get("STATE_DIR", "/var/lib/rom-scanner"))
CLAMAV_CONTAINER = os.environ.get("CLAMAV_CONTAINER", "clamav")
CLAMAV_MAX_BYTES = int(os.environ.get("CLAMAV_MAX_MB", "1950")) * 1024 * 1024
VT_MAX_BYTES = int(os.environ.get("VT_MAX_MB", "650")) * 1024 * 1024
VT_SLEEP_SECONDS = float(os.environ.get("VT_SLEEP_SECONDS", "16"))
VT_MAX_PER_RUN = int(os.environ.get("VT_MAX_PER_RUN", "100"))
VT_API_KEY = os.environ.get("ROMARR_VIRUSTOTAL_API_KEY", "").strip()

EXEC_EXTS = {
    ".exe", ".dll", ".msi", ".bat", ".cmd", ".ps1", ".scr", ".lnk", ".vbs",
    ".com", ".pif", ".sh", ".app", ".dmg", ".pkg", ".jar", ".elf", ".so",
    ".dylib", ".py", ".js",
}
ARCHIVE_EXTS = {".zip", ".7z", ".rar", ".gz", ".tar", ".xz"}
ROM_EXTS = {
    ".nes", ".fds", ".unf", ".sfc", ".smc", ".swc", ".fig",
    ".n64", ".z64", ".v64", ".gb", ".gbc", ".gba", ".nds", ".dsi", ".ids",
    ".3ds", ".cci", ".cxi", ".cia",
    ".rvz", ".gcz", ".ciso", ".gcm", ".iso", ".chd", ".cso", ".pbp",
    ".bin", ".cue", ".img", ".ccd",
    ".nsp", ".xci", ".nsz", ".xcz", ".nup",
    ".wbfs", ".wad", ".wua", ".wud", ".wux",
    ".md", ".gen", ".sms", ".gg", ".pce", ".a26", ".rom",
}
VT_EXTS = EXEC_EXTS | ARCHIVE_EXTS | ROM_EXTS

CLAMAV_SETTLED = {"clean", "infected", "skipped_size"}
VT_SETTLED = {"clean", "flagged", "not_found", "skipped_size", "skipped_ext"}


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest in 1 MiB chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def load_state(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def write_json_atomic(path: Path, payload: dict) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(path)


def record_alert(alerts_log: Path, message: str) -> None:
    print(f"[ALERT] {message}", flush=True)
    ts = datetime.now(timezone.utc).isoformat()
    with alerts_log.open("a", encoding="utf-8") as handle:
        handle.write(f"{ts} [ALERT] {message}\n")


def scan_clamav(path: Path) -> tuple[str | None, str]:
    proc = subprocess.run(
        ["docker", "exec", CLAMAV_CONTAINER, "clamdscan", "--no-summary", "--infected", str(path)],
        capture_output=True,
        text=True,
        timeout=600,
    )
    if proc.returncode == 0:
        return "clean", ""
    if proc.returncode == 1:
        detail = (proc.stdout or proc.stderr).strip() or "malware signature matched"
        return "infected", detail
    detail = (proc.stderr or proc.stdout).strip() or f"exit {proc.returncode}"
    print(f"[WARN] clamdscan failed for {path}: {detail}", flush=True)
    return None, detail


def query_virustotal(digest: str) -> tuple[str | None, dict]:
    req = urllib.request.Request(
        f"https://www.virustotal.com/api/v3/files/{digest}",
        headers={"x-apikey": VT_API_KEY},
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        stats = data.get("data", {}).get("attributes", {}).get("last_analysis_stats", {})
        if stats.get("malicious", 0) > 0 or stats.get("suspicious", 0) > 0:
            return "flagged", stats
        return "clean", stats
    except urllib.error.HTTPError as err:
        if err.code == 404:
            return "not_found", {}
        if err.code == 429:
            return "rate_limited", {}
        print(f"[WARN] VirusTotal HTTP {err.code} for {digest}", flush=True)
        return None, {}
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as err:
        print(f"[WARN] VirusTotal request error for {digest}: {err}", flush=True)
        return None, {}


def iter_files(root: Path) -> list[Path]:
    if not root.is_dir():
        return []
    found: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
        for name in sorted(filenames):
            if not name.startswith("."):
                found.append(Path(dirpath) / name)
    return found


def main() -> int:
    started = time.monotonic()
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    state_path = STATE_DIR / "state.json"
    alerts_log = STATE_DIR / "alerts.log"
    last_run_path = STATE_DIR / "last-run.json"

    state = load_state(state_path)
    if not VT_API_KEY:
        print("[INFO] ROMARR_VIRUSTOTAL_API_KEY not set; running ClamAV only", flush=True)

    counts = {
        "total_files": 0,
        "scanned": 0,
        "cached": 0,
        "clamav_skipped_size": 0,
        "vt_queries": 0,
        "alerts": 0,
    }
    rate_limited = False
    new_state: dict[str, dict] = {}

    for path in iter_files(ROM_ROOT):
        try:
            st = path.stat()
        except OSError:
            continue

        counts["total_files"] += 1
        key = str(path)
        prev = state.get(key)
        if prev and prev.get("size") == st.st_size and prev.get("mtime_ns") == st.st_mtime_ns:
            entry = dict(prev)
        else:
            entry = {"size": st.st_size, "mtime_ns": st.st_mtime_ns}

        clam_done = entry.get("clamav") in CLAMAV_SETTLED
        vt_done = (not VT_API_KEY) or (entry.get("vt") in VT_SETTLED)
        if clam_done and vt_done:
            counts["cached"] += 1
            if entry.get("clamav") == "skipped_size":
                counts["clamav_skipped_size"] += 1
            new_state[key] = entry
            continue

        counts["scanned"] += 1
        digest = entry.get("sha256")

        if not clam_done:
            if st.st_size > CLAMAV_MAX_BYTES:
                entry["clamav"] = "skipped_size"
                counts["clamav_skipped_size"] += 1
            else:
                status, detail = scan_clamav(path)
                if status is not None:
                    entry["clamav"] = status
                    if status == "infected":
                        digest = digest or sha256_file(path)
                        entry["sha256"] = digest
                        counts["alerts"] += 1
                        record_alert(alerts_log, f"ClamAV flagged {path} (sha256={digest}): {detail}")

        if VT_API_KEY and entry.get("vt") not in VT_SETTLED:
            suffix = path.suffix.lower()
            if suffix not in VT_EXTS:
                entry["vt"] = "skipped_ext"
            elif st.st_size > VT_MAX_BYTES:
                entry["vt"] = "skipped_size"
            elif not rate_limited and counts["vt_queries"] < VT_MAX_PER_RUN:
                if counts["vt_queries"] > 0 and VT_SLEEP_SECONDS > 0:
                    time.sleep(VT_SLEEP_SECONDS)
                digest = digest or sha256_file(path)
                entry["sha256"] = digest
                counts["vt_queries"] += 1
                vt_status, stats = query_virustotal(digest)
                if vt_status == "rate_limited":
                    rate_limited = True
                    print("[WARN] VirusTotal rate limit hit; deferring remaining lookups", flush=True)
                elif vt_status is not None:
                    entry["vt"] = vt_status
                    if vt_status == "flagged":
                        counts["alerts"] += 1
                        record_alert(
                            alerts_log,
                            f"VirusTotal flagged {path} (sha256={digest}, stats={stats}) "
                            f"https://www.virustotal.com/gui/file/{digest}",
                        )

        new_state[key] = entry

    write_json_atomic(state_path, new_state)
    summary = {
        "ran_at": datetime.now(timezone.utc).isoformat(),
        "vt_enabled": bool(VT_API_KEY),
        "rate_limited": rate_limited,
        **counts,
    }
    write_json_atomic(last_run_path, summary)
    duration = round(time.monotonic() - started, 3)
    msg = (
        f"rom-scanner: total={counts['total_files']} scanned={counts['scanned']} "
        f"cached={counts['cached']} clamav_skipped_size={counts['clamav_skipped_size']} "
        f"vt_queries={counts['vt_queries']} alerts={counts['alerts']} duration={duration}s"
    )
    print(msg, flush=True)
    if otel_emit is not None:
        otel_emit.emit_gauges(
            "rom-scanner",
            {
                "rom_scanner_total_files": counts["total_files"],
                "rom_scanner_scanned_files": counts["scanned"],
                "rom_scanner_cached_files": counts["cached"],
                "rom_scanner_vt_queries": counts["vt_queries"],
                "rom_scanner_alerts": counts["alerts"],
                "rom_scanner_duration_seconds": duration,
                "rom_scanner_last_run_timestamp_seconds": time.time(),
            },
        )
        otel_emit.emit_log(
            "rom-scanner",
            msg,
            severity="WARN" if counts["alerts"] > 0 else "INFO",
            attributes={
                "total_files": counts["total_files"],
                "scanned": counts["scanned"],
                "cached": counts["cached"],
                "vt_queries": counts["vt_queries"],
                "alerts": counts["alerts"],
                "rate_limited": rate_limited,
                "duration_seconds": duration,
            },
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
