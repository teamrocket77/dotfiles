#!/usr/bin/env python3
"""Declarative, idempotent qBittorrent configuration sync tool.

Compares a live qBittorrent instance against qbittorrent-prefs.json (preferences + categories).
Dry-run by default; pass --apply to converge the client, or --export to snapshot current values.
"""

from __future__ import annotations

import argparse
import http.cookiejar
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_PREFS_FILE = Path(__file__).resolve().with_name("qbittorrent-prefs.json")


def discover_qb_credentials(config_dir: Path, sonarr_url: str, radarr_url: str) -> tuple[str, str]:
    for app, base_url in (("sonarr", sonarr_url), ("radarr", radarr_url)):
        xml_path = config_dir / app / "config.xml"
        if not xml_path.is_file():
            continue
        match = re.search(r"<ApiKey>([^<]+)</ApiKey>", xml_path.read_text(encoding="utf-8"))
        if not match:
            continue
        api_key = match.group(1).strip()
        req = urllib.request.Request(
            f"{base_url.rstrip('/')}/api/v3/downloadclient",
            headers={"X-Api-Key": api_key},
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                clients = json.loads(resp.read().decode("utf-8"))
        except Exception:  # noqa: BLE001
            continue
        for dc in clients:
            if dc.get("implementation") == "QBittorrent" and dc.get("enable"):
                fields = {f["name"]: f.get("value") for f in dc.get("fields", [])}
                return str(fields.get("username") or ""), str(fields.get("password") or "")
    raise RuntimeError(
        "Could not discover qBittorrent credentials from Sonarr/Radarr; "
        "pass --qb-user/--qb-pass or set QB_USER/QB_PASS"
    )


class QBClient:
    def __init__(self, base_url: str, username: str, password: str) -> None:
        self.base_url = base_url.rstrip("/")
        self._opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
        )
        if username or password:
            resp = self.post("auth/login", {"username": username, "password": password})
            if resp and resp != "Ok.":
                raise RuntimeError(f"qBittorrent login failed: {resp}")

    def get(self, path: str) -> Any:
        url = f"{self.base_url}/api/v2/{path.lstrip('/')}"
        with self._opener.open(url, timeout=30) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else None

    def post(self, path: str, data: dict[str, str]) -> str:
        url = f"{self.base_url}/api/v2/{path.lstrip('/')}"
        req = urllib.request.Request(
            url,
            data=urllib.parse.urlencode(data).encode("utf-8"),
            method="POST",
        )
        with self._opener.open(req, timeout=30) as resp:
            return resp.read().decode("utf-8").strip()


