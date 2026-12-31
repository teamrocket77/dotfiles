#!/usr/bin/env python3
"""Interactive Homelab Discord Bot for Tdarr health-check alerts and Radarr/Sonarr replacement."""

from __future__ import annotations

import asyncio
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import discord
from discord import app_commands

DISCORD_BOT_TOKEN = os.environ["DISCORD_BOT_TOKEN"].strip()
DISCORD_CHANNEL_ID = int(os.environ["DISCORD_CHANNEL_ID"].strip())
DISCORD_ALLOWED_USER_ID = int(os.environ["DISCORD_ALLOWED_USER_ID"].strip())

CONFIG_DIR = Path(os.environ.get("MEDIA_CONFIG_DIR", "/home/drif/code/torrenting/media-stack/config"))
STATE_DIR = Path(os.environ.get("STATE_DIRECTORY", "/var/lib/homelab-discord-bot"))
STATE_FILE = STATE_DIR / "state.json"

SONARR_URL = os.environ.get("SONARR_URL", "http://127.0.0.1:8989").rstrip("/")
RADARR_URL = os.environ.get("RADARR_URL", "http://127.0.0.1:7878").rstrip("/")
QB_URL = os.environ.get("QB_URL", "http://127.0.0.1:8081").rstrip("/")
TDARR_URL = os.environ.get("TDARR_URL", "http://127.0.0.1:8266").rstrip("/")

TDARR_POLL_SECONDS = int(os.environ.get("TDARR_POLL_SECONDS", "300"))
DRIVE_POLL_SECONDS = int(os.environ.get("DRIVE_POLL_SECONDS", "900"))
HEALTH_POLL_SECONDS = int(os.environ.get("HEALTH_POLL_SECONDS", "60"))

CPU_WARN_PCT = float(os.environ.get("CPU_WARN_PCT", "75"))
CPU_WARN_MINUTES = int(os.environ.get("CPU_WARN_MINUTES", "15"))
CPU_CRIT_PCT = float(os.environ.get("CPU_CRIT_PCT", "90"))
CPU_CRIT_MINUTES = int(os.environ.get("CPU_CRIT_MINUTES", "10"))
CPU_QUIET_WARN_PCT = float(os.environ.get("CPU_QUIET_WARN_PCT", "50"))
CPU_QUIET_WARN_MINUTES = int(os.environ.get("CPU_QUIET_WARN_MINUTES", "10"))

MEM_WARN_PCT = float(os.environ.get("MEM_WARN_PCT", "85"))
SWAP_WARN_PCT = float(os.environ.get("SWAP_WARN_PCT", "50"))
MEM_WARN_MINUTES = int(os.environ.get("MEM_WARN_MINUTES", "10"))

DISK_THRESHOLDS: dict[str, tuple[float, float]] = {
    "/": (80.0, 90.0),
    "/kyogre": (85.0, 92.0),
}

IGNORED_CONTAINERS = {"openwebui"}

CORE_HTTP_CHECKS: list[tuple[str, str]] = [
    ("Jellyfin", "http://127.0.0.1:8096/health"),
    ("Tunarr", "http://127.0.0.1:8000/"),
    ("Sonarr", "http://127.0.0.1:8989/ping"),
    ("Radarr", "http://127.0.0.1:7878/ping"),
    ("qBittorrent", "http://127.0.0.1:8081/api/v2/app/version"),
    ("Tdarr", "http://127.0.0.1:8266/api/v2/status"),
    ("Immich", "http://127.0.0.1:2283/api/server/ping"),
]
MONITORED_DRIVES = [
    d.strip()
    for d in os.environ.get("MONITORED_DRIVES", "/dev/sda,/dev/sdb,/dev/nvme0n1").split(",")
    if d.strip()
]
ZFS_POOL = os.environ.get("ZFS_POOL", "kyogre").strip()

CRITICAL_ATA_ATTRS = {
    "Reallocated_Sector_Ct",
    "Runtime_Bad_Block",
    "Uncorrectable_Error_Cnt",
    "ECC_Error_Rate",
}
TRACKED_ATA_ATTRS = CRITICAL_ATA_ATTRS | {"CRC_Error_Count", "Wear_Leveling_Count"}


def read_arr_key(app: str) -> str:
    xml_path = CONFIG_DIR / app / "config.xml"
    xml = xml_path.read_text(encoding="utf-8")
    m = re.search(r"<ApiKey>([^<]+)</ApiKey>", xml)
    if not m:
        raise RuntimeError(f"ApiKey not found in {xml_path}")
    return m.group(1).strip()


def http_json(
    url: str,
    method: str = "GET",
    body: Any = None,
    headers: dict[str, str] | None = None,
    timeout: int = 20,
) -> Any:
    hdrs = dict(headers or {})
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8")
        return json.loads(raw) if raw else None


def load_state() -> dict[str, Any]:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    if STATE_FILE.is_file():
        try:
            return json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"alerts": {}, "ignored": [], "replaced": [], "drives": {}, "last_zfs_scrub": "", "zfs_alert_sig": ""}


def save_state(state: dict[str, Any]) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
    tmp.replace(STATE_FILE)


def file_key(path: str) -> str:
    return hashlib.sha1(path.encode("utf-8")).hexdigest()[:16]


def to_host_path(tdarr_path: str) -> str:
    if tdarr_path.startswith("/media/movies/"):
        return "/kyogre/movies/" + tdarr_path[len("/media/movies/") :]
    if tdarr_path.startswith("/media/shows/"):
        return "/kyogre/shows/" + tdarr_path[len("/media/shows/") :]
    return tdarr_path


def replace_radarr_movie(movie_id: int) -> str:
    rkey = read_arr_key("radarr")
    hdrs = {"X-Api-Key": rkey}
    movie = http_json(f"{RADARR_URL}/api/v3/movie/{movie_id}", headers=hdrs)
    title = f"{movie.get('title')} ({movie.get('year')})"
    history = http_json(f"{RADARR_URL}/api/v3/history/movie?movieId={movie_id}", headers=hdrs) or []
    grab = next((h for h in history if h.get("eventType") == "grabbed"), None)
    blocklisted = False
    if grab:
        try:
            http_json(f"{RADARR_URL}/api/v3/history/failed/{grab['id']}", method="POST", body={}, headers=hdrs)
            blocklisted = True
        except Exception:
            pass
    mfile = movie.get("movieFile") or {}
    deleted = False
    if mfile.get("id"):
        http_json(f"{RADARR_URL}/api/v3/moviefile/{mfile['id']}", method="DELETE", headers=hdrs)
        deleted = True
    if not movie.get("monitored"):
        movie["monitored"] = True
        http_json(f"{RADARR_URL}/api/v3/movie/{movie_id}", method="PUT", body=movie, headers=hdrs)
    http_json(
        f"{RADARR_URL}/api/v3/command",
        method="POST",
        body={"name": "MoviesSearch", "movieIds": [movie_id]},
        headers=hdrs,
    )
    return f"Radarr **{title}**: blocklisted={blocklisted}, file_deleted={deleted}, fresh search triggered."


