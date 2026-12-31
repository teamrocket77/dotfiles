#!/usr/bin/env python3
"""Declaratively reconcile Tunarr channels & programming from YAML + Jellyfin tags.

Dry-run by default; pass --apply to create/update channels in Tunarr, apply XMLTV
settings, and trigger Jellyfin's Refresh Guide task when changes occur.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections import defaultdict
from pathlib import Path
from typing import Any

import yaml

try:
    import otel_emit
except ImportError:
    otel_emit = None

DEFAULT_CONFIG_FILE = Path(__file__).resolve().with_name("tunarr-channels.yaml")
DEFAULT_SEERR_SETTINGS = Path("/home/drif/code/torrenting/media-stack/config/seerr/settings.json")
DEFAULT_JELLYFIN_XMLTV_CACHE_DIR = Path(
    "/home/drif/code/torrenting/jellyfin/alt_config/cache/xmltv"
)


def normalize_title(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", text.lower())


class HttpClient:
    def __init__(self, base_url: str, headers: dict[str, str] | None = None, timeout: int = 30):
        self.base_url = base_url.rstrip("/")
        self.headers = dict(headers or {})
        self.timeout = timeout

    def request(
        self,
        method: str,
        path: str,
        params: dict[str, Any] | None = None,
        body: Any = None,
    ) -> Any:
        url = f"{self.base_url}/{path.lstrip('/')}"
        if params:
            url = f"{url}?{urllib.parse.urlencode(params)}"
        data = None
        headers = {"Accept": "application/json", **self.headers}
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8")
                if not raw:
                    return None
                try:
                    return json.loads(raw)
                except json.JSONDecodeError:
                    return raw
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="replace")[:500]
            raise RuntimeError(f"{method} {url} -> HTTP {e.code}: {err_body}") from e

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        return self.request("GET", path, params=params)

    def post(self, path: str, body: Any = None) -> Any:
        return self.request("POST", path, body=body)

    def put(self, path: str, body: Any = None) -> Any:
        return self.request("PUT", path, body=body)


def load_jellyfin_api_key(explicit: str | None, seerr_settings: Path) -> str:
    if explicit:
        return explicit.strip()
    env_key = os.environ.get("JELLYFIN_API_KEY", "").strip()
    if env_key:
        return env_key
    if seerr_settings.is_file():
        data = json.loads(seerr_settings.read_text(encoding="utf-8"))
        key = str((data.get("jellyfin") or {}).get("apiKey") or "").strip()
        if key:
            return key
    raise RuntimeError(
        f"Could not find Jellyfin API key via --jellyfin-api-key, JELLYFIN_API_KEY, or {seerr_settings}"
    )


def get_jellyfin_admin_id(jf: HttpClient) -> str:
    users = jf.get("Users") or []
    for u in users:
        if (u.get("Policy") or {}).get("IsAdministrator"):
            return str(u["Id"])
    if users:
        return str(users[0]["Id"])
    raise RuntimeError("No Jellyfin users found")


def fetch_jellyfin_catalog(jf: HttpClient, admin_id: str) -> list[dict[str, Any]]:
    resp = jf.get(
        f"Users/{admin_id}/Items",
        {
            "IncludeItemTypes": "Series,Movie",
            "Recursive": "true",
            "Fields": "ProviderIds,Tags,Genres,OfficialRating,Overview,ProductionYear,RunTimeTicks",
        },
    )
    return list((resp or {}).get("Items") or [])


def fetch_series_episodes(jf: HttpClient, admin_id: str, series_id: str) -> list[dict[str, Any]]:
    resp = jf.get(
        f"Shows/{series_id}/Episodes",
        {
            "UserId": admin_id,
            "Fields": "ProviderIds,Overview,OfficialRating,ProductionYear,RunTimeTicks,PremiereDate",
        },
    )
    return list((resp or {}).get("Items") or [])


def item_matches_channel(item: dict[str, Any], ch: dict[str, Any]) -> bool:
    item_type = str(item.get("Type") or "")
    allowed_types = {str(t) for t in (ch.get("types") or ["Series", "Movie"])}
    if item_type not in allowed_types:
        return False

    item_tags = {str(t).strip().lower() for t in (item.get("Tags") or [])}
    req_tags = {str(t).strip().lower() for t in (ch.get("tags") or []) if str(t).strip()}
    if req_tags and not (item_tags & req_tags):
        return False

    req_all_tags = {str(t).strip().lower() for t in (ch.get("require_all_tags") or []) if str(t).strip()}
    if req_all_tags and not req_all_tags.issubset(item_tags):
        return False

    exc_tags = {str(t).strip().lower() for t in (ch.get("exclude_tags") or []) if str(t).strip()}
    if exc_tags and (item_tags & exc_tags):
        return False

    exc_titles = {str(t).strip().lower() for t in (ch.get("exclude_titles") or []) if str(t).strip()}
    if exc_titles and str(item.get("Name") or "").strip().lower() in exc_titles:
        return False

    inc_titles = {str(t).strip().lower() for t in (ch.get("include_titles") or []) if str(t).strip()}
    if inc_titles and str(item.get("Name") or "").strip().lower() not in inc_titles:
        return False

    return True


def build_external_ids(item: dict[str, Any], source_name: str) -> list[dict[str, Any]]:
    ext_ids: list[dict[str, Any]] = [
        {
            "type": "multi",
            "source": "jellyfin",
            "sourceId": source_name,
            "id": str(item["Id"]),
        }
    ]
    pids = item.get("ProviderIds") or {}
    if pids.get("Imdb"):
        ext_ids.append({"type": "single", "source": "imdb", "id": str(pids["Imdb"])})
    if pids.get("Tvdb"):
        ext_ids.append({"type": "single", "source": "tvdb", "id": str(pids["Tvdb"])})
    if pids.get("Tmdb"):
        ext_ids.append({"type": "single", "source": "tmdb", "id": str(pids["Tmdb"])})
    return ext_ids


def build_tunarr_program(
    item: dict[str, Any],
    subtype: str,
    source_name: str,
    source_id: str,
    series: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    ticks = int(item.get("RunTimeTicks") or 0)
    duration_ms = ticks // 10_000
    if duration_ms <= 0:
        return None

    item_id = str(item["Id"])
    title = str(item.get("Name") or "Unknown")
    summary = str(item.get("Overview") or "")
    rating = str(
        item.get("OfficialRating")
        or (series.get("OfficialRating") if series else "")
        or ""
    )

    prog: dict[str, Any] = {
        "type": "content",
        "persisted": False,
        "subtype": subtype,
        "title": title,
        "summary": summary,
        "duration": duration_ms,
        "externalSourceType": "jellyfin",
        "externalSourceName": source_name,
        "externalSourceId": source_id,
        "externalKey": item_id,
        "uniqueId": f"jellyfin|{source_name}|{item_id}",
        "externalIds": build_external_ids(item, source_name),
    }
    if rating:
        prog["rating"] = rating
    year = item.get("ProductionYear")
    if isinstance(year, int):
        prog["year"] = year
    if item.get("PremiereDate"):
        prog["date"] = str(item["PremiereDate"])[:10]

    if subtype == "episode":
        season_num = int(item.get("ParentIndexNumber") or 0)
        ep_num = int(item.get("IndexNumber") or 0)
        season_id = str(item.get("SeasonId") or "")
        season_name = str(item.get("SeasonName") or f"Season {season_num}")
        series_id = str(item.get("SeriesId") or (series["Id"] if series else ""))
        series_name = str(item.get("SeriesName") or (series["Name"] if series else ""))

        prog["seasonNumber"] = season_num
        prog["episodeNumber"] = ep_num
        prog["index"] = ep_num
        if season_id:
            prog["parent"] = {
                "type": "season",
                "index": season_num,
                "title": season_name,
                "externalKey": season_id,
                "externalIds": [
                    {
                        "type": "multi",
                        "source": "jellyfin",
                        "sourceId": source_name,
                        "id": season_id,
                    }
                ],
            }
        if series_id:
            prog["grandparent"] = {
                "type": "show",
                "title": series_name,
                "externalKey": series_id,
                "externalIds": [
                    {
                        "type": "multi",
                        "source": "jellyfin",
                        "sourceId": source_name,
                        "id": series_id,
                    }
                ],
            }

    return prog


def order_programs(
    programs: list[dict[str, Any]],
    mode: str,
    block_size: int,
    rng: random.Random,
) -> list[dict[str, Any]]:
    if not programs:
        return []

    if mode == "sequential":
        return sorted(
            programs,
            key=lambda p: (
                str((p.get("grandparent") or {}).get("title") or p.get("title") or "").lower(),
                int(p.get("seasonNumber") or 0),
                int(p.get("episodeNumber") or 0),
                str(p.get("title") or "").lower(),
            ),
        )

    if mode in ("cyclical_shuffle", "block_shuffle"):
        step = max(1, block_size if mode == "block_shuffle" else 1)
        by_group: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for p in programs:
            gkey = str((p.get("grandparent") or {}).get("externalKey") or p["externalKey"])
            by_group[gkey].append(p)

        queues: list[list[dict[str, Any]]] = []
        for grp in by_group.values():
            grp_sorted = sorted(
                grp,
                key=lambda p: (
                    int(p.get("seasonNumber") or 0),
                    int(p.get("episodeNumber") or 0),
                    str(p.get("title") or "").lower(),
                ),
            )
            if len(grp_sorted) > 1:
                # Start at a deterministic-random episode offset while preserving season/episode flow
                offset = rng.randrange(len(grp_sorted))
                grp_sorted = grp_sorted[offset:] + grp_sorted[:offset]
            queues.append(grp_sorted)

        rng.shuffle(queues)
        ordered: list[dict[str, Any]] = []
        while any(queues):
            next_queues: list[list[dict[str, Any]]] = []
            for q in queues:
                if not q:
                    continue
                ordered.extend(q[:step])
                rem = q[step:]
                if rem:
                    next_queues.append(rem)
            queues = next_queues
        return ordered

    # Default: "shuffle" with best-effort avoidance of back-to-back episodes from the same show
    items = list(programs)
    rng.shuffle(items)
    if len(items) <= 2:
        return items

    result: list[dict[str, Any]] = []
    pool = items
    last_group = None
    while pool:
        picked_idx = 0
        for i, cand in enumerate(pool):
            g = (cand.get("grandparent") or {}).get("externalKey")
            if g is None or g != last_group:
                picked_idx = i
                break
        chosen = pool.pop(picked_idx)
        result.append(chosen)
        last_group = (chosen.get("grandparent") or {}).get("externalKey")
    return result


def get_existing_program_keys(tunarr: HttpClient, channel_id: str) -> set[str]:
    resp = tunarr.get(f"api/channels/{channel_id}/programming") or {}
    progs = resp.get("programs") or {}
    keys: set[str] = set()
    items = progs.values() if isinstance(progs, dict) else progs if isinstance(progs, list) else []
    for p in items:
        if not isinstance(p, dict):
            continue
        ext_key = p.get("externalKey") or (p.get("program") or {}).get("externalId")
        if ext_key:
            keys.add(str(ext_key))
    return keys


def sync_xmltv_and_guide(
    tunarr: HttpClient,
    jf: HttpClient,
    cfg: dict[str, Any],
    trigger_refresh: bool,
    apply: bool,
    expected_channel_count: int = 0,
    jellyfin_xmltv_cache_dir: Path = DEFAULT_JELLYFIN_XMLTV_CACHE_DIR,
) -> None:
    xmltv_cfg = cfg.get("xmltv") or {}
    if xmltv_cfg:
        cur = tunarr.get("api/xmltv-settings") or {}
        want_hours = int(xmltv_cfg.get("programming_hours", cur.get("programmingHours", 48)))
        want_refresh = int(xmltv_cfg.get("refresh_hours", cur.get("refreshHours", 4)))
        if cur.get("programmingHours") != want_hours or cur.get("refreshHours") != want_refresh:
            updated = dict(cur)
            updated["programmingHours"] = want_hours
            updated["refreshHours"] = want_refresh
            if apply:
                tunarr.put("api/xmltv-settings", updated)
                print(
                    f"[xmltv] Updated Tunarr XMLTV settings: programmingHours={want_hours}, "
                    f"refreshHours={want_refresh}"
                )
            else:
                print(
                    f"[DRY-RUN xmltv] Would set programmingHours={want_hours}, "
                    f"refreshHours={want_refresh}"
                )

    guide_hours = cfg.get("jellyfin_guide_refresh_hours")
    tasks = jf.get("ScheduledTasks") or []
    guide_task = next((t for t in tasks if t.get("Key") == "RefreshGuide"), None)
    if guide_task:
        task_id = str(guide_task["Id"])
        if guide_hours:
            want_ticks = int(guide_hours) * 3600 * 10_000_000
            cur_triggers = guide_task.get("Triggers") or []
            matches = (
                len(cur_triggers) == 1
                and cur_triggers[0].get("Type") == "IntervalTrigger"
                and int(cur_triggers[0].get("IntervalTicks") or 0) == want_ticks
            )
            if not matches:
                if apply:
                    jf.post(
                        f"ScheduledTasks/{task_id}/Triggers",
                        [{"Type": "IntervalTrigger", "IntervalTicks": want_ticks}],
                    )
                    print(f"[jellyfin] Set RefreshGuide interval to every {guide_hours}h")
                else:
                    print(f"[DRY-RUN jellyfin] Would set RefreshGuide interval to every {guide_hours}h")

        if trigger_refresh:
            if apply:
                # Wait briefly for Tunarr's background UpdateXmlTvTask to include all channels
                deadline = time.monotonic() + 20.0
                while time.monotonic() < deadline:
                    xml_raw = tunarr.get("api/xmltv.xml")
                    if isinstance(xml_raw, str):
                        ch_count = xml_raw.count("<channel id=")
                        if ch_count >= expected_channel_count:
                            break
                    time.sleep(2)
                # Bust Jellyfin's 1-hour on-disk XMLTV cache so RefreshGuide fetches fresh guide data
                if jellyfin_xmltv_cache_dir.is_dir():
                    for xml_file in jellyfin_xmltv_cache_dir.glob("*.xml"):
                        try:
                            xml_file.unlink()
                        except OSError:
                            pass
                jf.post(f"ScheduledTasks/Running/{task_id}")
                print("[jellyfin] Cleared XMLTV cache and triggered RefreshGuide scheduled task")
            else:
                print("[DRY-RUN jellyfin] Would clear XMLTV cache and trigger RefreshGuide task")


def main() -> int:
    ap = argparse.ArgumentParser(description="Declaratively sync Tunarr channels from YAML + Jellyfin")
    ap.add_argument("--config", type=Path, default=DEFAULT_CONFIG_FILE, help="Path to tunarr-channels.yaml")
    ap.add_argument("--tunarr-url", default=os.environ.get("TUNARR_URL", "http://127.0.0.1:8000"))
    ap.add_argument("--jellyfin-url", default=os.environ.get("JELLYFIN_URL", "http://127.0.0.1:8096"))
    ap.add_argument("--jellyfin-api-key", default=None)
    ap.add_argument("--seerr-settings", type=Path, default=DEFAULT_SEERR_SETTINGS)
    ap.add_argument("--apply", action="store_true", help="Apply changes (dry-run by default)")
    ap.add_argument("--force", action="store_true", help="Rebuild/reshuffle managed channels even if items match")
    ap.add_argument("--seed", type=int, default=None, help="Optional RNG seed for reproducible ordering")
    args = ap.parse_args()

    t0 = time.monotonic()
    exit_code = 0
    try:
        cfg = yaml.safe_load(args.config.read_text(encoding="utf-8")) or {}
        defaults = cfg.get("defaults") or {}
        desired_channels = cfg.get("channels") or []

        jf_key = load_jellyfin_api_key(args.jellyfin_api_key, args.seerr_settings)
        jf = HttpClient(args.jellyfin_url, headers={"X-Emby-Token": jf_key})
        tunarr = HttpClient(args.tunarr_url)

        admin_id = get_jellyfin_admin_id(jf)
        catalog = fetch_jellyfin_catalog(jf, admin_id)

        media_sources = tunarr.get("api/media-sources") or []
        jf_source = next((s for s in media_sources if s.get("type") == "jellyfin"), None)
        if not jf_source:
            raise RuntimeError("No Jellyfin media source configured in Tunarr")
        source_name = str(jf_source["name"])
        source_id = str(jf_source["id"])
        jf_public_uri = str(jf_source.get("uri") or args.jellyfin_url).rstrip("/")

        transcode_configs = tunarr.get("api/transcode_configs") or []
        default_tc = next((c for c in transcode_configs if c.get("isDefault")), None) or (
            transcode_configs[0] if transcode_configs else None
        )
        if not default_tc:
            raise RuntimeError("No Tunarr transcode_configs found")
        default_tc_id = str(default_tc["id"])

        existing_channels = tunarr.get("api/channels") or []
        by_number = {int(c["number"]): c for c in existing_channels}
        managed_numbers = {int(c["number"]) for c in desired_channels}
        used_icon_paths: set[str] = {
            str((c.get("icon") or {}).get("path") or "")
            for c in existing_channels
            if int(c["number"]) not in managed_numbers and (c.get("icon") or {}).get("path")
        }

        episodes_cache: dict[str, list[dict[str, Any]]] = {}
        any_changed = False
        created_count = 0
        updated_count = 0
        unchanged_count = 0

        print(
            f"[tunarr-sync] mode={'APPLY' if args.apply else 'DRY-RUN'} "
            f"catalog={len(catalog)} managed_channels={len(desired_channels)} "
            f"source={source_name!r}"
        )

        for ch_spec in desired_channels:
            num = int(ch_spec["number"])
            name = str(ch_spec["name"])
            group = str(ch_spec.get("group") or "Tunarr")
            order_mode = str(ch_spec.get("order") or "cyclical_shuffle")
            block_size = int(ch_spec.get("block_size") or 2)
            include_specials = bool(
                ch_spec.get("include_specials", defaults.get("include_specials", False))
            )

            matched_items = [it for it in catalog if item_matches_channel(it, ch_spec)]
            programs: list[dict[str, Any]] = []
            seen_episodes: set[tuple[str, int, int]] = set()
            seen_movies: set[str] = set()
            matched_series_names: list[str] = []
            matched_movie_count = 0

            for it in matched_items:
                it_type = str(it.get("Type") or "")
                if it_type == "Movie":
                    norm_m = f"{normalize_title(str(it.get('Name') or ''))}:{it.get('ProductionYear')}"
                    if norm_m in seen_movies:
                        continue
                    seen_movies.add(norm_m)
                    prog = build_tunarr_program(it, "movie", source_name, source_id)
                    if prog:
                        programs.append(prog)
                        matched_movie_count += 1
                elif it_type == "Series":
                    sid = str(it["Id"])
                    sname = str(it.get("Name") or "")
                    norm_s = normalize_title(sname)
                    if sid not in episodes_cache:
                        episodes_cache[sid] = fetch_series_episodes(jf, admin_id, sid)
                    ep_added = 0
                    for ep in episodes_cache[sid]:
                        snum = int(ep.get("ParentIndexNumber") or 0)
                        enum = int(ep.get("IndexNumber") or 0)
                        if not include_specials and snum == 0:
                            continue
                        ep_sig = (norm_s, snum, enum)
                        if snum > 0 and enum > 0 and ep_sig in seen_episodes:
                            continue
                        prog = build_tunarr_program(ep, "episode", source_name, source_id, series=it)
                        if prog:
                            if snum > 0 and enum > 0:
                                seen_episodes.add(ep_sig)
                            programs.append(prog)
                            ep_added += 1
                    if ep_added:
                        matched_series_names.append(sname)

            if not programs:
                print(f"  [SKIP] Ch {num:02d} {name!r}: 0 playable items matched")
                continue

            desired_keys = {p["externalKey"] for p in programs}
            if ch_spec.get("icon"):
                icon_path = str(ch_spec["icon"])
            else:
                picked = next(
                    (
                        it
                        for it in matched_items
                        if f"{jf_public_uri}/Items/{it['Id']}/Images/Primary" not in used_icon_paths
                    ),
                    matched_items[0],
                )
                icon_path = f"{jf_public_uri}/Items/{picked['Id']}/Images/Primary"
            used_icon_paths.add(icon_path)

            existing = by_number.get(num)
            want_stream_mode = str(
                ch_spec.get("stream_mode", defaults.get("stream_mode", "mpegts"))
            )
            need_create = existing is None
            need_meta_update = False
            need_prog_update = False

            if existing is not None:
                cur_icon = str((existing.get("icon") or {}).get("path") or "")
                if (
                    existing.get("name") != name
                    or existing.get("groupTitle") != group
                    or existing.get("streamMode") != want_stream_mode
                    or cur_icon != icon_path
                ):
                    need_meta_update = True
                cur_keys = get_existing_program_keys(tunarr, str(existing["id"]))
                if args.force or cur_keys != desired_keys:
                    need_prog_update = True
                else:
                    unchanged_count += 1
                    if not need_meta_update:
                        print(
                            f"  [OK]   Ch {num:02d} {name!r}: unchanged "
                            f"({len(programs)} items; {len(matched_series_names)} shows, {matched_movie_count} movies)"
                        )
                        continue
            else:
                need_prog_update = True

            seed_val = args.seed if args.seed is not None else (num * 10007 + int(time.strftime("%Y%m%d")))
            rng = random.Random(seed_val)
            ordered = order_programs(programs, order_mode, block_size, rng)
            total_duration_ms = sum(int(p["duration"]) for p in ordered)

            action_lbl = "CREATE" if need_create else ("UPDATE" if need_prog_update else "META")
            summary_src = (
                f"{len(matched_series_names)} shows"
                if matched_series_names and not matched_movie_count
                else f"{matched_movie_count} movies"
                if matched_movie_count and not matched_series_names
                else f"{len(matched_series_names)} shows + {matched_movie_count} movies"
            )

            if not args.apply:
                print(
                    f"  [DRY-RUN {action_lbl}] Ch {num:02d} {name!r} ({group}): "
                    f"{len(ordered)} programs ({summary_src}, order={order_mode})"
                )
                any_changed = True
                continue

            if need_create:
                ch_id = str(uuid.uuid4())
                ch_payload = {
                    "type": "new",
                    "channel": {
                        "id": ch_id,
                        "number": num,
                        "name": name,
                        "groupTitle": group,
                        "duration": total_duration_ms,
                        "startTime": int(time.time() * 1000),
                        "guideMinimumDuration": int(
                            ch_spec.get(
                                "guide_minimum_duration_ms",
                                defaults.get("guide_minimum_duration_ms", 30000),
                            )
                        ),
                        "disableFillerOverlay": False,
                        "stealth": False,
                        "streamMode": want_stream_mode,
                        "transcodeConfigId": default_tc_id,
                        "subtitlesEnabled": bool(
                            ch_spec.get(
                                "subtitles_enabled", defaults.get("subtitles_enabled", False)
                            )
                        ),
                        "icon": {
                            "path": icon_path,
                            "width": 120,
                            "duration": 0,
                            "position": "bottom-right",
                        },
                        "offline": {
                            "picture": "",
                            "soundtrack": "",
                            "mode": "pic",
                        },
                        "onDemand": {"enabled": False},
                        "fillerCollections": [],
                    },
                }
                created = tunarr.post("api/channels", ch_payload)
                ch_id = str((created or {}).get("id") or ch_id)
                created_count += 1
            else:
                ch_id = str(existing["id"])
                if need_meta_update:
                    meta_payload = dict(existing)
                    meta_payload["name"] = name
                    meta_payload["groupTitle"] = group
                    meta_payload["streamMode"] = want_stream_mode
                    icon_obj = dict(meta_payload.get("icon") or {})
                    icon_obj.setdefault("width", 120)
                    icon_obj.setdefault("duration", 0)
                    icon_obj.setdefault("position", "bottom-right")
                    icon_obj["path"] = icon_path
                    meta_payload["icon"] = icon_obj
                    tunarr.put(f"api/channels/{ch_id}", meta_payload)
                updated_count += 1

            if need_prog_update:
                prog_payload = {
                    "type": "manual",
                    "programs": ordered,
                    "lineup": [{"type": "index", "index": i} for i in range(len(ordered))],
                }
                tunarr.post(f"api/channels/{ch_id}/programming", prog_payload)

            any_changed = True
            print(
                f"  [{action_lbl}] Ch {num:02d} {name!r} ({group}): "
                f"{len(ordered)} programs ({summary_src}, order={order_mode})"
            )

        total_ch = len(tunarr.get("api/channels") or [])
        sync_xmltv_and_guide(
            tunarr,
            jf,
            cfg,
            trigger_refresh=any_changed,
            apply=args.apply,
            expected_channel_count=total_ch,
        )
        print(
            f"[tunarr-sync] done created={created_count} updated={updated_count} "
            f"unchanged={unchanged_count}"
        )
    except Exception as exc:
        print(f"[tunarr-sync] ERROR: {exc}", file=sys.stderr)
        exit_code = 1
    finally:
        if otel_emit is not None:
            try:
                otel_emit.emit_gauges(
                    "tunarr-sync",
                    {
                        "arr_automation_exit_code": exit_code,
                        "arr_automation_duration_seconds": round(time.monotonic() - t0, 3),
                    },
                    attributes={"task": "tunarr-sync"},
                )
            except Exception:
                pass

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
