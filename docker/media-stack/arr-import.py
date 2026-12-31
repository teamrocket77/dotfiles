#!/usr/bin/env python3
"""Reusable Sonarr & Radarr API import, path-repair, and download-client check tool.

Dry-run by default; pass --apply to execute mutations.
"""

from __future__ import annotations

import argparse
import http.cookiejar
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

try:
    import otel_emit
except ImportError:
    otel_emit = None

VIDEO_EXTS = {".mkv", ".mp4", ".avi", ".ts", ".m4v", ".mov", ".wmv"}
DEFAULT_TAG_RULES_FILE = Path(__file__).resolve().with_name("jellyfin-tag-rules.json")
RELEASE_NOISE_RE = re.compile(
    r"(?:\b(?:1080p|720p|2160p|480p|4k|uhd|hdr|sdr|dv|bluray|blu-ray|bdrip|brrip|"
    r"web-dl|webdl|webrip|web|dvdrip|hdtv|remux|remastered|proper|repack|dc|"
    r"extended|unrated|criterion|moc|x264|x265|h\.?264|h\.?265|hevc|xvid|av1|"
    r"10bit|8bit|aac|ac3|eac3|ddp|dd|dts|flac|truehd|atmos|5\.1|7\.1|2\.0|6ch|"
    r"dualaudio|dual|multi|vostfr|ova|mixed|batch|complete|collection|trilogy|"
    r"triology|season|seasons|s\d{1,2}(?:-s?\d{1,2})?|english|japanese|extras|ost)\b)",
    re.IGNORECASE,
)
THREE_D_RE = re.compile(r"\b(?:3d|h-sbs|hsbs|sbs|half-sbs|h-ou|hou)\b", re.IGNORECASE)
SAMPLE_OR_EXTRA_RE = re.compile(
    r"(?:^|[/\\._\-\s])(sample|trailer|featurette|extra|extras|deleted|ost|music|etrg)(?:$|[/\\._\-\s])",
    re.IGNORECASE,
)


def read_api_key(config_dir: Path, app: str, override: str | None) -> str:
    if override:
        return override.strip()
    xml_path = config_dir / app / "config.xml"
    if not xml_path.is_file():
        raise RuntimeError(
            f"Cannot find {xml_path}; pass --{app}-api-key or set {app.upper()}_API_KEY"
        )
    xml = xml_path.read_text(encoding="utf-8")
    match = re.search(r"<ApiKey>([^<]+)</ApiKey>", xml)
    if not match:
        raise RuntimeError(f"ApiKey not found in {xml_path}")
    return match.group(1).strip()


class ArrClient:
    def __init__(self, name: str, base_url: str, api_key: str) -> None:
        self.name = name
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key

    def request(
        self,
        method: str,
        path: str,
        params: dict[str, Any] | None = None,
        body: Any = None,
        timeout: int = 60,
    ) -> Any:
        url = f"{self.base_url}/api/v3/{path.lstrip('/')}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"X-Api-Key": self.api_key}
        if data is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"{self.name} {method} {path} -> HTTP {exc.code}: {err_body}") from exc

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        return self.request("GET", path, params=params)

    def post(self, path: str, body: Any, params: dict[str, Any] | None = None) -> Any:
        return self.request("POST", path, params=params, body=body)

    def put(self, path: str, body: Any, params: dict[str, Any] | None = None) -> Any:
        return self.request("PUT", path, params=params, body=body)

    def delete(
        self,
        path: str,
        params: dict[str, Any] | None = None,
        body: Any = None,
    ) -> Any:
        return self.request("DELETE", path, params=params, body=body)

    def run_command(self, payload: dict[str, Any], timeout: int = 120) -> dict[str, Any]:
        cmd = self.post("command", payload)
        cmd_id = cmd["id"]
        deadline = time.time() + timeout
        while time.time() < deadline:
            status = self.get(f"command/{cmd_id}")
            if status.get("status") in ("completed", "failed", "aborted", "cancelled"):
                return status
            time.sleep(1.5)
        return self.get(f"command/{cmd_id}")


class QBittorrentClient:
    def __init__(self, base_url: str, username: str, password: str) -> None:
        self.base_url = base_url.rstrip("/")
        self._opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
        )
        self.post("auth/login", {"username": username, "password": password})

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        url = f"{self.base_url}/api/v2/{path.lstrip('/')}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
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

    def stop_torrent(self, torrent_hash: str) -> None:
        try:
            self.post("torrents/stop", {"hashes": torrent_hash})
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                self.post("torrents/pause", {"hashes": torrent_hash})
            else:
                raise

    def ensure_category(self, category: str, save_path: str) -> None:
        cats = self.get("torrents/categories") or {}
        if category in cats:
            return
        try:
            self.post("torrents/createCategory", {"category": category, "savePath": save_path})
        except urllib.error.HTTPError as exc:
            if exc.code != 409:
                raise


def read_jellyfin_api_key(config_dir: Path, override: str | None) -> str:
    if override:
        return override.strip()
    seerr_path = config_dir / "seerr" / "settings.json"
    if seerr_path.is_file():
        data = json.loads(seerr_path.read_text(encoding="utf-8"))
        key = str((data.get("jellyfin") or {}).get("apiKey") or "").strip()
        if key:
            return key
    raise RuntimeError(
        f"Cannot find Jellyfin apiKey in {seerr_path}; pass --jellyfin-api-key or set JELLYFIN_API_KEY"
    )


class JellyfinClient:
    def __init__(self, base_url: str, api_key: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        users = self.get("Users") or []
        admin = next(
            (u for u in users if (u.get("Policy") or {}).get("IsAdministrator")),
            None,
        )
        if not admin:
            raise RuntimeError("No Jellyfin administrator user found")
        self.admin_id = str(admin["Id"])

    def request(
        self,
        method: str,
        path: str,
        params: dict[str, Any] | None = None,
        body: Any = None,
        timeout: int = 30,
    ) -> Any:
        url = f"{self.base_url}/{path.lstrip('/')}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"X-Emby-Token": self.api_key}
        if data is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"jellyfin {method} {path} -> HTTP {exc.code}: {err_body}") from exc

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        return self.request("GET", path, params=params)

    def post(self, path: str, body: Any = None) -> Any:
        return self.request("POST", path, body=body)

    def list_library_items(self) -> list[dict[str, Any]]:
        resp = self.get(
            f"Users/{self.admin_id}/Items",
            {
                "IncludeItemTypes": "Series,Movie",
                "Recursive": "true",
                "Fields": "ProviderIds,Tags,Path,Studios,Genres,OfficialRating,ProductionYear",
            },
        )
        return list((resp or {}).get("Items") or [])

    def add_tag(self, item_id: str, tag: str) -> None:
        dto = self.get(f"Users/{self.admin_id}/Items/{item_id}")
        tags = list(dto.get("Tags") or [])
        if any(t.lower() == tag.lower() for t in tags):
            return
        tags.append(tag)
        dto["Tags"] = tags
        self.post(f"Items/{item_id}", body=dto)

    def remove_tag(self, item_id: str, tag: str) -> None:
        dto = self.get(f"Users/{self.admin_id}/Items/{item_id}")
        tags = list(dto.get("Tags") or [])
        new_tags = [t for t in tags if t.lower() != tag.lower()]
        if len(new_tags) == len(tags):
            return
        dto["Tags"] = new_tags
        self.post(f"Items/{item_id}", body=dto)

    def list_tagged_items(self, tag: str) -> list[dict[str, Any]]:
        resp = self.get(
            f"Users/{self.admin_id}/Items",
            {
                "IncludeItemTypes": "Movie,Episode,Season,Series",
                "Recursive": "true",
                "Tags": tag,
                "Fields": "ProviderIds,Tags,Path,SeriesId,ParentIndexNumber,IndexNumber,ProductionYear",
            },
        )
        items = list((resp or {}).get("Items") or [])
        return [
            it
            for it in items
            if any(str(t).lower() == tag.lower() for t in (it.get("Tags") or []))
        ]