def values_equal(current: Any, desired: Any) -> bool:
    if isinstance(desired, float) and isinstance(current, (int, float)):
        return abs(float(current) - desired) < 1e-6
    return current == desired


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Idempotently apply or diff declarative qBittorrent preferences and categories (dry-run by default)."
    )
    parser.add_argument("--apply", action="store_true", help="Apply preference & category changes.")
    parser.add_argument(
        "--export",
        action="store_true",
        help="Print current qBittorrent values for the tracked keys + categories as JSON.",
    )
    parser.add_argument(
        "--prefs-file",
        default=os.environ.get("QB_PREFS_FILE", str(DEFAULT_PREFS_FILE)),
        help=f"Path to declarative JSON preferences file (default: {DEFAULT_PREFS_FILE}).",
    )
    parser.add_argument(
        "--qb-url",
        default=os.environ.get("QB_URL", "http://127.0.0.1:8081"),
        help="qBittorrent WebUI base URL.",
    )
    parser.add_argument("--qb-user", default=os.environ.get("QB_USER"), help="qBittorrent username.")
    parser.add_argument("--qb-pass", default=os.environ.get("QB_PASS"), help="qBittorrent password.")
    parser.add_argument(
        "--config-dir",
        default=os.environ.get("MEDIA_CONFIG_DIR", "/home/drif/code/torrenting/media-stack/config"),
        help="Media stack config directory (used to auto-read qBittorrent creds from Sonarr/Radarr).",
    )
    parser.add_argument(
        "--sonarr-url",
        default=os.environ.get("SONARR_URL", "http://127.0.0.1:8989"),
        help="Sonarr base URL (for credential discovery).",
    )
    parser.add_argument(
        "--radarr-url",
        default=os.environ.get("RADARR_URL", "http://127.0.0.1:7878"),
        help="Radarr base URL (for credential discovery).",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()
    prefs_path = Path(args.prefs_file)
    spec = json.loads(prefs_path.read_text(encoding="utf-8"))
    desired_prefs: dict[str, Any] = spec.get("preferences", {})
    desired_cats: dict[str, str] = spec.get("categories", {})

    qb_user = args.qb_user
    qb_pass = args.qb_pass
    if qb_user is None or qb_pass is None:
        try:
            qb_user, qb_pass = discover_qb_credentials(
                Path(args.config_dir), args.sonarr_url, args.radarr_url
            )
        except RuntimeError:
            # Allow localhost auth-bypass (e.g., fresh client with bypass_local_auth=true)
            qb_user, qb_pass = "", ""

    qb = QBClient(args.qb_url, qb_user, qb_pass)
    current_prefs: dict[str, Any] = qb.get("app/preferences") or {}
    current_cats: dict[str, dict[str, Any]] = qb.get("torrents/categories") or {}

    if args.export:
        snapshot = {
            "preferences": {k: current_prefs.get(k) for k in sorted(desired_prefs) if k in current_prefs},
            "categories": {
                name: str((info or {}).get("savePath", ""))
                for name, info in sorted(current_cats.items())
            },
        }
        print(json.dumps(snapshot, indent=2))
        return 0

    mode = "APPLY" if args.apply else "DRY-RUN"
    print(f"=== qb-configure ({mode}) -> {args.qb_url} ===")

    pref_changes: dict[str, Any] = {}
    for key, desired in sorted(desired_prefs.items()):
        if key not in current_prefs:
            print(f"  [WARN unknown key] {key} (not reported by qBittorrent)")
            continue
        cur = current_prefs[key]
        if not values_equal(cur, desired):
            pref_changes[key] = desired
            print(f"  [PREF] {key}: {cur!r} -> {desired!r}")

    cat_creates: list[tuple[str, str]] = []
    cat_edits: list[tuple[str, str, str]] = []
    for name, desired_path in desired_cats.items():
        if name not in current_cats:
            cat_creates.append((name, desired_path))
            print(f"  [CAT CREATE] {name} (savePath={desired_path!r})")
        else:
            cur_path = str((current_cats[name] or {}).get("savePath") or "")
            if desired_path and cur_path != desired_path:
                cat_edits.append((name, cur_path, desired_path))
                print(f"  [CAT UPDATE] {name}: savePath {cur_path!r} -> {desired_path!r}")

    if not pref_changes and not cat_creates and not cat_edits:
        print("  All preferences and categories match desired configuration (0 changes).")
        return 0

    if not args.apply:
        print(
            f"\nDry-run complete ({len(pref_changes)} pref(s), "
            f"{len(cat_creates)} new category(ies), {len(cat_edits)} updated category(ies)). "
            "Re-run with --apply to converge."
        )
        return 0

    if pref_changes:
        qb.post("app/setPreferences", {"json": json.dumps(pref_changes)})
        print(f"  Applied {len(pref_changes)} preference update(s).")

    for name, save_path in cat_creates:
        try:
            qb.post("torrents/createCategory", {"category": name, "savePath": save_path})
        except urllib.error.HTTPError as exc:
            if exc.code != 409:
                raise
        print(f"  Created category {name!r} (savePath={save_path!r}).")

    for name, _old_path, save_path in cat_edits:
        qb.post("torrents/editCategory", {"category": name, "savePath": save_path})
        print(f"  Updated category {name!r} (savePath={save_path!r}).")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