def replace_sonarr_episode(series_id: int, episode_id: int) -> str:
    skey = read_arr_key("sonarr")
    hdrs = {"X-Api-Key": skey}
    series = http_json(f"{SONARR_URL}/api/v3/series/{series_id}", headers=hdrs)
    ep = http_json(f"{SONARR_URL}/api/v3/episode/{episode_id}", headers=hdrs)
    label = f"{series.get('title')} S{int(ep.get('seasonNumber') or 0):02d}E{int(ep.get('episodeNumber') or 0):02d} ({ep.get('title')})"
    history = http_json(
        f"{SONARR_URL}/api/v3/history/series?seriesId={series_id}&seasonNumber={ep.get('seasonNumber', 1)}",
        headers=hdrs,
    ) or []
    grab = next(
        (h for h in history if h.get("eventType") == "grabbed" and int(h.get("episodeId") or -1) == episode_id),
        None,
    )
    blocklisted = False
    if grab:
        try:
            http_json(f"{SONARR_URL}/api/v3/history/failed/{grab['id']}", method="POST", body={}, headers=hdrs)
            blocklisted = True
        except Exception:
            pass
    deleted = False
    if ep.get("episodeFileId"):
        http_json(f"{SONARR_URL}/api/v3/episodefile/{ep['episodeFileId']}", method="DELETE", headers=hdrs)
        deleted = True
    http_json(
        f"{SONARR_URL}/api/v3/command",
        method="POST",
        body={"name": "EpisodeSearch", "episodeIds": [episode_id]},
        headers=hdrs,
    )
    return f"Sonarr **{label}**: blocklisted={blocklisted}, file_deleted={deleted}, fresh search triggered."


RELEASE_NOISE_RE = re.compile(
    r"(?:\b(?:1080p|720p|2160p|480p|4k|uhd|hdr|bluray|blu-ray|bdrip|brrip|"
    r"web-dl|webdl|webrip|web|dvdrip|hdtv|remux|remastered|proper|repack|"
    r"extended|theatrical|unrated|criterion|x264|x265|h\.?264|h\.?265|hevc|"
    r"xvid|av1|10bit|aac|ac3|eac3|ddp|dd|dts|flac|5\.1|2\.0|6ch|hard\s*subbed|"
    r"eng|ita|kor|multi|multisub|dual)\b)",
    re.IGNORECASE,
)


def _normalize_title(text: str) -> str:
    cleaned = text.lower().replace("&", " and ")
    cleaned = re.sub(r"[^a-z0-9]+", " ", cleaned)
    return " ".join(cleaned.split())


def _parse_movie_query(filename: str) -> tuple[str, int | None]:
    name = Path(filename).stem
    name = re.sub(r"\[[^\]]*\]", " ", name)
    year: int | None = None
    ym = re.search(r"(?:^|[\s.(\-_])(19\d{2}|20[0-3]\d)(?:$|[\s.)\-_])", name)
    if ym:
        year = int(ym.group(1))
        name = name[: ym.start()]
    name = re.sub(r"\([^)]*\)", " ", name)
    name = re.sub(r"[._]+", " ", name)
    noise = RELEASE_NOISE_RE.search(name)
    if noise:
        name = name[: noise.start()]
    return re.sub(r"\s+", " ", name).strip(" -_"), year


def _pick_movie_match(candidates: list[dict[str, Any]], query: str, year: int | None) -> dict[str, Any] | None:
    norm_q = _normalize_title(query)
    if not norm_q:
        return None
    best: tuple[int, dict[str, Any]] | None = None
    for item in candidates:
        titles = [item.get("title", ""), item.get("originalTitle", "")]
        for alt in item.get("alternateTitles") or []:
            if isinstance(alt, dict) and alt.get("title"):
                titles.append(alt["title"])
        norm_titles = {_normalize_title(t) for t in titles if t}
        item_year = item.get("year")
        year_ok = year is None or (item_year is not None and abs(int(item_year) - year) <= 1)
        if norm_q in norm_titles and year_ok:
            score = 100 + (10 if year is not None and item_year == year else 0)
            if best is None or score > best[0]:
                best = (score, item)
    return best[1] if best else None


def replace_by_file_path(tdarr_path: str) -> str:
    host_path = to_host_path(tdarr_path)
    if host_path.startswith("/kyogre/movies/"):
        rkey = read_arr_key("radarr")
        hdrs = {"X-Api-Key": rkey}
        movies = http_json(f"{RADARR_URL}/api/v3/movie", headers=hdrs) or []
        for m in movies:
            mfile = m.get("movieFile") or {}
            if mfile.get("path") == host_path or (
                m.get("path") and host_path.startswith(str(m["path"]).rstrip("/") + "/")
            ):
                return replace_radarr_movie(int(m["id"]))

        # Fallback for loose/unmapped movie files directly inside /kyogre/movies
        query, year = _parse_movie_query(Path(host_path).name)
        if query:
            existing = _pick_movie_match(movies, query, year)
            if existing:
                orphan_deleted = False
                p = Path(host_path)
                if p.is_file():
                    p.unlink()
                    orphan_deleted = True
                msg = replace_radarr_movie(int(existing["id"]))
                return f"{msg} (removed loose file={orphan_deleted})"

            term = urllib.parse.quote(f"{query} {year}" if year else query)
            results = http_json(f"{RADARR_URL}/api/v3/movie/lookup?term={term}", headers=hdrs) or []
            match = _pick_movie_match(results[:10], query, year)
            if match:
                profiles = http_json(f"{RADARR_URL}/api/v3/qualityprofile", headers=hdrs) or []
                prof = next(
                    (p for p in profiles if str(p.get("name", "")).lower() == "hd bluray + web"),
                    profiles[0] if profiles else None,
                )
                if not prof:
                    raise RuntimeError("No Radarr quality profile available")
                tmdb_id = match["tmdbId"]
                payload = http_json(f"{RADARR_URL}/api/v3/movie/lookup/tmdb?tmdbId={tmdb_id}", headers=hdrs)
                payload["qualityProfileId"] = int(prof["id"])
                payload["rootFolderPath"] = "/kyogre/movies"
                payload["monitored"] = True
                payload["minimumAvailability"] = "released"
                payload["addOptions"] = {"searchForMovie": True}
                created = http_json(f"{RADARR_URL}/api/v3/movie", method="POST", body=payload, headers=hdrs)
                orphan_deleted = False
                p = Path(host_path)
                if p.is_file():
                    p.unlink()
                    orphan_deleted = True
                return (
                    f"Radarr **{created.get('title')} ({created.get('year')})**: "
                    f"added & monitored, loose_file_deleted={orphan_deleted}, fresh search triggered."
                )

        raise RuntimeError(f"No matching Radarr movie found for `{host_path}`")

    if host_path.startswith("/kyogre/shows/"):
        skey = read_arr_key("sonarr")
        hdrs = {"X-Api-Key": skey}
        series_list = http_json(f"{SONARR_URL}/api/v3/series", headers=hdrs) or []
        for s in series_list:
            spath = str(s.get("path") or "").rstrip("/")
            if spath and host_path.startswith(spath + "/"):
                sid = int(s["id"])
                ep_files = http_json(f"{SONARR_URL}/api/v3/episodefile?seriesId={sid}", headers=hdrs) or []
                ef = next((f for f in ep_files if f.get("path") == host_path), None)
                if ef:
                    eps = http_json(f"{SONARR_URL}/api/v3/episode?seriesId={sid}", headers=hdrs) or []
                    ep = next((e for e in eps if e.get("episodeFileId") == ef["id"]), None)
                    if ep:
                        return replace_sonarr_episode(sid, int(ep["id"]))
        raise RuntimeError(f"No matching Sonarr episode found for `{host_path}`")

    raise RuntimeError(f"Unsupported media path `{host_path}`")


def fetch_tdarr_health_errors() -> list[dict[str, Any]]:
    resp = http_json(
        f"{TDARR_URL}/api/v2/client/status-tables",
        method="POST",
        body={
            "data": {
                "start": 0,
                "pageSize": 50,
                "filters": [],
                "sorts": [],
                "opts": {"table": "table6"},
            }
        },
        timeout=15,
    )
    if isinstance(resp, dict):
        return list(resp.get("array") or [])
    return []