def process_broken_media(
    jf: JellyfinClient,
    arr_clients: list[ArrClient],
    broken_tag: str,
    apply: bool,
) -> int:
    """Find Jellyfin items tagged `broken`, blocklist bad grabs, delete files, and re-search in Radarr/Sonarr."""
    tagged = jf.list_tagged_items(broken_tag)
    print(f"\n--- Jellyfin broken-media check (tag={broken_tag!r}) ---")
    if not tagged:
        print("No Jellyfin items tagged as broken.")
        return 0

    radarr = next((c for c in arr_clients if c.name == "radarr"), None)
    sonarr = next((c for c in arr_clients if c.name == "sonarr"), None)

    radarr_movies: list[dict[str, Any]] | None = None
    sonarr_series: list[dict[str, Any]] | None = None
    series_cache: dict[str, dict[str, Any]] = {}
    replaced = 0

    def _match_radarr_movie(item: dict[str, Any]) -> dict[str, Any] | None:
        nonlocal radarr_movies
        if radarr is None:
            return None
        if radarr_movies is None:
            radarr_movies = radarr.get("movie") or []
        pids = {k.lower(): str(v) for k, v in (item.get("ProviderIds") or {}).items() if v}
        tmdb = pids.get("tmdb")
        imdb = pids.get("imdb")
        for m in radarr_movies:
            if tmdb and str(m.get("tmdbId") or "") == tmdb:
                return m
            if imdb and str(m.get("imdbId") or "").lower() == imdb.lower():
                return m
        name_norm = normalize_title(str(item.get("Name") or ""))
        year = item.get("ProductionYear")
        for m in radarr_movies:
            if normalize_title(str(m.get("title") or "")) == name_norm and (
                not year or m.get("year") == year
            ):
                return m
        return None

    def _match_sonarr_series(series_item: dict[str, Any]) -> dict[str, Any] | None:
        nonlocal sonarr_series
        if sonarr is None:
            return None
        if sonarr_series is None:
            sonarr_series = sonarr.get("series") or []
        pids = {k.lower(): str(v) for k, v in (series_item.get("ProviderIds") or {}).items() if v}
        tvdb = pids.get("tvdb")
        imdb = pids.get("imdb")
        for s in sonarr_series:
            if tvdb and str(s.get("tvdbId") or "") == tvdb:
                return s
            if imdb and str(s.get("imdbId") or "").lower() == imdb.lower():
                return s
        name_norm = normalize_title(str(series_item.get("Name") or ""))
        for s in sonarr_series:
            if normalize_title(str(s.get("title") or "")) == name_norm:
                return s
        return None

    def _get_jf_series(series_id: str) -> dict[str, Any]:
        if series_id not in series_cache:
            series_cache[series_id] = jf.get(f"Users/{jf.admin_id}/Items/{series_id}") or {}
        return series_cache[series_id]

    for item in tagged:
        item_type = str(item.get("Type") or "")
        item_id = str(item.get("Id") or "")
        item_name = str(item.get("Name") or item_id)

        if item_type == "Movie":
            movie = _match_radarr_movie(item)
            if not movie or radarr is None:
                print(f"[SKIP] Movie {item_name!r}: not found in Radarr")
                continue
            mid = int(movie["id"])
            history = radarr.get("history/movie", {"movieId": mid}) or []
            grab = next((h for h in history if h.get("eventType") == "grabbed"), None)
            mfile = movie.get("movieFile") or {}
            mfile_id = mfile.get("id")
            print(
                f"[BROKEN MOVIE] {movie.get('title')} ({movie.get('year')}) "
                f"radarr_id={mid} grab_id={grab.get('id') if grab else None} file_id={mfile_id}"
            )
            if apply:
                if grab:
                    try:
                        radarr.post(f"history/failed/{grab['id']}", body={})
                    except Exception as exc:  # noqa: BLE001
                        print(f"  [WARN] blocklist grab {grab['id']} failed: {exc}")
                if mfile_id:
                    radarr.delete(f"moviefile/{mfile_id}")
                if not movie.get("monitored"):
                    movie["monitored"] = True
                    radarr.put(f"movie/{mid}", body=movie)
                radarr.post("command", {"name": "MoviesSearch", "movieIds": [mid]})
                jf.remove_tag(item_id, broken_tag)
                replaced += 1
            continue

        if item_type in ("Episode", "Season", "Series"):
            jf_series = item if item_type == "Series" else _get_jf_series(str(item.get("SeriesId") or ""))
            series = _match_sonarr_series(jf_series)
            if not series or sonarr is None:
                print(f"[SKIP] {item_type} {item_name!r}: series not found in Sonarr")
                continue
            sid = int(series["id"])
            all_eps = sonarr.get("episode", {"seriesId": sid}) or []

            if item_type == "Episode":
                s_num = item.get("ParentIndexNumber")
                e_num = item.get("IndexNumber")
                target_eps = [
                    e
                    for e in all_eps
                    if e.get("seasonNumber") == s_num and e.get("episodeNumber") == e_num
                ]
                search_cmd: dict[str, Any] = {
                    "name": "EpisodeSearch",
                    "episodeIds": [int(e["id"]) for e in target_eps],
                }
            elif item_type == "Season":
                s_num = item.get("IndexNumber")
                target_eps = [e for e in all_eps if e.get("seasonNumber") == s_num]
                search_cmd = {
                    "name": "SeasonSearch",
                    "seriesId": sid,
                    "seasonNumber": s_num,
                }
            else:
                target_eps = list(all_eps)
                search_cmd = {"name": "SeriesSearch", "seriesId": sid}

            if not target_eps:
                print(f"[SKIP] {item_type} {item_name!r}: no matching Sonarr episodes")
                continue

            target_ep_ids = {int(e["id"]) for e in target_eps}
            file_ids = sorted(
                {int(e["episodeFileId"]) for e in target_eps if e.get("episodeFileId")}
            )
            hist_params: dict[str, Any] = {"seriesId": sid}
            if item_type in ("Episode", "Season") and target_eps[0].get("seasonNumber") is not None:
                hist_params["seasonNumber"] = target_eps[0]["seasonNumber"]
            history = sonarr.get("history/series", hist_params) or []
            seen_dl_ids: set[str] = set()
            grab_ids: list[int] = []
            for h in history:
                if h.get("eventType") != "grabbed":
                    continue
                if int(h.get("episodeId") or -1) not in target_ep_ids:
                    continue
                dl_id = str(h.get("downloadId") or h.get("id"))
                if dl_id in seen_dl_ids:
                    continue
                seen_dl_ids.add(dl_id)
                grab_ids.append(int(h["id"]))

            print(
                f"[BROKEN {item_type.upper()}] {series.get('title')} :: {item_name} "
                f"sonarr_id={sid} eps={len(target_eps)} files={len(file_ids)} grabs={len(grab_ids)}"
            )
            if apply:
                for gid in grab_ids:
                    try:
                        sonarr.post(f"history/failed/{gid}", body={})
                    except Exception as exc:  # noqa: BLE001
                        print(f"  [WARN] blocklist grab {gid} failed: {exc}")
                for fid in file_ids:
                    sonarr.delete(f"episodefile/{fid}")
                sonarr.post("command", search_cmd)
                jf.remove_tag(item_id, broken_tag)
                replaced += 1

    return replaced


def ensure_arr_tag(arr: ArrClient, label: str, apply: bool) -> int | None:
    tags = arr.get("tag") or []
    for t in tags:
        if str(t.get("label", "")).lower() == label.lower():
            return int(t["id"])
    if not apply:
        return None
    created = arr.post("tag", {"label": label.lower()})
    return int(created["id"])