def fetch_tdarr_summary() -> dict[str, int]:
    counts: dict[str, int] = {}
    for key, label in [
        ("table4", "health_queued"),
        ("table5", "health_ok"),
        ("table6", "health_error"),
    ]:
        try:
            resp = http_json(
                f"{TDARR_URL}/api/v2/client/status-tables",
                method="POST",
                body={
                    "data": {
                        "start": 0,
                        "pageSize": 1,
                        "filters": [],
                        "sorts": [],
                        "opts": {"table": key},
                    }
                },
                timeout=10,
            )
            counts[label] = int((resp or {}).get("totalCount") or 0)
        except Exception:
            counts[label] = -1
    return counts


def collect_drive_health() -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for dev in MONITORED_DRIVES:
        if not Path(dev).exists():
            continue
        proc = subprocess.run(
            ["smartctl", "-j", "-i", "-H", "-A", dev],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        try:
            data = json.loads(proc.stdout)
        except Exception as exc:
            results.append({"device": dev, "error": f"smartctl parse error: {exc}"})
            continue

        is_nvme = "nvme_smart_health_information_log" in data
        ata_attrs: dict[str, dict[str, int]] = {}
        for row in (data.get("ata_smart_attributes") or {}).get("table") or []:
            name = str(row.get("name") or "")
            if name in TRACKED_ATA_ATTRS:
                ata_attrs[name] = {
                    "value": int(row.get("value") or 0),
                    "raw": int((row.get("raw") or {}).get("value") or 0),
                }
        nvme_log = data.get("nvme_smart_health_information_log") or {}
        results.append(
            {
                "device": dev,
                "model": str(data.get("model_name") or dev),
                "serial": str(data.get("serial_number") or dev),
                "firmware": str(data.get("firmware_version") or ""),
                "is_nvme": is_nvme,
                "passed": bool((data.get("smart_status") or {}).get("passed", False)),
                "temp_c": int((data.get("temperature") or {}).get("current") or 0),
                "poh": int((data.get("power_on_time") or {}).get("hours") or 0),
                "ata": ata_attrs,
                "nvme": {
                    "percentage_used": int(nvme_log.get("percentage_used") or 0),
                    "available_spare": int(nvme_log.get("available_spare") or 100),
                    "media_errors": int(nvme_log.get("media_errors") or 0),
                    "critical_warning": int(nvme_log.get("critical_warning") or 0),
                }
                if is_nvme
                else None,
            }
        )
    return results


def collect_zfs_status() -> dict[str, Any]:
    proc = subprocess.run(
        ["zpool", "status", ZFS_POOL],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    if proc.returncode != 0:
        return {"pool": ZFS_POOL, "state": "UNAVAILABLE", "error": proc.stderr.strip() or proc.stdout.strip()}
    out = proc.stdout
    state_m = re.search(r"^\s*state:\s*(\S+)", out, re.M)
    scan_m = re.search(r"^\s*scan:\s*(.+)$", out, re.M)
    errors_m = re.search(r"^\s*errors:\s*(.+)$", out, re.M)
    vdev_errors: list[str] = []
    in_config = False
    for line in out.splitlines():
        if re.match(r"^\s*NAME\s+STATE\s+READ\s+WRITE\s+CKSUM", line):
            in_config = True
            continue
        if in_config:
            if not line.strip():
                in_config = False
                continue
            parts = line.split()
            if len(parts) >= 5:
                vname, vstate, r_err, w_err, c_err = parts[0], parts[1], parts[2], parts[3], parts[4]
                if vstate != "ONLINE" or r_err != "0" or w_err != "0" or c_err != "0":
                    vdev_errors.append(f"{vname} ({vstate} R:{r_err} W:{w_err} C:{c_err})")
    return {
        "pool": ZFS_POOL,
        "state": state_m.group(1) if state_m else "UNKNOWN",
        "scan": scan_m.group(1).strip() if scan_m else "none",
        "errors": errors_m.group(1).strip() if errors_m else "unknown",
        "vdev_errors": vdev_errors,
    }


def evaluate_drive_issues(drives: list[dict[str, Any]], zfs: dict[str, Any], state: dict[str, Any]) -> tuple[list[str], bool]:
    issues: list[str] = []
    changed = False
    saved_drives = state.setdefault("drives", {})

    for d in drives:
        if d.get("error"):
            issues.append(f"`{d['device']}`: {d['error']}")
            continue
        serial = d["serial"]
        label = f"{d['model']} (`{d['device']}` · `{serial[-6:]}`)"
        prev = saved_drives.get(serial)
        cur_snapshot: dict[str, int] = {
            "passed": 1 if d["passed"] else 0,
            "temp_c": d["temp_c"],
        }
        if not d["passed"]:
            issues.append(f"🚨 {label}: **SMART OVERALL HEALTH FAILED**")

        temp_limit = 70 if d["is_nvme"] else 55
        if d["temp_c"] >= temp_limit:
            issues.append(f"🌡️ {label}: high temperature **{d['temp_c']}°C** (threshold {temp_limit}°C)")

        if d["is_nvme"] and d["nvme"]:
            nv = d["nvme"]
            cur_snapshot.update(
                {
                    "media_errors": nv["media_errors"],
                    "critical_warning": nv["critical_warning"],
                    "percentage_used": nv["percentage_used"],
                }
            )
            if nv["critical_warning"] > 0:
                issues.append(f"🚨 {label}: NVMe `critical_warning={nv['critical_warning']}`")
            if nv["media_errors"] > 0:
                issues.append(f"🚨 {label}: NVMe `media_errors={nv['media_errors']}`")
            if nv["percentage_used"] >= 80:
                issues.append(f"⚠️ {label}: NVMe endurance used **{nv['percentage_used']}%**")
        else:
            for attr_name in CRITICAL_ATA_ATTRS | {"CRC_Error_Count"}:
                raw_val = (d["ata"].get(attr_name) or {}).get("raw", 0)
                cur_snapshot[attr_name] = raw_val
                prev_val = (prev or {}).get(attr_name, raw_val)
                if attr_name in CRITICAL_ATA_ATTRS and raw_val > 0:
                    issues.append(f"🚨 {label}: `{attr_name}={raw_val}` (was {prev_val})")
                elif attr_name == "CRC_Error_Count" and prev is not None and raw_val > prev_val:
                    issues.append(f"⚠️ {label}: `CRC_Error_Count` increased **{prev_val} → {raw_val}** (check SATA cable/port)")

        if prev is None:
            saved_drives[serial] = cur_snapshot
            changed = True
        else:
            for k, v in cur_snapshot.items():
                if k == "temp_c":
                    continue
                if prev.get(k) != v:
                    prev[k] = v
                    changed = True

    if zfs.get("state") != "ONLINE":
        issues.append(f"🚨 ZFS pool `{zfs['pool']}` state is **{zfs.get('state')}** ({zfs.get('error') or zfs.get('errors')})")
    if zfs.get("vdev_errors"):
        issues.append(f"🚨 ZFS `{zfs['pool']}` vdev errors: " + ", ".join(zfs["vdev_errors"]))
    scan = str(zfs.get("scan") or "")
    if "scrub repaired" in scan and not ("repaired 0B" in scan and "with 0 errors" in scan):
        issues.append(f"⚠️ ZFS `{zfs['pool']}` scrub warning: `{scan}`")
    if zfs.get("errors") and zfs["errors"] != "No known data errors":
        issues.append(f"🚨 ZFS `{zfs['pool']}` reports: `{zfs['errors']}`")

    return issues, changed


def build_drives_embed(title: str = "💾 Samsung 870 EVO, NVMe & ZFS Health") -> discord.Embed:
    drives = collect_drive_health()
    zfs = collect_zfs_status()
    issues, _ = evaluate_drive_issues(drives, zfs, load_state())
    embed = discord.Embed(
        title=title,
        color=0xE74C3C if issues else 0x2ECC71,
    )
    for d in drives:
        if d.get("error"):
            embed.add_field(name=f"❌ {d['device']}", value=d["error"], inline=False)
            continue
        icon = "✅" if d["passed"] else "🚨"
        if d["is_nvme"] and d["nvme"]:
            nv = d["nvme"]
            val = (
                f"SMART: **{icon} {'PASSED' if d['passed'] else 'FAILED'}** · Temp: **{d['temp_c']}°C** · POH: `{d['poh']:,}h`\n"
                f"Wear Used: **{nv['percentage_used']}%** (Spare: {nv['available_spare']}%) · "
                f"Media Errors: `{nv['media_errors']}` · Crit Warn: `{nv['critical_warning']}`"
            )
        else:
            ata = d["ata"]
            wear = (ata.get("Wear_Leveling_Count") or {}).get("value", "?")
            realloc = (ata.get("Reallocated_Sector_Ct") or {}).get("raw", 0)
            uncorr = (ata.get("Uncorrectable_Error_Cnt") or {}).get("raw", 0)
            ecc = (ata.get("ECC_Error_Rate") or {}).get("raw", 0)
            badblk = (ata.get("Runtime_Bad_Block") or {}).get("raw", 0)
            crc = (ata.get("CRC_Error_Count") or {}).get("raw", 0)
            val = (
                f"SMART: **{icon} {'PASSED' if d['passed'] else 'FAILED'}** · Temp: **{d['temp_c']}°C** · POH: `{d['poh']:,}h` · FW: `{d['firmware']}`\n"
                f"Health Left: **{wear}%** · Realloc: `{realloc}` · Uncorr: `{uncorr}` · ECC: `{ecc}` · BadBlk: `{badblk}` · CRC: `{crc}`"
            )
        embed.add_field(name=f"{d['model']} (`{d['device']}` · `{d['serial'][-6:]}`)", value=val, inline=False)

    zfs_icon = "✅" if zfs.get("state") == "ONLINE" and not zfs.get("vdev_errors") else "🚨"
    zfs_val = f"State: **{zfs_icon} {zfs.get('state')}** · Errors: `{zfs.get('errors', 'unknown')}`\nLast scrub: `{zfs.get('scan', 'none')}`"
    embed.add_field(name=f"ZFS Pool `{zfs['pool']}` (2x Samsung 870 EVO stripe)", value=zfs_val, inline=False)
    if issues:
        embed.add_field(name="⚠️ Active Warnings", value="\n".join(issues)[:1024], inline=False)
    embed.set_footer(text="smartd (Sun 2AM short / 1st 3AM long) · ZFS scrub (Sun 4AM) · Bot polls every 15m")
    return embed


def read_proc_cpu_totals() -> tuple[int, int]:
    first = Path("/proc/stat").read_text(encoding="utf-8").splitlines()[0]
    nums = [int(x) for x in first.split()[1:]]
    idle = nums[3] + (nums[4] if len(nums) > 4 else 0)
    total = sum(nums)
    return idle, total


def read_mem_stats() -> tuple[float, float, float, float]:
    mem_info: dict[str, int] = {}
    for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) >= 2:
            mem_info[parts[0].rstrip(":")] = int(parts[1]) * 1024
    mem_total = max(mem_info.get("MemTotal", 1), 1)
    mem_avail = mem_info.get("MemAvailable", 0)
    mem_pct = (1.0 - mem_avail / mem_total) * 100.0
    swap_total = mem_info.get("SwapTotal", 0)
    swap_free = mem_info.get("SwapFree", 0)
    swap_pct = ((swap_total - swap_free) / swap_total * 100.0) if swap_total > 0 else 0.0
    return mem_pct, swap_pct, (mem_total - mem_avail) / 1e9, mem_total / 1e9


def inspect_all_containers() -> list[dict[str, Any]]:
    ids = subprocess.check_output(["docker", "ps", "-aq"], text=True, timeout=10).split()
    if not ids:
        return []
    raw = subprocess.check_output(["docker", "inspect", *ids], text=True, timeout=15)
    parsed = json.loads(raw)
    out: list[dict[str, Any]] = []
    for c in parsed:
        name = str(c.get("Name") or "").lstrip("/")
        if not name or name in IGNORED_CONTAINERS:
            continue
        st = c.get("State") or {}
        health = (st.get("Health") or {}).get("Status") or ""
        out.append(
            {
                "name": name,
                "status": str(st.get("Status") or "unknown"),
                "running": bool(st.get("Running", False)),
                "oom_killed": bool(st.get("OOMKilled", False)),
                "exit_code": int(st.get("ExitCode") or 0),
                "restart_count": int(c.get("RestartCount") or 0),
                "health": str(health),
            }
        )
    return out


def probe_http_endpoint(url: str, timeout: int = 6) -> tuple[bool, str]:
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            code = getattr(resp, "status", 200)
            return (200 <= code < 400), f"HTTP {code}"
    except urllib.error.HTTPError as exc:
        if 200 <= exc.code < 400 or exc.code in (401, 403):
            return True, f"HTTP {exc.code}"
        return False, f"HTTP {exc.code}"
    except Exception as exc:
        return False, str(exc)


def check_gluetun_vpn(containers: list[dict[str, Any]]) -> tuple[bool, str]:
    g = next((c for c in containers if c["name"] == "gluetun"), None)
    if not g:
        return False, "container `gluetun` not found"
    if not g["running"]:
        return False, f"container `gluetun` status is `{g['status']}` (exit {g['exit_code']})"
    if g["health"] and g["health"] != "healthy":
        return False, f"container `gluetun` health is `{g['health']}` (VPN tunnel check failing)"
    return True, "healthy"


def build_status_embed() -> discord.Embed:
    load1, load5, load15 = os.getloadavg()
    cpus = os.cpu_count() or 1
    mem_info: dict[str, int] = {}
    for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) >= 2:
            mem_info[parts[0].rstrip(":")] = int(parts[1]) * 1024
    mem_total = mem_info.get("MemTotal", 1)
    mem_avail = mem_info.get("MemAvailable", 0)
    mem_pct = (1.0 - mem_avail / mem_total) * 100.0

    root_u = shutil.disk_usage("/")
    kyogre_u = shutil.disk_usage("/kyogre")

    qb_str = "unavailable"
    try:
        mode = urllib.request.urlopen(f"{QB_URL}/api/v2/transfer/speedLimitsMode", timeout=5).read().decode().strip()
        tx = http_json(f"{QB_URL}/api/v2/transfer/info", timeout=5)
        dl_mb = (tx.get("dl_info_speed") or 0) / 1048576.0
        up_mb = (tx.get("up_info_speed") or 0) / 1048576.0
        qb_str = f"{'🌙 Throttled' if mode == '1' else '⚡ Full Speed'} (↓ {dl_mb:.2f} MB/s · ↑ {up_mb:.2f} MB/s)"
    except Exception:
        pass

    tdarr_str = "unavailable"
    try:
        ts = fetch_tdarr_summary()
        if ts["health_ok"] >= 0:
            tdarr_str = f"Queued: **{ts['health_queued']}** · Healthy: **{ts['health_ok']}** · Errors: **{ts['health_error']}**"
    except Exception:
        pass

    down_containers = []
    try:
        out = subprocess.check_output(
            ["docker", "ps", "-a", "--format", "{{.Names}}\t{{.Status}}"],
            text=True,
            timeout=10,
        )
        for line in out.splitlines():
            name, _, st = line.partition("\t")
            if name == "openwebui":
                continue
            if not st.startswith("Up") or "unhealthy" in st.lower():
                down_containers.append(f"{name} ({st})")
    except Exception:
        pass

    drives_str = "unavailable"
    try:
        drives = collect_drive_health()
        zfs = collect_zfs_status()
        parts = []
        for d in drives:
            if d.get("error"):
                parts.append(f"{d['device']} ❌")
            else:
                parts.append(f"`{Path(d['device']).name}` {'✅' if d['passed'] else '🚨'} {d['temp_c']}°C")
        parts.append(f"`{zfs['pool']}` {'✅' if zfs.get('state') == 'ONLINE' else '🚨'} {zfs.get('state')}")
        drives_str = " · ".join(parts)
    except Exception:
        pass

    embed = discord.Embed(
        title="🖥️ NixOS Homelab Status",
        color=0xE74C3C if down_containers else 0x2ECC71,
    )
    embed.add_field(name="CPU Load", value=f"`{load1:.2f} / {load5:.2f} / {load15:.2f}` ({cpus} threads)", inline=True)
    embed.add_field(name="Memory", value=f"**{mem_pct:.1f}%** used ({(mem_total - mem_avail)/1e9:.1f} / {mem_total/1e9:.1f} GB)", inline=True)
    embed.add_field(
        name="Storage",
        value=f"`/`: **{(root_u.used/root_u.total)*100:.0f}%** ({root_u.free/1e9:.0f} GB free)\n`/kyogre`: **{(kyogre_u.used/kyogre_u.total)*100:.0f}%** ({kyogre_u.free/1e12:.2f} TB free)",
        inline=False,
    )
    embed.add_field(name="Drives & ZFS", value=drives_str, inline=False)
    embed.add_field(name="qBittorrent", value=qb_str, inline=False)
    embed.add_field(name="Tdarr Health Checks", value=tdarr_str, inline=False)
    embed.add_field(
        name="Containers",
        value="All healthy ✅" if not down_containers else "⚠️ " + ", ".join(down_containers),
        inline=False,
    )
    return embed


class ActionView(discord.ui.View):
    def __init__(self, action_key: str, replace_label: str = "Replace in Radarr/Sonarr") -> None:
        super().__init__(timeout=None)
        self.add_item(
            discord.ui.Button(
                label=replace_label,
                style=discord.ButtonStyle.danger,
                emoji="🔄",
                custom_id=f"replace:{action_key}",
            )
        )
        self.add_item(
            discord.ui.Button(
                label="Ignore",
                style=discord.ButtonStyle.secondary,
                emoji="⏭️",
                custom_id=f"ignore:{action_key}",
            )
        )


class HomelabBot(discord.Client):
    def __init__(self) -> None:
        intents = discord.Intents.default()
        super().__init__(intents=intents)
        self.tree = app_commands.CommandTree(self)
        self._poller_started = False
        self._active_alerts: dict[str, dict[str, Any]] = {}
        self._last_cpu_pct: float | None = None
        self._last_mem_pct: float | None = None
        self._last_swap_pct: float | None = None

    async def on_ready(self) -> None:
        print(f"Logged in as {self.user} (id={self.user.id if self.user else '?'})", flush=True)
        channel = self.get_channel(DISCORD_CHANNEL_ID)
        if channel is None:
            channel = await self.fetch_channel(DISCORD_CHANNEL_ID)
        guild = getattr(channel, "guild", None)
        if guild is not None:
            self.tree.copy_global_to(guild=guild)
            synced = await self.tree.sync(guild=guild)
            print(f"Synced {len(synced)} slash commands to guild {guild.name} ({guild.id})", flush=True)
        if not self._poller_started:
            self._poller_started = True
            self.loop.create_task(self.tdarr_poll_loop())
            self.loop.create_task(self.drive_health_poll_loop())
            self.loop.create_task(self.system_health_poll_loop())

    async def _set_alert(
        self,
        channel: Any,
        alert_id: str,
        active: bool,
        *,
        severity: str = "warn",
        title: str = "",
        detail: str = "",
        recovery_title: str = "",
        recovery_detail: str = "",
    ) -> None:
        prev = self._active_alerts.get(alert_id)
        if active:
            if prev and prev.get("severity") == severity:
                prev["detail"] = detail
                return
            self._active_alerts[alert_id] = {
                "severity": severity,
                "title": title,
                "detail": detail,
                "since": int(time.time()),
            }
            color = 0xE74C3C if severity == "crit" else 0xF39C12
            embed = discord.Embed(title=title, description=detail[:3900], color=color)
            embed.set_footer(text=f"NixOS Homelab Monitor · alert={alert_id}")
            await channel.send(embed=embed)
        elif prev:
            self._active_alerts.pop(alert_id, None)
            embed = discord.Embed(
                title=recovery_title or f"✅ Recovered: {prev.get('title', alert_id)}",
                description=(recovery_detail or "Condition returned to normal.")[:3900],
                color=0x2ECC71,
            )
            embed.set_footer(text=f"NixOS Homelab Monitor · alert={alert_id}")
            await channel.send(embed=embed)

    async def system_health_poll_loop(self) -> None:
        await self.wait_until_ready()
        prev_cpu = read_proc_cpu_totals()
        cpu_warn_streak = 0
        cpu_crit_streak = 0
        cpu_quiet_streak = 0
        mem_streak = 0
        unhealthy_streaks: dict[str, int] = {}
        http_fail_streaks: dict[str, int] = {}
        vpn_fail_streak = 0
        prev_restarts: dict[str, int] = {}
        seeded_containers = False

        while not self.is_closed():
            await asyncio.sleep(HEALTH_POLL_SECONDS)
            try:
                channel = self.get_channel(DISCORD_CHANNEL_ID) or await self.fetch_channel(DISCORD_CHANNEL_ID)

                # 1. Sustained CPU utilization
                cur_cpu = read_proc_cpu_totals()
                d_idle = cur_cpu[0] - prev_cpu[0]
                d_total = max(cur_cpu[1] - prev_cpu[1], 1)
                prev_cpu = cur_cpu
                cpu_pct = max(0.0, min(100.0, (1.0 - d_idle / d_total) * 100.0))
                self._last_cpu_pct = cpu_pct
                load1, load5, load15 = os.getloadavg()
                hour = datetime.datetime.now().hour
                in_quiet = 17 <= hour < 21

                cpu_crit_streak = cpu_crit_streak + 1 if cpu_pct >= CPU_CRIT_PCT else 0
                cpu_warn_streak = cpu_warn_streak + 1 if cpu_pct >= CPU_WARN_PCT else 0
                cpu_quiet_streak = cpu_quiet_streak + 1 if (in_quiet and cpu_pct >= CPU_QUIET_WARN_PCT) else 0

                if cpu_crit_streak >= CPU_CRIT_MINUTES:
                    await self._set_alert(
                        channel,
                        "host_cpu",
                        True,
                        severity="crit",
                        title="🚨 Critical Sustained Host CPU",
                        detail=f"Total host CPU has been **≥ {CPU_CRIT_PCT:.0f}%** for **{cpu_crit_streak} min** (now **{cpu_pct:.1f}%**, load `{load1:.2f} / {load5:.2f} / {load15:.2f}`).",
                    )
                elif cpu_warn_streak >= CPU_WARN_MINUTES:
                    await self._set_alert(
                        channel,
                        "host_cpu",
                        True,
                        severity="warn",
                        title="⚠️ High Sustained Host CPU",
                        detail=f"Total host CPU has been **≥ {CPU_WARN_PCT:.0f}%** for **{cpu_warn_streak} min** (now **{cpu_pct:.1f}%**, load `{load1:.2f} / {load5:.2f} / {load15:.2f}`).",
                    )
                elif cpu_quiet_streak >= CPU_QUIET_WARN_MINUTES:
                    await self._set_alert(
                        channel,
                        "host_cpu",
                        True,
                        severity="warn",
                        title="🌙 Quiet-Hours CPU High (5 PM – 9 PM)",
                        detail=f"Total host CPU has been **≥ {CPU_QUIET_WARN_PCT:.0f}%** for **{cpu_quiet_streak} min** during quiet hours (now **{cpu_pct:.1f}%**, load `{load1:.2f} / {load5:.2f} / {load15:.2f}`).",
                    )
                elif cpu_pct < (CPU_QUIET_WARN_PCT - 5.0 if in_quiet else CPU_WARN_PCT - 10.0):
                    await self._set_alert(
                        channel,
                        "host_cpu",
                        False,
                        recovery_title="✅ Host CPU Recovered",
                        recovery_detail=f"Total host CPU settled to **{cpu_pct:.1f}%** (load `{load1:.2f} / {load5:.2f} / {load15:.2f}`).",
                    )

                # 2. Host Memory & Swap pressure
                mem_pct, swap_pct, mem_used_gb, mem_total_gb = read_mem_stats()
                self._last_mem_pct = mem_pct
                self._last_swap_pct = swap_pct
                mem_high = mem_pct >= MEM_WARN_PCT or swap_pct >= SWAP_WARN_PCT
                mem_streak = mem_streak + 1 if mem_high else 0
                if mem_streak >= MEM_WARN_MINUTES:
                    await self._set_alert(
                        channel,
                        "host_memory",
                        True,
                        severity="crit" if mem_pct >= 93.0 else "warn",
                        title="🚨 High Host Memory Pressure" if mem_pct >= 93.0 else "⚠️ High Host Memory Usage",
                        detail=f"RAM **{mem_pct:.1f}%** ({mem_used_gb:.1f}/{mem_total_gb:.1f} GB) · Swap **{swap_pct:.1f}%** sustained for **{mem_streak} min**.",
                    )
                elif mem_pct < (MEM_WARN_PCT - 5.0) and swap_pct < (SWAP_WARN_PCT - 5.0):
                    await self._set_alert(
                        channel,
                        "host_memory",
                        False,
                        recovery_title="✅ Host Memory Recovered",
                        recovery_detail=f"RAM now **{mem_pct:.1f}%** ({mem_used_gb:.1f}/{mem_total_gb:.1f} GB) · Swap **{swap_pct:.1f}%**.",
                    )

                # 3. Storage capacity (/ and /kyogre)
                for mount, (warn_p, crit_p) in DISK_THRESHOLDS.items():
                    if not Path(mount).exists():
                        continue
                    u = shutil.disk_usage(mount)
                    used_pct = (u.used / max(u.total, 1)) * 100.0
                    free_str = f"{u.free / 1e12:.2f} TB" if u.total >= 1e12 else f"{u.free / 1e9:.0f} GB"
                    aid = f"disk:{mount}"
                    if used_pct >= crit_p:
                        await self._set_alert(
                            channel,
                            aid,
                            True,
                            severity="crit",
                            title=f"🚨 Storage Critical: `{mount}` ({used_pct:.1f}%)",
                            detail=f"`{mount}` is **{used_pct:.1f}%** full (**{free_str}** free, critical threshold {crit_p:.0f}%).",
                        )
                    elif used_pct >= warn_p:
                        await self._set_alert(
                            channel,
                            aid,
                            True,
                            severity="warn",
                            title=f"⚠️ Storage High: `{mount}` ({used_pct:.1f}%)",
                            detail=f"`{mount}` is **{used_pct:.1f}%** full (**{free_str}** free, warning threshold {warn_p:.0f}%).",
                        )
                    elif used_pct < (warn_p - 2.0):
                        await self._set_alert(
                            channel,
                            aid,
                            False,
                            recovery_title=f"✅ Storage Recovered: `{mount}`",
                            recovery_detail=f"`{mount}` is now **{used_pct:.1f}%** full (**{free_str}** free).",
                        )

                # 4. Docker container crash / OOM / restart / unhealthy + Gluetun VPN
                containers = await asyncio.to_thread(inspect_all_containers)
                for c in containers:
                    name = c["name"]
                    aid = f"container:{name}"
                    prev_rc = prev_restarts.get(name, c["restart_count"])
                    restarted = seeded_containers and c["restart_count"] > prev_rc
                    prev_restarts[name] = c["restart_count"]

                    if c["oom_killed"]:
                        await self._set_alert(
                            channel,
                            aid,
                            True,
                            severity="crit",
                            title=f"💥 Container OOM-Killed: `{name}`",
                            detail=f"`{name}` was killed by the Linux OOM killer (status=`{c['status']}`, exit=`{c['exit_code']}`, restarts=`{c['restart_count']}`).",
                        )
                        continue
                    if not c["running"]:
                        await self._set_alert(
                            channel,
                            aid,
                            True,
                            severity="crit",
                            title=f"🚨 Container Down: `{name}`",
                            detail=f"`{name}` is `{c['status']}` (exit code `{c['exit_code']}`, restarts=`{c['restart_count']}`).",
                        )
                        continue
                    if restarted:
                        embed = discord.Embed(
                            title=f"🔄 Container Restarted: `{name}`",
                            description=f"`{name}` restarted (`{prev_rc}` → `{c['restart_count']}`, current health=`{c['health'] or 'none'}`).",
                            color=0xF39C12,
                        )
                        embed.set_footer(text=f"NixOS Homelab Monitor · container={name}")
                        await channel.send(embed=embed)

                    if c["health"] == "unhealthy":
                        unhealthy_streaks[name] = unhealthy_streaks.get(name, 0) + 1
                        if unhealthy_streaks[name] >= 2:
                            await self._set_alert(
                                channel,
                                aid,
                                True,
                                severity="warn",
                                title=f"⚠️ Container Unhealthy: `{name}`",
                                detail=f"`{name}` has reported `unhealthy` for **{unhealthy_streaks[name]} min**.",
                            )
                    else:
                        unhealthy_streaks[name] = 0
                        await self._set_alert(
                            channel,
                            aid,
                            False,
                            recovery_title=f"✅ Container Recovered: `{name}`",
                            recovery_detail=f"`{name}` is back up (`{c['status']}`, health=`{c['health'] or 'n/a'}`).",
                        )
                seeded_containers = True

                # 5. Gluetun VPN status
                vpn_ok, vpn_msg = check_gluetun_vpn(containers)
                vpn_fail_streak = 0 if vpn_ok else vpn_fail_streak + 1
                if vpn_fail_streak >= 2:
                    await self._set_alert(
                        channel,
                        "gluetun_vpn",
                        True,
                        severity="crit",
                        title="🚨 Gluetun VPN Tunnel Down",
                        detail=f"Gluetun VPN check failing for **{vpn_fail_streak} min**: {vpn_msg}. Torrents (`bit`) are paused behind the VPN kill-switch.",
                    )
                elif vpn_ok:
                    await self._set_alert(
                        channel,
                        "gluetun_vpn",
                        False,
                        recovery_title="✅ Gluetun VPN Recovered",
                        recovery_detail="Gluetun container and VPN health check are healthy again.",
                    )

                # 6. Core service HTTP probes (alert after 2 consecutive failures = 2 min)
                for svc_name, svc_url in CORE_HTTP_CHECKS:
                    ok, msg = await asyncio.to_thread(probe_http_endpoint, svc_url)
                    aid = f"http:{svc_name}"
                    if not ok:
                        http_fail_streaks[svc_name] = http_fail_streaks.get(svc_name, 0) + 1
                        if http_fail_streaks[svc_name] >= 2:
                            await self._set_alert(
                                channel,
                                aid,
                                True,
                                severity="crit",
                                title=f"🚨 Service Down: {svc_name}",
                                detail=f"`{svc_url}` failed for **{http_fail_streaks[svc_name]} min** (`{msg}`).",
                            )
                    else:
                        http_fail_streaks[svc_name] = 0
                        await self._set_alert(
                            channel,
                            aid,
                            False,
                            recovery_title=f"✅ Service Recovered: {svc_name}",
                            recovery_detail=f"`{svc_url}` is responding again (`{msg}`).",
                        )
            except Exception as exc:
                print(f"[health-poll] {exc}", flush=True)

    async def drive_health_poll_loop(self) -> None:
        await self.wait_until_ready()
        while not self.is_closed():
            try:
                drives = await asyncio.to_thread(collect_drive_health)
                zfs = await asyncio.to_thread(collect_zfs_status)
                state = load_state()
                issues, changed = evaluate_drive_issues(drives, zfs, state)

                channel = self.get_channel(DISCORD_CHANNEL_ID) or await self.fetch_channel(DISCORD_CHANNEL_ID)
                sig = hashlib.sha1("\n".join(sorted(issues)).encode("utf-8")).hexdigest() if issues else ""
                if issues and sig != state.get("zfs_alert_sig"):
                    embed = await asyncio.to_thread(build_drives_embed, "🚨 Drive / ZFS Health Alert")
                    await channel.send(embed=embed)
                    state["zfs_alert_sig"] = sig
                    changed = True
                elif not issues and state.get("zfs_alert_sig"):
                    state["zfs_alert_sig"] = ""
                    changed = True

                scan_line = str(zfs.get("scan") or "")
                if "scrub repaired" in scan_line:
                    prev_scrub = str(state.get("last_zfs_scrub") or "")
                    if not prev_scrub:
                        state["last_zfs_scrub"] = scan_line
                        changed = True
                    elif prev_scrub != scan_line:
                        embed = await asyncio.to_thread(
                            build_drives_embed,
                            "💾 Weekly ZFS Scrub & Samsung 870 EVO Report",
                        )
                        await channel.send(embed=embed)
                        state["last_zfs_scrub"] = scan_line
                        changed = True

                if changed:
                    save_state(state)
            except Exception as exc:
                print(f"[drive-poll] {exc}", flush=True)
            await asyncio.sleep(DRIVE_POLL_SECONDS)

    async def tdarr_poll_loop(self) -> None:
        await self.wait_until_ready()
        while not self.is_closed():
            try:
                errors = await asyncio.to_thread(fetch_tdarr_health_errors)
                if errors:
                    state = load_state()
                    channel = self.get_channel(DISCORD_CHANNEL_ID) or await self.fetch_channel(DISCORD_CHANNEL_ID)
                    changed = False
                    for item in errors:
                        fpath = str(item.get("file") or item.get("_id") or "")
                        if not fpath:
                            continue
                        key = file_key(fpath)
                        if key in state["alerts"] or fpath in state["ignored"] or fpath in state["replaced"]:
                            continue
                        size_gb = float(item.get("file_size") or 0) / 1024.0
                        codec = str(item.get("video_codec_name") or "unknown")
                        res = str(item.get("video_resolution") or "unknown")
                        embed = discord.Embed(
                            title="⚠️ Broken Media Detected (Tdarr Health Check)",
                            description=f"`{to_host_path(fpath)}`",
                            color=0xE74C3C,
                        )
                        embed.add_field(name="Codec / Res", value=f"{codec} · {res}", inline=True)
                        embed.add_field(name="Size", value=f"{size_gb:.2f} GB", inline=True)
                        embed.set_footer(text="Click Replace to blocklist bad grab, delete file, and download a clean copy.")
                        await channel.send(embed=embed, view=ActionView(key))
                        state["alerts"][key] = {"type": "tdarr_file", "path": fpath, "ts": int(time.time())}
                        changed = True
                    if changed:
                        save_state(state)
            except Exception as exc:
                print(f"[tdarr-poll] {exc}", flush=True)
            await asyncio.sleep(TDARR_POLL_SECONDS)

    async def on_interaction(self, interaction: discord.Interaction) -> None:
        if interaction.type != discord.InteractionType.component:
            return
        cid = str((interaction.data or {}).get("custom_id") or "")
        if not (cid.startswith("replace:") or cid.startswith("ignore:")):
            return
        if interaction.user.id != DISCORD_ALLOWED_USER_ID:
            await interaction.response.send_message("⛔ Not authorized.", ephemeral=True)
            return

        action, key = cid.split(":", 1)
        state = load_state()
        entry = state.get("alerts", {}).get(key)
        if not entry:
            await interaction.response.send_message("⚠️ Action expired or already handled.", ephemeral=True)
            return

        await interaction.response.defer()
        orig_embed = interaction.message.embeds[0] if interaction.message and interaction.message.embeds else None

        if action == "ignore":
            if entry.get("path") and entry["path"] not in state["ignored"]:
                state["ignored"].append(entry["path"])
            state["alerts"].pop(key, None)
            save_state(state)
            if orig_embed:
                orig_embed.color = 0x95A5A6
                orig_embed.set_footer(text="⏭️ Ignored by user")
                await interaction.message.edit(embed=orig_embed, view=None)
            await interaction.followup.send("⏭️ Ignored — won't alert on this file again.", ephemeral=True)
            return

        try:
            etype = entry.get("type")
            if etype == "tdarr_file":
                summary = await asyncio.to_thread(replace_by_file_path, entry["path"])
                if entry["path"] not in state["replaced"]:
                    state["replaced"].append(entry["path"])
            elif etype == "radarr_movie":
                summary = await asyncio.to_thread(replace_radarr_movie, int(entry["movie_id"]))
            elif etype == "sonarr_episode":
                summary = await asyncio.to_thread(
                    replace_sonarr_episode, int(entry["series_id"]), int(entry["episode_id"])
                )
            else:
                raise RuntimeError(f"Unknown alert type: {etype}")

            state["alerts"].pop(key, None)
            save_state(state)
            if orig_embed:
                orig_embed.color = 0x2ECC71
                orig_embed.add_field(name="Action Taken", value=f"✅ {summary}", inline=False)
                await interaction.message.edit(embed=orig_embed, view=None)
            else:
                await interaction.followup.send(f"✅ {summary}")
        except Exception as exc:
            await interaction.followup.send(f"❌ Replacement failed: `{exc}`", ephemeral=True)