def matches_tag_rule(
    item: dict[str, Any],
    rule: dict[str, Any],
    sonarr_anime_tvdb_ids: set[str] | None = None,
) -> bool:
    existing_tags = {str(t).lower() for t in (item.get("Tags") or [])}
    exclude_tag = str(rule.get("exclude_tag") or "").strip().lower()
    if exclude_tag and exclude_tag in existing_tags:
        return False

    exclude_tags = {str(t).strip().lower() for t in (rule.get("exclude_tags") or []) if str(t).strip()}
    if exclude_tags and (existing_tags & exclude_tags):
        return False

    exclude_titles = {str(t).strip().lower() for t in (rule.get("exclude_titles") or []) if str(t).strip()}
    item_name = str(item.get("Name") or "").strip().lower()
    if exclude_titles and item_name in exclude_titles:
        return False

    rule_types = {str(t) for t in (rule.get("types") or [])}
    if rule_types and str(item.get("Type") or "") not in rule_types:
        return False

    min_year = rule.get("min_year")
    max_year = rule.get("max_year")
    if min_year is not None or max_year is not None:
        year = item.get("ProductionYear")
        if not isinstance(year, int):
            return False
        if min_year is not None and year < int(min_year):
            return False
        if max_year is not None and year > int(max_year):
            return False

    rating = str(item.get("OfficialRating") or "").upper().strip()
    blocked = {str(r).upper() for r in (rule.get("blocked_ratings") or [])}
    if rating and rating in blocked:
        return False

    genres = {str(g) for g in (item.get("Genres") or [])}
    genres_l = {g.lower() for g in genres}
    exclude_genres = {str(g).strip().lower() for g in (rule.get("exclude_genres") or []) if str(g).strip()}
    if exclude_genres and (genres_l & exclude_genres):
        return False

    # Optional Sonarr seriesType match (e.g. seriesType == "anime")
    rule_series_types = {str(st).lower() for st in (rule.get("sonarr_series_types") or [])}
    if (
        "anime" in rule_series_types
        and item.get("Type") == "Series"
        and sonarr_anime_tvdb_ids
    ):
        tvdb_id = str((item.get("ProviderIds") or {}).get("Tvdb") or "")
        if tvdb_id and tvdb_id in sonarr_anime_tvdb_ids:
            return True

    always_ratings = {str(r).upper() for r in (rule.get("always_ratings") or [])}
    if rating and rating in always_ratings:
        return True

    genre_ratings = rule.get("genre_ratings") or {}
    gr_ratings = {str(r).upper() for r in (genre_ratings.get("ratings") or [])}
    gr_genres = {str(g) for g in (genre_ratings.get("require_any_genre") or [])}
    if rating and rating in gr_ratings and (not gr_genres or bool(genres & gr_genres)):
        return True

    req_genres = {str(g) for g in (rule.get("require_any_genre") or [])}
    if req_genres and not (genres & req_genres):
        return False

    allowed = {str(r).upper() for r in (rule.get("allowed_ratings") or [])}
    studios = " | ".join(str(s.get("Name") or "") for s in (item.get("Studios") or [])).lower()
    rule_studios = [str(s).lower() for s in (rule.get("studios") or []) if str(s).strip()]
    if rule_studios:
        studio_hit = any(tok in studios for tok in rule_studios)
        if not studio_hit:
            return False
        if rating:
            return not allowed or rating in allowed
        return True if req_genres else bool(genres & {"Animation", "Family"})

    # Genre/year-only rules (no studio list required)
    if req_genres or min_year is not None or max_year is not None:
        if allowed:
            return bool(rating and rating in allowed)
        return True

    return False


def sync_jellyfin_tags(
    jf: JellyfinClient,
    arr_clients: list[ArrClient],
    qb: QBittorrentClient | None,
    sync_tags: list[str],
    tag_rules: dict[str, dict[str, Any]],
    apply: bool,
) -> None:
    norm_sync = [t.strip().lower() for t in sync_tags if t.strip()]
    print(f"\n[jellyfin] Tag sync (tags={norm_sync})")
    if not norm_sync:
        return

    sonarr = next((c for c in arr_clients if c.name == "sonarr"), None)
    radarr = next((c for c in arr_clients if c.name == "radarr"), None)

    series_list = sonarr.get("series") if sonarr else []
    movies_list = radarr.get("movie") if radarr else []
    series_by_id = {int(s["id"]): s for s in series_list}
    movies_by_id = {int(m["id"]): m for m in movies_list}

    # Stage A: qBittorrent tag -> Sonarr / Radarr tag
    if qb is not None:
        torrents = qb.get("torrents/info") or []
        tagged_torrents = [
            (
                t,
                [
                    tg.strip().lower()
                    for tg in str(t.get("tags") or "").split(",")
                    if tg.strip().lower() in norm_sync
                ],
            )
            for t in torrents
        ]
        tagged_torrents = [(t, tgs) for t, tgs in tagged_torrents if tgs]
        if tagged_torrents:
            s_hash_map: dict[str, int] = {}
            r_hash_map: dict[str, int] = {}
            if sonarr:
                for rec in (
                    sonarr.get("queue", {"page": 1, "pageSize": 500, "includeUnknownSeriesItems": "true"})
                    or {}
                ).get("records", []):
                    if rec.get("downloadId") and rec.get("seriesId"):
                        s_hash_map[str(rec["downloadId"]).upper()] = int(rec["seriesId"])
                for rec in (
                    sonarr.get(
                        "history",
                        {"page": 1, "pageSize": 300, "sortKey": "date", "sortDirection": "descending"},
                    )
                    or {}
                ).get("records", []):
                    if rec.get("downloadId") and rec.get("seriesId"):
                        s_hash_map.setdefault(str(rec["downloadId"]).upper(), int(rec["seriesId"]))
            if radarr:
                for rec in (
                    radarr.get("queue", {"page": 1, "pageSize": 500, "includeUnknownMovieItems": "true"})
                    or {}
                ).get("records", []):
                    if rec.get("downloadId") and rec.get("movieId"):
                        r_hash_map[str(rec["downloadId"]).upper()] = int(rec["movieId"])
                for rec in (
                    radarr.get(
                        "history",
                        {"page": 1, "pageSize": 300, "sortKey": "date", "sortDirection": "descending"},
                    )
                    or {}
                ).get("records", []):
                    if rec.get("downloadId") and rec.get("movieId"):
                        r_hash_map.setdefault(str(rec["downloadId"]).upper(), int(rec["movieId"]))

            series_by_norm = {normalize_title(s["title"]): s for s in series_list}
            movies_by_norm = {normalize_title(m["title"]): m for m in movies_list}

            for t, matched_tags in tagged_torrents:
                thash_u = str(t["hash"]).upper()
                tname = str(t.get("name") or "")
                tcat = str(t.get("category") or "").lower()
                qtitle, _ = parse_folder_query(tname)
                norm_q = normalize_title(qtitle) if qtitle else ""

                sid = s_hash_map.get(thash_u)
                if sid is None and sonarr and ("sonarr" in tcat or "tv" in tcat or not tcat):
                    s_match = series_by_norm.get(norm_q)
                    if s_match:
                        sid = int(s_match["id"])

                mid = r_hash_map.get(thash_u)
                if mid is None and radarr and ("radarr" in tcat or "movie" in tcat or not tcat):
                    m_match = movies_by_norm.get(norm_q)
                    if m_match:
                        mid = int(m_match["id"])

                if sid is not None and sonarr and sid in series_by_id:
                    s_obj = series_by_id[sid]
                    for tag_lbl in matched_tags:
                        tid = ensure_arr_tag(sonarr, tag_lbl, apply)
                        if tid is not None and tid in (s_obj.get("tags") or []):
                            continue
                        if apply and tid is not None:
                            full = sonarr.get(f"series/{sid}")
                            full_tags = list(full.get("tags") or [])
                            if tid not in full_tags:
                                full_tags.append(tid)
                                full["tags"] = full_tags
                                updated = sonarr.put(f"series/{sid}", full)
                                series_by_id[sid] = updated
                            print(f"  [QB->SONARR] tagged [{sid}] {s_obj['title']} with {tag_lbl!r}")
                        else:
                            print(f"  [DRY-RUN QB->SONARR] would tag [{sid}] {s_obj['title']} with {tag_lbl!r}")
                elif mid is not None and radarr and mid in movies_by_id:
                    m_obj = movies_by_id[mid]
                    for tag_lbl in matched_tags:
                        tid = ensure_arr_tag(radarr, tag_lbl, apply)
                        if tid is not None and tid in (m_obj.get("tags") or []):
                            continue
                        if apply and tid is not None:
                            full = radarr.get(f"movie/{mid}")
                            full_tags = list(full.get("tags") or [])
                            if tid not in full_tags:
                                full_tags.append(tid)
                                full["tags"] = full_tags
                                updated = radarr.put(f"movie/{mid}", full)
                                movies_by_id[mid] = updated
                            print(f"  [QB->RADARR] tagged [{mid}] {m_obj['title']} with {tag_lbl!r}")
                        else:
                            print(f"  [DRY-RUN QB->RADARR] would tag [{mid}] {m_obj['title']} with {tag_lbl!r}")
                else:
                    print(f"  [SKIP QB tag] unmatched torrent {tname!r} (tags={matched_tags})")

    # Stage B: Sonarr / Radarr tag -> Jellyfin item Tags
    jf_items = jf.list_library_items()
    jf_series_by_tvdb: dict[str, dict[str, Any]] = {}
    jf_series_by_tmdb: dict[str, dict[str, Any]] = {}
    jf_movies_by_tmdb: dict[str, dict[str, Any]] = {}
    jf_movies_by_imdb: dict[str, dict[str, Any]] = {}
    for it in jf_items:
        pids = it.get("ProviderIds") or {}
        if it.get("Type") == "Series":
            if pids.get("Tvdb"):
                jf_series_by_tvdb[str(pids["Tvdb"])] = it
            if pids.get("Tmdb"):
                jf_series_by_tmdb[str(pids["Tmdb"])] = it
        elif it.get("Type") == "Movie":
            if pids.get("Tmdb"):
                jf_movies_by_tmdb[str(pids["Tmdb"])] = it
            if pids.get("Imdb"):
                jf_movies_by_imdb[str(pids["Imdb"])] = it

    synced = 0
    already_synced = 0
    not_in_jf = 0

    if sonarr:
        s_tag_map = {
            str(t["label"]).lower(): int(t["id"]) for t in (sonarr.get("tag") or [])
        }
        for tag_lbl in norm_sync:
            tid = s_tag_map.get(tag_lbl)
            if tid is None:
                continue
            for s_obj in series_by_id.values():
                if tid not in (s_obj.get("tags") or []):
                    continue
                jf_it = jf_series_by_tvdb.get(str(s_obj.get("tvdbId") or "")) or jf_series_by_tmdb.get(
                    str(s_obj.get("tmdbId") or "")
                )
                if not jf_it:
                    not_in_jf += 1
                    print(f"  [PENDING] Sonarr [{s_obj['id']}] {s_obj['title']} (tag={tag_lbl!r}) not in Jellyfin yet")
                    continue
                if any(t.lower() == tag_lbl for t in (jf_it.get("Tags") or [])):
                    already_synced += 1
                    continue
                if apply:
                    jf.add_tag(str(jf_it["Id"]), tag_lbl)
                    jf_it.setdefault("Tags", []).append(tag_lbl)
                    print(f"  [SONARR->JELLYFIN] tagged Series {jf_it['Name']!r} with {tag_lbl!r}")
                else:
                    print(f"  [DRY-RUN SONARR->JELLYFIN] would tag Series {jf_it['Name']!r} with {tag_lbl!r}")
                synced += 1

    if radarr:
        r_tag_map = {
            str(t["label"]).lower(): int(t["id"]) for t in (radarr.get("tag") or [])
        }
        for tag_lbl in norm_sync:
            tid = r_tag_map.get(tag_lbl)
            if tid is None:
                continue
            for m_obj in movies_by_id.values():
                if tid not in (m_obj.get("tags") or []):
                    continue
                jf_it = jf_movies_by_tmdb.get(str(m_obj.get("tmdbId") or "")) or jf_movies_by_imdb.get(
                    str(m_obj.get("imdbId") or "")
                )
                if not jf_it:
                    not_in_jf += 1
                    print(f"  [PENDING] Radarr [{m_obj['id']}] {m_obj['title']} (tag={tag_lbl!r}) not in Jellyfin yet")
                    continue
                if any(t.lower() == tag_lbl for t in (jf_it.get("Tags") or [])):
                    already_synced += 1
                    continue
                if apply:
                    jf.add_tag(str(jf_it["Id"]), tag_lbl)
                    jf_it.setdefault("Tags", []).append(tag_lbl)
                    print(f"  [RADARR->JELLYFIN] tagged Movie {jf_it['Name']!r} with {tag_lbl!r}")
                else:
                    print(f"  [DRY-RUN RADARR->JELLYFIN] would tag Movie {jf_it['Name']!r} with {tag_lbl!r}")
                synced += 1

    # Stage C: Declarative studio/rating/genre rules -> Jellyfin item Tags
    rule_tagged = 0
    rule_already = 0
    sonarr_anime_tvdb_ids = {
        str(s.get("tvdbId"))
        for s in series_by_id.values()
        if str(s.get("seriesType") or "").lower() == "anime" and s.get("tvdbId")
    }
    if tag_rules:
        for tag_lbl, rule in tag_rules.items():
            tag_l = tag_lbl.strip().lower()
            if not tag_l:
                continue
            for jf_it in jf_items:
                if not matches_tag_rule(jf_it, rule, sonarr_anime_tvdb_ids):
                    continue
                if any(t.lower() == tag_l for t in (jf_it.get("Tags") or [])):
                    rule_already += 1
                    continue
                if apply:
                    jf.add_tag(str(jf_it["Id"]), tag_l)
                    jf_it.setdefault("Tags", []).append(tag_l)
                    print(
                        f"  [RULE->JELLYFIN] tagged {jf_it.get('Type')} {jf_it.get('Name')!r} "
                        f"({jf_it.get('ProductionYear')}) with {tag_l!r}"
                    )
                else:
                    print(
                        f"  [DRY-RUN RULE->JELLYFIN] would tag {jf_it.get('Type')} {jf_it.get('Name')!r} "
                        f"({jf_it.get('ProductionYear')}) with {tag_l!r}"
                    )
                rule_tagged += 1

    print(
        f"  jellyfin_items={len(jf_items)} arr_newly_tagged={synced} "
        f"arr_already_tagged={already_synced} not_in_jellyfin_yet={not_in_jf} "
        f"rule_newly_tagged={rule_tagged} rule_already_tagged={rule_already}"
    )