bot = HomelabBot()


def _check_user(interaction: discord.Interaction) -> bool:
    return interaction.user.id == DISCORD_ALLOWED_USER_ID


@bot.tree.command(name="status", description="Show NixOS CPU, RAM, storage, qBittorrent, and Tdarr status")
async def cmd_status(interaction: discord.Interaction) -> None:
    if not _check_user(interaction):
        await interaction.response.send_message("⛔ Not authorized.", ephemeral=True)
        return
    await interaction.response.defer()
    embed = await asyncio.to_thread(build_status_embed)
    await interaction.followup.send(embed=embed)


@bot.tree.command(name="alerts", description="Show active homelab alerts and configured alert thresholds")
async def cmd_alerts(interaction: discord.Interaction) -> None:
    if not _check_user(interaction):
        await interaction.response.send_message("⛔ Not authorized.", ephemeral=True)
        return
    await interaction.response.defer()
    active = bot._active_alerts
    embed = discord.Embed(
        title="🔔 Homelab Alerts & Thresholds",
        color=0xE74C3C if active else 0x2ECC71,
    )
    if active:
        lines = [f"• **{a['title']}**: {a['detail']}" for a in active.values()]
        embed.add_field(name=f"Active Alerts ({len(active)})", value="\n".join(lines)[:1024], inline=False)
    else:
        embed.add_field(name="Active Alerts", value="None — all systems healthy ✅", inline=False)

    cpu_now = f"{bot._last_cpu_pct:.1f}%" if bot._last_cpu_pct is not None else "warming up"
    mem_now = f"{bot._last_mem_pct:.1f}%" if bot._last_mem_pct is not None else "warming up"
    embed.add_field(
        name="Configured Thresholds",
        value=(
            f"• **CPU** (now {cpu_now}): ≥{CPU_WARN_PCT:.0f}%/{CPU_WARN_MINUTES}m warn · ≥{CPU_CRIT_PCT:.0f}%/{CPU_CRIT_MINUTES}m crit · ≥{CPU_QUIET_WARN_PCT:.0f}%/{CPU_QUIET_WARN_MINUTES}m quiet (5–9 PM)\n"
            f"• **RAM / Swap** (now {mem_now}): ≥{MEM_WARN_PCT:.0f}% RAM or ≥{SWAP_WARN_PCT:.0f}% swap for {MEM_WARN_MINUTES}m\n"
            "• **Storage**: `/` ≥80%/90% · `/kyogre` ≥85%/92%\n"
            "• **Containers & VPN**: OOM, crash/down, restart, unhealthy ≥2m, Gluetun VPN ≥2m\n"
            "• **Core HTTP (≥2m fail)**: Jellyfin, Tunarr, Sonarr, Radarr, qBittorrent, Tdarr, Immich\n"
            "• **Drives & ZFS**: real-time `smartd`, 15m SMART/ZFS poll, weekly Sun post-scrub report\n"
            "• **Tdarr**: 5m health-check error poll (read-only 12 AM – 8 AM)"
        ),
        inline=False,
    )
    await interaction.followup.send(embed=embed)