def qb_credentials_from_arr(clients: list[ArrClient]) -> tuple[str, str]:
    for arr in clients:
        for dc in arr.get("downloadclient"):
            if dc.get("implementation") == "QBittorrent" and dc.get("enable"):
                fields = {f["name"]: f.get("value") for f in dc.get("fields", [])}
                return str(fields.get("username") or ""), str(fields.get("password") or "")
    raise RuntimeError(
        "Could not discover qBittorrent credentials from Sonarr/Radarr; pass --qb-user/--qb-pass"
    )


def fetch_queue_by_hash(arr: ArrClient) -> dict[str, list[int]]:
    params: dict[str, Any] = {"page": 1, "pageSize": 500}
    if arr.name == "sonarr":
        params["includeUnknownSeriesItems"] = "true"
    else:
        params["includeUnknownMovieItems"] = "true"
    queue = arr.get("queue", params)
    by_hash: dict[str, list[int]] = {}
    for rec in queue.get("records", []):
        dl_id = rec.get("downloadId")
        qid = rec.get("id")
        if dl_id and qid is not None:
            by_hash.setdefault(str(dl_id).upper(), []).append(int(qid))
    return by_hash


def process_stalled(
    qb: QBittorrentClient,
    arr_clients: list[ArrClient],
    stalled_minutes: int,
    stalled_tag: str,
    stalled_category: str,
    apply: bool,
) -> None:
    print(
        f"\n[qbittorrent] Stalled torrent check "
        f"(threshold={stalled_minutes}m active & idle, 0 seeds, tag={stalled_tag!r}, category={stalled_category!r})"
    )
    torrents = qb.get("torrents/info") or []
    prefs = qb.get("app/preferences") or {}
    default_save_path = str(prefs.get("save_path") or "/downloads")
    now = int(time.time())
    threshold_s = stalled_minutes * 60

    queues: dict[str, dict[str, list[int]]] = {
        arr.name: fetch_queue_by_hash(arr) for arr in arr_clients
    }

    candidates: list[tuple[dict[str, Any], float, float]] = []
    protected = 0
    for t in torrents:
        state = t.get("state")
        if state not in ("metaDL", "stalledDL"):
            continue
        if (t.get("dlspeed") or 0) > 0 or (t.get("num_seeds") or 0) > 0:
            continue

        tags = {tag.strip().lower() for tag in str(t.get("tags") or "").split(",") if tag.strip()}
        if stalled_tag.lower() in tags or "keep" in tags:
            protected += 1
            continue

        time_active = int(t.get("time_active") or 0)
        last_activity = int(t.get("last_activity") or 0)
        added_on = int(t.get("added_on") or 0)
        ref_ts = last_activity if last_activity > 0 else added_on
        idle_s = max(0, now - ref_ts) if ref_ts > 0 else 0

        if time_active >= threshold_s and idle_s >= threshold_s:
            candidates.append((t, time_active / 60.0, idle_s / 60.0))

    print(
        f"  torrents={len(torrents)} stalled_candidates={len(candidates)} "
        f"protected_by_tag={protected}"
    )
    if not candidates:
        return

    if apply and stalled_category:
        qb.ensure_category(stalled_category, default_save_path)

    for t, act_m, idle_m in candidates:
        thash = str(t["hash"])
        thash_u = thash.upper()
        name = str(t.get("name") or thash)
        state = str(t.get("state"))
        cat = str(t.get("category") or "")

        matched_arr: list[tuple[ArrClient, list[int]]] = []
        for arr in arr_clients:
            qids = queues.get(arr.name, {}).get(thash_u)
            if qids:
                matched_arr.append((arr, qids))

        arr_summary = (
            ", ".join(f"{arr.name}({len(qids)} queue item(s))" for arr, qids in matched_arr)
            if matched_arr
            else "untracked by *arr"
        )

        if not apply:
            print(
                f"  [DRY-RUN stalled] [{state}] {name} "
                f"(active={act_m:.0f}m idle={idle_m:.0f}m cat={cat or '-'}) -> "
                f"stop + tag={stalled_tag!r} + cat={stalled_category!r}; "
                f"blocklist & re-search in {arr_summary}"
            )
            continue

        # 1. Tell Sonarr/Radarr first (while queue item is still visible) to blocklist + search again
        #    with removeFromClient=false so the torrent stays stopped in qBittorrent.
        for arr, qids in matched_arr:
            params = {
                "removeFromClient": "false",
                "blocklist": "true",
                "skipRedownload": "false",
            }
            if len(qids) == 1:
                arr.delete(f"queue/{qids[0]}", params=params)
            else:
                arr.delete("queue/bulk", params=params, body={"ids": qids})

        # 2. Stop, tag, and move category in qBittorrent so *arr does not re-ingest it.
        qb.stop_torrent(thash)
        if stalled_tag:
            qb.post("torrents/addTags", {"hashes": thash, "tags": stalled_tag})
        if stalled_category:
            qb.post("torrents/setCategory", {"hashes": thash, "category": stalled_category})

        print(
            f"  [STALLED->HANDLED] [{state}] {name} "
            f"(active={act_m:.0f}m idle={idle_m:.0f}m) -> "
            f"stopped + tagged {stalled_tag!r} + cat={stalled_category!r}; "
            f"blocklisted & re-searched in {arr_summary}"
        )


def normalize_title(text: str) -> str:
    cleaned = text.lower().replace("&", " and ")
    cleaned = re.sub(r"[^a-z0-9]+", " ", cleaned)
    return " ".join(cleaned.split())


def parse_folder_query(folder_name: str) -> tuple[str, int | None]:
    """Extract a clean title search query and optional release year from a folder name."""
    name = re.sub(r"\[?\s*www\.[^\s\]]+\s*\]?\s*-?\s*", " ", folder_name, flags=re.IGNORECASE)
    # Strip bracketed metadata and parenthesized non-year metadata
    name = re.sub(r"\[[^\]]*\]", " ", name)

    # Extract first plausible release year (1920-2035), ignoring ranges like 2001-2011
    year: int | None = None
    year_range = re.search(r"\b(19\d{2}|20\d{2})\s*-\s*(19\d{2}|20\d{2})\b", name)
    if not year_range:
        ym = re.search(r"(?:^|[\s.(\-_])(19\d{2}|20[0-3]\d)(?:$|[\s.)\-_])", name)
        if ym:
            year = int(ym.group(1))
            name = name[: ym.start()]

    # Remove AKA suffix
    name = re.split(r"\baka\b", name, maxsplit=1, flags=re.IGNORECASE)[0]
    name = re.sub(r"\([^)]*\)", " ", name)
    name = re.sub(r"[._]+", " ", name)
    # Truncate at first release-noise token
    noise = RELEASE_NOISE_RE.search(name)
    if noise:
        name = name[: noise.start()]
    # Strip trailing part markers like "1-2"
    name = re.sub(r"\s+\d+\s*-\s*\d+\s*$", "", name)
    name = re.sub(r"\s+", " ", name).strip(" -_")
    return name, year


def is_multi_movie_pack(folder: Path) -> bool:
    """Detect folders containing multiple distinct movie subdirectories."""
    if not folder.is_dir():
        return False
    name_l = folder.name.lower()
    if any(tok in name_l for tok in ("collection", "trilogy", "triology", "anthology", "quadrilogy")):
        return True
    subdirs_with_video = 0
    for child in folder.iterdir():
        if not child.is_dir():
            continue
        cl = child.name.lower()
        if any(tok in cl for tok in ("extra", "featurette", "bonus", "music", "trailer", "sub", "sample")):
            continue
        has_vid = any(
            p.is_file()
            and p.suffix.lower() in VIDEO_EXTS
            and not SAMPLE_OR_EXTRA_RE.search(p.name)
            for p in child.rglob("*")
        )
        if has_vid:
            subdirs_with_video += 1
    return subdirs_with_video >= 2