@bot.tree.command(name="drives", description="Show Samsung 870 EVO SMART health, NVMe wear, and ZFS kyogre scrub status")
async def cmd_drives(interaction: discord.Interaction) -> None:
    if not _check_user(interaction):
        await interaction.response.send_message("⛔ Not authorized.", ephemeral=True)
        return
    await interaction.response.defer()
    embed = await asyncio.to_thread(build_drives_embed)
    await interaction.followup.send(embed=embed)


@bot.tree.command(name="tdarr", description="Show Tdarr overnight health-check scan progress and failures")
async def cmd_tdarr(interaction: discord.Interaction) -> None:
    if not _check_user(interaction):
        await interaction.response.send_message("⛔ Not authorized.", ephemeral=True)
        return
    await interaction.response.defer()
    summary = await asyncio.to_thread(fetch_tdarr_summary)
    errors = await asyncio.to_thread(fetch_tdarr_health_errors)
    embed = discord.Embed(
        title="🩺 Tdarr Health Check Status (Read-Only · 12 AM – 8 AM)",
        color=0xE74C3C if summary.get("health_error", 0) > 0 else 0x3498DB,
    )
    embed.add_field(name="Queued", value=str(summary.get("health_queued", "?")), inline=True)
    embed.add_field(name="Healthy", value=str(summary.get("health_ok", "?")), inline=True)
    embed.add_field(name="Failed / Broken", value=str(summary.get("health_error", "?")), inline=True)
    if errors:
        preview = "\n".join(f"• `{Path(str(e.get('file', ''))).name}`" for e in errors[:10])
        embed.add_field(name="Recent Failures", value=preview, inline=False)
    await interaction.followup.send(embed=embed)


@bot.tree.command(name="throttle", description="Turn qBittorrent quiet-hours speed limit ON or OFF")
@app_commands.describe(mode="on = throttle (50 KB/s), off = full speed")
@app_commands.choices(
    mode=[
        app_commands.Choice(name="on (quiet throttle)", value="on"),
        app_commands.Choice(name="off (full speed)", value="off"),
    ]
)
async def cmd_throttle(interaction: discord.Interaction, mode: app_commands.Choice[str]) -> None:
    if not _check_user(interaction):
        await interaction.response.send_message("⛔ Not authorized.", ephemeral=True)
        return
    await interaction.response.defer()

    def _set_throttle(want_on: bool) -> str:
        cur = urllib.request.urlopen(f"{QB_URL}/api/v2/transfer/speedLimitsMode", timeout=5).read().decode().strip()
        is_on = cur == "1"
        if is_on != want_on:
            req = urllib.request.Request(f"{QB_URL}/api/v2/transfer/toggleSpeedLimitsMode", data=b"", method="POST")
            urllib.request.urlopen(req, timeout=5).read()
        return "🌙 Quiet throttle **ON** (50 KB/s down / 10 KB/s up)" if want_on else "⚡ Full speed **ON** (unthrottled)"

    msg = await asyncio.to_thread(_set_throttle, mode.value == "on")
    await interaction.followup.send(msg)