def list_main_videos(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    videos = [
        p
        for p in folder.rglob("*")
        if p.is_file()
        and p.suffix.lower() in VIDEO_EXTS
        and not SAMPLE_OR_EXTRA_RE.search(str(p.relative_to(folder)))
    ]
    videos.sort(key=lambda p: p.stat().st_size, reverse=True)
    return videos


def resolve_profile_id(client: ArrClient, profile_name: str) -> int:
    profiles = client.get("qualityprofile")
    for p in profiles:
        if p.get("name", "").lower() == profile_name.lower():
            return int(p["id"])
    available = [p.get("name") for p in profiles]
    raise RuntimeError(
        f"{client.name}: quality profile {profile_name!r} not found (available: {available})"
    )


def process_clients(client: ArrClient, apply: bool, clean_mappings: bool) -> None:
    print(f"\n[{client.name}] Download clients & remote path mappings")
    clients = client.get("downloadclient")
    active_hosts: set[str] = set()
    for dc in clients:
        fields = {f["name"]: f.get("value") for f in dc.get("fields", [])}
        host = str(fields.get("host", ""))
        port = fields.get("port")
        if dc.get("enable") and host:
            active_hosts.add(host)
        print(
            f"  client id={dc['id']} name={dc['name']} impl={dc['implementation']} "
            f"enabled={dc['enable']} endpoint={host}:{port}"
        )

    mappings = client.get("remotepathmapping")
    if not mappings:
        print("  mappings: none")
    for m in mappings:
        host = m.get("host", "")
        stale = bool(active_hosts) and host not in active_hosts
        tag = " [STALE]" if stale else " [OK]"
        print(
            f"  mapping id={m['id']} host={host} {m['remotePath']} -> {m['localPath']}{tag}"
        )
        if stale and clean_mappings:
            if apply:
                client.delete(f"remotepathmapping/{m['id']}")
                print(f"    -> DELETED stale mapping id={m['id']} (host={host})")
            else:
                print(f"    -> DRY-RUN: would delete stale mapping id={m['id']} (host={host})")

    health = client.get("health")
    if health:
        for h in health:
            print(f"  health [{h.get('type')}] {h.get('source')}: {h.get('message')}")


def process_queue(
    client: ArrClient,
    apply: bool,
    allow_3d: bool,
    allow_upgrade: bool,
) -> None:
    print(f"\n[{client.name}] Queue / pending manual imports")
    params: dict[str, Any] = {"page": 1, "pageSize": 200}
    if client.name == "sonarr":
        params.update(
            {
                "includeUnknownSeriesItems": "true",
                "includeSeries": "true",
                "includeEpisode": "true",
            }
        )
    else:
        params.update({"includeUnknownMovieItems": "true", "includeMovie": "true"})

    queue = client.get("queue", params)
    records = queue.get("records", [])
    candidates: dict[str, dict[str, Any]] = {}
    downloading = 0
    for rec in records:
        status = rec.get("status")
        tstate = rec.get("trackedDownloadState")
        tracked = rec.get("trackedDownloadStatus")
        if status == "completed" and (
            tstate in ("importPending", "importBlocked", "importFailed")
            or tracked in ("warning", "error")
        ):
            dl_id = rec.get("downloadId")
            if dl_id and dl_id not in candidates:
                candidates[dl_id] = rec
        else:
            downloading += 1

    print(
        f"  total={queue.get('totalRecords', len(records))} "
        f"downloading/queued={downloading} import_blocked={len(candidates)}"
    )

    if not candidates:
        return

    existing_movies = (
        {m["id"]: m for m in client.get("movie")} if client.name == "radarr" else {}
    )

    for dl_id, rec in candidates.items():
        title = rec.get("title", "")
        if not allow_3d and THREE_D_RE.search(title):
            print(f"  [SKIP 3D] {title} (pass --allow-3d to include)")
            continue

        items = client.get(
            "manualimport", {"downloadId": dl_id, "filterExistingFiles": "true"}
        )
        if not items:
            print(f"  [SKIP empty] {title} (no importable files returned)")
            continue

        if client.name == "radarr":
            # Guard against multi-movie packs where Radarr maps multiple files to the same movie
            movie_ids = [
                (it.get("movie") or {}).get("id")
                for it in items
                if (it.get("movie") or {}).get("id")
            ]
            if len(items) > 1 and len(set(movie_ids)) < len(items):
                print(
                    f"  [SKIP multi-file mismatch] {title} ({len(items)} files mapped to {set(movie_ids)})"
                )
                continue

        import_files: list[dict[str, Any]] = []
        skipped_reasons: list[str] = []
        for it in items:
            rejs = [r.get("reason") for r in it.get("rejections", [])]
            if rejs:
                skipped_reasons.append(f"{it.get('relativePath')}: rejections={rejs}")
                continue
            if client.name == "radarr":
                movie = it.get("movie") or {}
                mid = movie.get("id")
                if not mid:
                    skipped_reasons.append(f"{it.get('relativePath')}: no matched movie")
                    continue
                if not allow_upgrade and existing_movies.get(mid, {}).get("hasFile"):
                    skipped_reasons.append(
                        f"{it.get('relativePath')}: movie id={mid} ({movie.get('title')}) already hasFile"
                    )
                    continue
                import_files.append(
                    {
                        "path": it["path"],
                        "folderName": it.get("folderName") or Path(it["path"]).parent.name,
                        "movieId": mid,
                        "quality": it["quality"],
                        "languages": it.get("languages", []),
                        "downloadId": dl_id,
                        "indexerFlags": it.get("indexerFlags", 0),
                    }
                )
            else:
                series = it.get("series") or {}
                episodes = it.get("episodes") or []
                if not series.get("id") or not episodes:
                    skipped_reasons.append(f"{it.get('relativePath')}: unmatched series/episodes")
                    continue
                import_files.append(
                    {
                        "path": it["path"],
                        "folderName": it.get("folderName") or Path(it["path"]).parent.name,
                        "seriesId": series["id"],
                        "episodeIds": [e["id"] for e in episodes],
                        "quality": it["quality"],
                        "languages": it.get("languages", []),
                        "downloadId": dl_id,
                        "releaseGroup": it.get("releaseGroup", ""),
                        "indexerFlags": it.get("indexerFlags", 0),
                    }
                )

        for reason in skipped_reasons:
            print(f"  [SKIP] {title} -> {reason}")

        if not import_files:
            continue

        if apply:
            res = client.run_command(
                {
                    "name": "ManualImport",
                    "importMode": "auto",
                    "files": import_files,
                }
            )
            print(
                f"  [IMPORTED] {title} ({len(import_files)} file(s)) -> "
                f"status={res.get('status')} msg={res.get('message')}"
            )
        else:
            print(f"  [DRY-RUN] would ManualImport {title} ({len(import_files)} file(s))")


def pick_best_lookup(
    results: list[dict[str, Any]], query: str, year: int | None
) -> dict[str, Any] | None:
    if not results:
        return None
    norm_q = normalize_title(query)
    scored: list[tuple[int, dict[str, Any]]] = []
    for item in results[:10]:
        titles = [item.get("title", ""), item.get("originalTitle", "")]
        for alt in item.get("alternateTitles") or []:
            if isinstance(alt, dict) and alt.get("title"):
                titles.append(alt["title"])
        norm_titles = {normalize_title(t) for t in titles if t}
        exact = norm_q in norm_titles
        item_year = item.get("year")
        year_ok = year is None or (item_year is not None and abs(int(item_year) - year) <= 1)

        if exact and year_ok:
            score = 100 + (10 if year is not None and item_year == year else 0)
            scored.append((score, item))
        elif year is not None and item_year == year and any(
            norm_q in nt or nt in norm_q for nt in norm_titles if nt
        ):
            scored.append((70, item))
    if not scored:
        return None
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return scored[0][1]


def process_unmapped_radarr(
    client: ArrClient,
    profile_name: str,
    apply: bool,
    monitor: bool,
) -> None:
    print(f"\n[{client.name}] Unmapped library folders")
    roots = client.get("rootfolder")
    if not roots:
        print("  no root folders configured")
        return

    profile_id = resolve_profile_id(client, profile_name)
    movies = client.get("movie")
    by_tmdb = {m["tmdbId"]: m for m in movies}

    for root in roots:
        root_path = root["path"]
        unmapped = root.get("unmappedFolders", [])
        print(f"  root={root_path} unmapped={len(unmapped)}")
        for uf in unmapped:
            fname = uf["name"]
            fpath = Path(uf["path"])

            if is_multi_movie_pack(fpath):
                print(f"  [SKIP multi-movie pack] {fname}")
                continue

            videos = list_main_videos(fpath)
            if not videos:
                print(f"  [SKIP no video] {fname}")
                continue

            query, year = parse_folder_query(fname)
            if not query:
                print(f"  [SKIP unparseable] {fname}")
                continue

            search_term = f"{query} {year}" if year else query
            results = client.get("movie/lookup", {"term": search_term})
            match = pick_best_lookup(results, query, year)
            if not match:
                print(f"  [SKIP ambiguous/not on TMDB] {fname} (query={search_term!r})")
                continue

            tmdb_id = match["tmdbId"]
            existing = by_tmdb.get(tmdb_id)
            if existing:
                if existing.get("hasFile"):
                    print(
                        f"  [SKIP duplicate] {fname} -> already tracked as "
                        f"[{existing['id']}] {existing['title']} ({existing.get('year')}) at {existing['path']}"
                    )
                    continue
                if apply:
                    full = client.get(f"movie/{existing['id']}")
                    full["path"] = str(fpath)
                    client.put(f"movie/{existing['id']}", full, params={"moveFiles": "false"})
                    res = client.run_command({"name": "RescanMovie", "movieId": existing["id"]})
                    updated = client.get(f"movie/{existing['id']}")
                    print(
                        f"  [REPOINTED] [{existing['id']}] {existing['title']} ({existing.get('year')}) -> "
                        f"{fpath} | rescan={res.get('status')} hasFile={updated.get('hasFile')}"
                    )
                else:
                    print(
                        f"  [DRY-RUN repoint] [{existing['id']}] {existing['title']} ({existing.get('year')}) "
                        f"{existing['path']} -> {fpath}"
                    )
                continue

            if apply:
                payload = client.get("movie/lookup/tmdb", {"tmdbId": str(tmdb_id)})
                payload["qualityProfileId"] = profile_id
                payload["rootFolderPath"] = root_path
                payload["path"] = str(fpath)
                payload["monitored"] = monitor
                payload["minimumAvailability"] = "released"
                payload["addOptions"] = {"searchForMovie": False}
                created = client.post("movie", payload)
                res = client.run_command({"name": "RescanMovie", "movieId": created["id"]})
                refreshed = client.get(f"movie/{created['id']}")
                has_file = refreshed.get("hasFile")

                # Fallback: if filename lacks year/quality so RescanMovie missed it, attach the main file
                if not has_file and len(videos) == 1:
                    mi = client.get(
                        "manualimport",
                        {
                            "folder": str(fpath),
                            "movieId": str(created["id"]),
                            "filterExistingFiles": "true",
                        },
                    )
                    main_file = next(
                        (
                            x
                            for x in mi
                            if Path(x["path"]) == videos[0] and not x.get("rejections")
                        ),
                        None,
                    )
                    if main_file:
                        qual = main_file.get("quality") or {
                            "quality": {"id": 7, "name": "Bluray-1080p"},
                            "revision": {"version": 1, "real": 0, "isRepack": False},
                        }
                        if (qual.get("quality") or {}).get("name") == "Unknown":
                            q_guess = (
                                {"id": 7, "name": "Bluray-1080p"}
                                if "1080" in videos[0].name
                                else {"id": 6, "name": "Bluray-720p"}
                                if "720" in videos[0].name
                                else {"id": 2, "name": "DVD"}
                            )
                            qual = {
                                "quality": q_guess,
                                "revision": {"version": 1, "real": 0, "isRepack": False},
                            }
                        client.run_command(
                            {
                                "name": "ManualImport",
                                "importMode": "move",
                                "files": [
                                    {
                                        "path": main_file["path"],
                                        "folderName": main_file.get("folderName") or Path(main_file["path"]).parent.name,
                                        "movieId": created["id"],
                                        "quality": qual,
                                        "languages": main_file.get("languages")
                                        or [{"id": 1, "name": "English"}],
                                    }
                                ],
                            }
                        )
                        refreshed = client.get(f"movie/{created['id']}")
                        has_file = refreshed.get("hasFile")

                by_tmdb[tmdb_id] = refreshed
                print(
                    f"  [ADDED] [{created['id']}] {created['title']} ({created.get('year')}) -> "
                    f"{fpath} | rescan={res.get('status')} hasFile={has_file}"
                )
            else:
                print(
                    f"  [DRY-RUN add] {match['title']} ({match.get('year')}) [tmdb={tmdb_id}] -> {fpath}"
                )


def process_unmapped_sonarr(
    client: ArrClient,
    profile_name: str,
    apply: bool,
    monitor: bool,
) -> None:
    print(f"\n[{client.name}] Unmapped library folders")
    roots = client.get("rootfolder")
    if not roots:
        print("  no root folders configured")
        return

    profile_id = resolve_profile_id(client, profile_name)
    series_list = client.get("series")
    by_tvdb = {s["tvdbId"]: s for s in series_list}

    for root in roots:
        root_path = root["path"]
        unmapped = root.get("unmappedFolders", [])
        print(f"  root={root_path} unmapped={len(unmapped)}")
        for uf in unmapped:
            fname = uf["name"]
            fpath = Path(uf["path"])

            videos = list_main_videos(fpath)
            if not videos:
                print(f"  [SKIP no video] {fname}")
                continue

            query, year = parse_folder_query(fname)
            if not query:
                print(f"  [SKIP unparseable] {fname}")
                continue

            search_term = f"{query} {year}" if year else query
            results = client.get("series/lookup", {"term": search_term})
            match = pick_best_lookup(results, query, year)
            if not match:
                print(f"  [SKIP ambiguous/not on TVDB] {fname} (query={search_term!r})")
                continue

            tvdb_id = match["tvdbId"]
            existing = by_tvdb.get(tvdb_id)
            if existing:
                ep_count = (existing.get("statistics") or {}).get("episodeFileCount", 0)
                if ep_count > 0:
                    print(
                        f"  [SKIP duplicate] {fname} -> already tracked as "
                        f"[{existing['id']}] {existing['title']} ({existing.get('year')}) "
                        f"({ep_count} episodes at {existing['path']})"
                    )
                    continue
                if apply:
                    full = client.get(f"series/{existing['id']}")
                    full["path"] = str(fpath)
                    client.put(f"series/{existing['id']}", full, params={"moveFiles": "false"})
                    res = client.run_command({"name": "RescanSeries", "seriesId": existing["id"]})
                    updated = client.get(f"series/{existing['id']}")
                    ep_now = (updated.get("statistics") or {}).get("episodeFileCount", 0)
                    print(
                        f"  [REPOINTED] [{existing['id']}] {existing['title']} -> "
                        f"{fpath} | rescan={res.get('status')} episodes={ep_now}"
                    )
                else:
                    print(
                        f"  [DRY-RUN repoint] [{existing['id']}] {existing['title']} "
                        f"{existing['path']} -> {fpath}"
                    )
                continue

            if apply:
                lookup_res = client.get("series/lookup", {"term": f"tvdb:{tvdb_id}"})
                payload = next((x for x in lookup_res if x.get("tvdbId") == tvdb_id), None)
                if not payload:
                    print(f"  [SKIP lookup failed] {fname} (tvdb={tvdb_id})")
                    continue
                payload["qualityProfileId"] = profile_id
                payload["rootFolderPath"] = root_path
                payload["path"] = str(fpath)
                payload["seasonFolder"] = True
                payload["monitored"] = monitor
                payload["addOptions"] = {
                    "monitor": "all" if monitor else "none",
                    "searchForMissingEpisodes": False,
                    "searchForCutoffUnmetEpisodes": False,
                }
                created = client.post("series", payload)
                res = client.run_command({"name": "RescanSeries", "seriesId": created["id"]})
                refreshed = client.get(f"series/{created['id']}")
                by_tvdb[tvdb_id] = refreshed
                stats = refreshed.get("statistics") or {}
                print(
                    f"  [ADDED] [{created['id']}] {created['title']} ({created.get('year')}) -> "
                    f"{fpath} | rescan={res.get('status')} "
                    f"episodes={stats.get('episodeFileCount')}/{stats.get('totalEpisodeCount')}"
                )
            else:
                print(
                    f"  [DRY-RUN add] {match['title']} ({match.get('year')}) [tvdb={tvdb_id}] -> {fpath}"
                )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Idempotent Sonarr/Radarr API import, path-repair, and download-client audit tool (dry-run by default)."
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Execute changes (default is dry-run).",
    )
    parser.add_argument("--all", action="store_true", help="Run queue, unmapped, and client checks (default).")
    parser.add_argument("--queue", action="store_true", help="Process completed/import-blocked queue items.")
    parser.add_argument("--unmapped", action="store_true", help="Fix stale paths and import unmapped library folders.")
    parser.add_argument("--clients", action="store_true", help="Audit download clients and remote path mappings.")
    parser.add_argument(
        "--prune-stalled",
        action="store_true",
        help="Stop & tag dead 0-seed metaDL/stalledDL torrents in qBittorrent and tell Sonarr/Radarr to blocklist + search for another release.",
    )
    parser.add_argument(
        "--stalled-minutes",
        type=int,
        default=int(os.environ.get("STALLED_MINUTES", "60")),
        help="Minimum active AND idle minutes with 0 seeds before stopping a stalled torrent (default: 60).",
    )
    parser.add_argument(
        "--stalled-tag",
        default=os.environ.get("STALLED_TAG", "stalled"),
        help="qBittorrent tag applied to stopped stalled torrents (default: stalled).",
    )
    parser.add_argument(
        "--stalled-category",
        default=os.environ.get("STALLED_CATEGORY", "stalled"),
        help="qBittorrent category moved onto stopped stalled torrents so *arr ignores them (default: stalled).",
    )
    parser.add_argument(
        "--qb-url",
        default=os.environ.get("QB_URL", "http://127.0.0.1:8081"),
        help="qBittorrent WebUI base URL.",
    )
    parser.add_argument(
        "--qb-user",
        default=os.environ.get("QB_USER"),
        help="Optional qBittorrent username override (defaults to Sonarr/Radarr download client config).",
    )
    parser.add_argument(
        "--qb-pass",
        default=os.environ.get("QB_PASS"),
        help="Optional qBittorrent password override (defaults to Sonarr/Radarr download client config).",
    )
    parser.add_argument(
        "--sync-jellyfin-tags",
        action="store_true",
        help="Propagate tags (default: kids) from qBittorrent -> Sonarr/Radarr -> Jellyfin item Tags.",
    )
    parser.add_argument(
        "--replace-broken",
        action="store_true",
        help="Find Jellyfin items tagged broken, blocklist their last grab, delete files, trigger Radarr/Sonarr search, and clear the tag.",
    )
    parser.add_argument(
        "--broken-tag",
        default=os.environ.get("JELLYFIN_BROKEN_TAG", "broken"),
        help="Jellyfin tag name that triggers broken-media replacement (default: broken).",
    )
    parser.add_argument(
        "--sync-tags",
        default=os.environ.get("JELLYFIN_SYNC_TAGS", "kids"),
        help="Comma-separated tag labels to propagate to Jellyfin (default: kids).",
    )
    parser.add_argument(
        "--jellyfin-url",
        default=os.environ.get("JELLYFIN_URL", "http://127.0.0.1:8096"),
        help="Jellyfin base URL.",
    )
    parser.add_argument(
        "--jellyfin-api-key",
        default=os.environ.get("JELLYFIN_API_KEY"),
        help="Optional Jellyfin API key override (defaults to seerr/settings.json).",
    )
    parser.add_argument(
        "--tag-rules-file",
        default=os.environ.get("JELLYFIN_TAG_RULES_FILE", str(DEFAULT_TAG_RULES_FILE)),
        help=f"Optional JSON file of Jellyfin studio/rating auto-tag rules (default: {DEFAULT_TAG_RULES_FILE}).",
    )
    parser.add_argument(
        "--clean-mappings",
        action="store_true",
        help="Delete stale remote path mappings whose host matches no enabled download client (requires --apply).",
    )
    parser.add_argument("--sonarr-only", action="store_true", help="Only run against Sonarr.")
    parser.add_argument("--radarr-only", action="store_true", help="Only run against Radarr.")
    parser.add_argument("--allow-3d", action="store_true", help="Allow queue ManualImport of 3D/H-SBS releases.")
    parser.add_argument(
        "--allow-upgrade",
        action="store_true",
        help="Allow Radarr queue ManualImport over movies that already have a file.",
    )
    parser.add_argument(
        "--monitor",
        action="store_true",
        help="Mark newly added unmapped movies/series as monitored (default: unmonitored).",
    )
    parser.add_argument(
        "--config-dir",
        default=os.environ.get("MEDIA_CONFIG_DIR", "/home/drif/code/torrenting/media-stack/config"),
        help="Directory containing sonarr/config.xml and radarr/config.xml.",
    )
    parser.add_argument(
        "--sonarr-url",
        default=os.environ.get("SONARR_URL", "http://127.0.0.1:8989"),
        help="Sonarr base URL.",
    )
    parser.add_argument(
        "--radarr-url",
        default=os.environ.get("RADARR_URL", "http://127.0.0.1:7878"),
        help="Radarr base URL.",
    )
    parser.add_argument(
        "--sonarr-api-key",
        default=os.environ.get("SONARR_API_KEY"),
        help="Optional Sonarr API key override.",
    )
    parser.add_argument(
        "--radarr-api-key",
        default=os.environ.get("RADARR_API_KEY"),
        help="Optional Radarr API key override.",
    )
    parser.add_argument(
        "--sonarr-profile",
        default=os.environ.get("SONARR_PROFILE", "WEB-1080p"),
        help="Quality profile name for newly added Sonarr series.",
    )
    parser.add_argument(
        "--radarr-profile",
        default=os.environ.get("RADARR_PROFILE", "HD Bluray + WEB"),
        help="Quality profile name for newly added Radarr movies.",
    )
    return parser