@bot.tree.command(name="broken", description="Find a movie in Radarr to blocklist, delete, and re-download")
@app_commands.describe(movie="Movie title to search in Radarr")
async def cmd_broken(interaction: discord.Interaction, movie: str) -> None:
    if not _check_user(interaction):
        await interaction.response.send_message("⛔ Not authorized.", ephemeral=True)
        return
    await interaction.response.defer()

    def _find_movies(q: str) -> list[dict[str, Any]]:
        rkey = read_arr_key("radarr")
        all_movies = http_json(f"{RADARR_URL}/api/v3/movie", headers={"X-Api-Key": rkey}) or []
        ql = q.lower().strip()
        matches = [m for m in all_movies if ql in str(m.get("title") or "").lower()]
        matches.sort(key=lambda m: (0 if str(m.get("title") or "").lower() == ql else 1, m.get("year") or 0))
        return matches[:5]

    matches = await asyncio.to_thread(_find_movies, movie)
    if not matches:
        await interaction.followup.send(f"No Radarr movies matched `{movie}`.")
        return

    top = matches[0]
    mid = int(top["id"])
    mfile = top.get("movieFile") or {}
    key = f"radarr_{mid}_{int(time.time())}"
    state = load_state()
    state["alerts"][key] = {"type": "radarr_movie", "movie_id": mid, "ts": int(time.time())}
    save_state(state)

    embed = discord.Embed(
        title=f"🎬 Replace Broken Movie: {top.get('title')} ({top.get('year')})",
        description=f"Current file: `{mfile.get('relativePath') or 'none'}`",
        color=0xE67E22,
    )
    if len(matches) > 1:
        others = ", ".join(f"{m.get('title')} ({m.get('year')})" for m in matches[1:])
        embed.add_field(name="Other matches", value=others, inline=False)
    await interaction.followup.send(embed=embed, view=ActionView(key, replace_label="Replace Movie in Radarr"))


if __name__ == "__main__":
    bot.run(DISCORD_BOT_TOKEN)