def main() -> int:
    started = time.monotonic()
    args = build_parser().parse_args()
    if args.sonarr_only and args.radarr_only:
        print("Error: --sonarr-only and --radarr-only are mutually exclusive", file=sys.stderr)
        return 2

    any_explicit = (
        args.queue
        or args.unmapped
        or args.clients
        or args.prune_stalled
        or args.sync_jellyfin_tags
        or args.replace_broken
    )
    run_queue = args.queue or args.all or not any_explicit
    run_unmapped = args.unmapped or args.all or not any_explicit
    run_clients = args.clients or args.all or not any_explicit
    run_stalled = args.prune_stalled
    run_jf_tags = args.sync_jellyfin_tags
    run_broken = args.replace_broken

    mode = "APPLY" if args.apply else "DRY-RUN"
    print(f"=== arr-import ({mode}) ===")

    config_dir = Path(args.config_dir)
    rc = 0
    arr_clients: list[ArrClient] = []

    if not args.radarr_only:
        try:
            s_key = read_api_key(config_dir, "sonarr", args.sonarr_api_key)
            sonarr = ArrClient("sonarr", args.sonarr_url, s_key)
            arr_clients.append(sonarr)
            if run_clients:
                process_clients(sonarr, args.apply, args.clean_mappings)
            if run_queue:
                process_queue(sonarr, args.apply, args.allow_3d, args.allow_upgrade)
            if run_unmapped:
                process_unmapped_sonarr(sonarr, args.sonarr_profile, args.apply, args.monitor)
        except Exception as exc:  # noqa: BLE001
            print(f"[ERROR] sonarr: {exc}", file=sys.stderr)
            rc = 1

    if not args.sonarr_only:
        try:
            r_key = read_api_key(config_dir, "radarr", args.radarr_api_key)
            radarr = ArrClient("radarr", args.radarr_url, r_key)
            arr_clients.append(radarr)
            if run_clients:
                process_clients(radarr, args.apply, args.clean_mappings)
            if run_queue:
                process_queue(radarr, args.apply, args.allow_3d, args.allow_upgrade)
            if run_unmapped:
                process_unmapped_radarr(radarr, args.radarr_profile, args.apply, args.monitor)
        except Exception as exc:  # noqa: BLE001
            print(f"[ERROR] radarr: {exc}", file=sys.stderr)
            rc = 1

    qb_client: QBittorrentClient | None = None
    if run_stalled or run_jf_tags:
        try:
            qb_user = args.qb_user
            qb_pass = args.qb_pass
            if qb_user is None or qb_pass is None:
                qb_user, qb_pass = qb_credentials_from_arr(arr_clients)
            qb_client = QBittorrentClient(args.qb_url, qb_user, qb_pass)
        except Exception as exc:  # noqa: BLE001
            if run_stalled:
                print(f"[ERROR] qbittorrent login: {exc}", file=sys.stderr)
                rc = 1
            else:
                print(f"[WARN] qbittorrent unavailable (skipping QB->*arr tag stage): {exc}", file=sys.stderr)

    if run_stalled and qb_client is not None:
        try:
            process_stalled(
                qb_client,
                arr_clients,
                args.stalled_minutes,
                args.stalled_tag,
                args.stalled_category,
                args.apply,
            )
        except Exception as exc:  # noqa: BLE001
            print(f"[ERROR] qbittorrent stalled-prune: {exc}", file=sys.stderr)
            rc = 1

    if run_jf_tags or run_broken:
        try:
            jf_key = read_jellyfin_api_key(config_dir, args.jellyfin_api_key)
            jf = JellyfinClient(args.jellyfin_url, jf_key)
            if run_jf_tags:
                sync_tags = [t.strip() for t in args.sync_tags.split(",") if t.strip()]
                rules_path = Path(args.tag_rules_file)
                tag_rules: dict[str, dict[str, Any]] = (
                    json.loads(rules_path.read_text(encoding="utf-8"))
                    if rules_path.is_file()
                    else {}
                )
                sync_jellyfin_tags(jf, arr_clients, qb_client, sync_tags, tag_rules, args.apply)
            if run_broken:
                process_broken_media(jf, arr_clients, args.broken_tag, args.apply)
        except Exception as exc:  # noqa: BLE001
            print(f"[ERROR] jellyfin automation: {exc}", file=sys.stderr)
            rc = 1

    if not args.apply:
        print("\nDry-run complete. Re-run with --apply to execute changes.")

    if otel_emit is not None:
        duration = round(time.monotonic() - started, 3)
        tasks = [
            name
            for name, active in (
                ("queue", run_queue),
                ("unmapped", run_unmapped),
                ("clients", run_clients),
                ("stalled-prune", run_stalled),
                ("jellyfin-tag-sync", run_jf_tags),
                ("replace-broken", run_broken),
            )
            if active
        ]
        task_label = ",".join(tasks) or "default"
        otel_emit.emit_gauges(
            "arr-import",
            {
                "arr_automation_duration_seconds": duration,
                "arr_automation_exit_code": rc,
                "arr_automation_last_run_timestamp_seconds": time.time(),
            },
            attributes={"task": task_label, "apply": args.apply},
        )
        otel_emit.emit_log(
            "arr-import",
            f"arr-import ({mode}) tasks={task_label} rc={rc} duration={duration}s",
            severity="ERROR" if rc != 0 else "INFO",
            attributes={"task": task_label, "apply": args.apply, "rc": rc, "duration_seconds": duration},
        )
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
