#!/usr/bin/env bash
set -euo pipefail

MEDIA_ROOT="${MEDIA_ROOT:-/kyogre}"
MOVIES_DIR="${MEDIA_ROOT}/movies"
SHOWS_DIR="${MEDIA_ROOT}/shows"
DOWNLOADS_DIR="${MEDIA_ROOT}/downloads"
TRASH_DIR="${MEDIA_ROOT}/.dedup-trash"

APPLY=0
DELETE_FOREVER=0
DO_RELINK=0
DO_MOVIES=0
DO_SHOWS=0
DO_PERMS=0

usage() {
  cat <<'EOF'
Usage: dedup-media.sh [OPTIONS]

Dry-run by default: prints proposed actions and reclaimable space without
modifying any files. Pass --apply to execute.

Modes (pick one or more, or --all):
  --relink-downloads   Hardlink unlinked copies in movies/shows back to downloads
                       (verifies with cmp -s; preserves qBittorrent seeding)
  --dedup-movies       Keep newest main movie file per title/folder; move older copies
  --dedup-shows        Keep newest episode per show + SxxExx; move older copies
  --fix-perms          Set /kyogre ownership to 993:993 and perms u+rwX,g+rwX,o+rX,o-w
  --all                Run --relink-downloads, --dedup-movies, and --dedup-shows

Options:
  --apply              Actually perform changes (default: dry-run)
  --trash-dir <dir>    Move duplicates here instead of deleting (default: /kyogre/.dedup-trash)
  --delete             Permanently rm duplicates instead of moving to trash
  -h, --help           Show this help

Examples:
  ./dedup-media.sh --all
  ./dedup-media.sh --all --apply
  ./dedup-media.sh --fix-perms --apply
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --apply) APPLY=1 ;;
    --delete) DELETE_FOREVER=1 ;;
    --trash-dir)
      shift
      TRASH_DIR="${1:?Missing --trash-dir argument}"
      ;;
    --relink-downloads) DO_RELINK=1 ;;
    --dedup-movies) DO_MOVIES=1 ;;
    --dedup-shows) DO_SHOWS=1 ;;
    --fix-perms) DO_PERMS=1 ;;
    --all)
      DO_RELINK=1
      DO_MOVIES=1
      DO_SHOWS=1
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage >&2
      exit 1
      ;;
  esac
  shift
done

if (( DO_RELINK + DO_MOVIES + DO_SHOWS + DO_PERMS == 0 )); then
  usage
  exit 1
fi

human_gb() {
  awk -v b="$1" 'BEGIN { printf "%.2f GB", b / 1000000000 }'
}

remove_or_trash() {
  local target="$1"
  if (( APPLY == 0 )); then
    return 0
  fi
  if (( DELETE_FOREVER == 1 )); then
    rm -rf -- "$target"
  else
    local rel="${target#"${MEDIA_ROOT}/"}"
    local dest="${TRASH_DIR}/${rel}"
    mkdir -p -- "$(dirname -- "$dest")"
    mv -- "$target" "$dest"
  fi
}

relink_downloads() {
  echo "=== [1] Scanning for unlinked copies between ${DOWNLOADS_DIR} and ${MOVIES_DIR}/${SHOWS_DIR} ==="
  local tmp_list
  tmp_list=$(mktemp)
  trap 'rm -f -- "$tmp_list"' RETURN

  find "$DOWNLOADS_DIR" "$MOVIES_DIR" "$SHOWS_DIR" \
    -type f -size +50M \
    \( -iname '*.mkv' -o -iname '*.mp4' -o -iname '*.avi' -o -iname '*.m4v' -o -iname '*.mov' -o -iname '*.wmv' -o -iname '*.ts' \) \
    -printf '%i\t%s\t%p\n' 2>/dev/null \
  | awk -F'\t' -v dl_prefix="${DOWNLOADS_DIR}/" '
    {
      ino = $1; sz = $2; p = $3;
      if (index(p, dl_prefix) == 1) {
        dl_ino[sz] = dl_ino[sz] " " ino;
        dl_path[sz] = p;
      } else {
        lib_cnt++;
        lib_ino[lib_cnt] = ino;
        lib_sz[lib_cnt] = sz;
        lib_p[lib_cnt] = p;
      }
    }
    END {
      for (i = 1; i <= lib_cnt; i++) {
        sz = lib_sz[i]; ino = lib_ino[i]; p = lib_p[i];
        if ((sz in dl_ino) && index(dl_ino[sz], " " ino) == 0) {
          printf "%s\t%s\t%s\n", sz, dl_path[sz], p;
        }
      }
    }
  ' > "$tmp_list"

  local total_bytes=0
  local count=0
  while IFS=$'\t' read -r sz src dst; do
    [[ -z "$src" || -z "$dst" ]] && continue
    if cmp -s -- "$src" "$dst"; then
      count=$((count + 1))
      total_bytes=$((total_bytes + sz))
      echo "  RELINK ($(human_gb "$sz")):"
      echo "    src: $src"
      echo "    dst: $dst"
      if (( APPLY == 1 )); then
        local tmp_link="${dst}.dedup_link.$$"
        ln -- "$src" "$tmp_link"
        mv -f -- "$tmp_link" "$dst"
      fi
    else
      echo "  SKIP (same size, content differs): $dst"
    fi
  done < "$tmp_list"

  echo "Relink summary: ${count} file(s), $(human_gb "$total_bytes") reclaimable."
  echo
}

dedup_movies() {
  echo "=== [2] Scanning ${MOVIES_DIR} for duplicate movies ==="
  local tmp_list
  tmp_list=$(mktemp)
  trap 'rm -f -- "$tmp_list"' RETURN

  # (a) Multiple main video files inside the same movie directory
  #     Excludes extras/featurettes/samples and multi-part (part1/cd1/disc1) files.
  find "$MOVIES_DIR" -mindepth 2 -type f -size +200M \
    \( -iname '*.mkv' -o -iname '*.mp4' -o -iname '*.avi' -o -iname '*.m4v' -o -iname '*.mov' -o -iname '*.wmv' -o -iname '*.ts' \) \
    ! -path '*/Featurettes/*' ! -path '*/Extras/*' ! -path '*/Deleted Scenes/*' \
    ! -path '*/Behind The Scenes/*' ! -path '*/Shorts/*' ! -path '*/Trailers/*' ! -path '*/Specials/*' \
    ! -iname 'sample*' \
    -printf '%T@\t%s\t%h\t%p\n' 2>/dev/null \
  | awk -F'\t' -v root="$MOVIES_DIR" '
    {
      mt = $1; sz = $2; dir = $3; p = $4;
      if (dir == root) next;
      low = tolower(p);
      if (low ~ /(^|[^a-z0-9])(part|cd|disc|disk)[ ._-]?[0-9]+([^0-9]|$)/) next;
      if (low ~ / [12]\([0-9]{4}\)/) next;
      cnt[dir]++;
      rows[dir, cnt[dir]] = mt "\t" sz "\t" p;
    }
    END {
      for (d in cnt) {
        if (cnt[d] < 2) continue;
        # Find newest by mtime
        best = 1;
        split(rows[d, 1], a, "\t"); best_mt = a[1] + 0;
        for (i = 2; i <= cnt[d]; i++) {
          split(rows[d, i], b, "\t");
          if ((b[1] + 0) > best_mt) { best_mt = b[1] + 0; best = i; }
        }
        split(rows[d, best], keep_f, "\t");
        printf "KEEP\t%s\t%s\t%s\n", keep_f[2], keep_f[1], keep_f[3];
        for (i = 1; i <= cnt[d]; i++) {
          if (i == best) continue;
          split(rows[d, i], rm_f, "\t");
          printf "RM\t%s\t%s\t%s\n", rm_f[2], rm_f[1], rm_f[3];
        }
      }
    }
  ' > "$tmp_list"

  # (b) Duplicate top-level movie folders with same normalized "title (year)"
  find "$MOVIES_DIR" -mindepth 1 -maxdepth 1 -printf '%T@\t%f\t%p\n' 2>/dev/null \
  | awk -F'\t' '
    {
      mt = $1; name = $2; p = $3;
      low = tolower(name);
      if (match(low, /^(.+[^0-9])((19|20)[0-9]{2})([^0-9]|$)/, m)) {
        t = m[1];
        gsub(/[^a-z0-9]+/, " ", t);
        gsub(/^ +| +$/, "", t);
        key = t " (" m[2] ")";
        cnt[key]++;
        rows[key, cnt[key]] = mt "\t" p;
      }
    }
    END {
      for (k in cnt) {
        if (cnt[k] < 2) continue;
        best = 1;
        split(rows[k, 1], a, "\t"); best_mt = a[1] + 0;
        for (i = 2; i <= cnt[k]; i++) {
          split(rows[k, i], b, "\t");
          if ((b[1] + 0) > best_mt) { best_mt = b[1] + 0; best = i; }
        }
        split(rows[k, best], keep_f, "\t");
        printf "KEEP_DIR\t0\t%s\t%s\n", keep_f[1], keep_f[2];
        for (i = 1; i <= cnt[k]; i++) {
          if (i == best) continue;
          split(rows[k, i], rm_f, "\t");
          printf "RM_DIR\t0\t%s\t%s\n", rm_f[1], rm_f[2];
        }
      }
    }
  ' >> "$tmp_list"

  local total_bytes=0
  local count=0
  while IFS=$'\t' read -r action sz mt path; do
    local ts
    ts=$(date -d "@${mt%.*}" '+%Y-%m-%d %H:%M' 2>/dev/null || echo "$mt")
    case "$action" in
      KEEP)
        echo "  KEEP   ($(human_gb "$sz"), $ts): $path"
        ;;
      RM)
        count=$((count + 1))
        total_bytes=$((total_bytes + sz))
        echo "  REMOVE ($(human_gb "$sz"), $ts): $path"
        remove_or_trash "$path"
        ;;
      KEEP_DIR)
        echo "  KEEP DIR ($ts): $path"
        ;;
      RM_DIR)
        local dir_sz
        dir_sz=$(du -sb -- "$path" | awk '{print $1}')
        count=$((count + 1))
        total_bytes=$((total_bytes + dir_sz))
        echo "  REMOVE DIR ($(human_gb "$dir_sz"), $ts): $path"
        remove_or_trash "$path"
        ;;
    esac
  done < "$tmp_list"

  echo "Movie dedup summary: ${count} item(s), $(human_gb "$total_bytes") reclaimable."
  echo
}

dedup_shows() {
  echo "=== [3] Scanning ${SHOWS_DIR} for duplicate episodes (SxxExx) ==="
  local tmp_list
  tmp_list=$(mktemp)
  trap 'rm -f -- "$tmp_list"' RETURN

  find "$SHOWS_DIR" -type f -size +50M \
    \( -iname '*.mkv' -o -iname '*.mp4' -o -iname '*.avi' -o -iname '*.m4v' -o -iname '*.mov' -o -iname '*.wmv' -o -iname '*.ts' \) \
    ! -path '*/Featurettes/*' ! -path '*/Extras/*' ! -path '*/Deleted Scenes/*' \
    ! -path '*/Lossless Atmos Tracks/*' ! -iname 'sample*' \
    -printf '%T@\t%s\t%p\n' 2>/dev/null \
  | awk -F'\t' -v root="${SHOWS_DIR}/" '
    {
      mt = $1; sz = $2; p = $3;
      rel = p;
      sub("^" root, "", rel);
      split(rel, parts, "/");
      show = parts[1];
      low = tolower(rel);
      if (match(low, /s[0-9]{2}e[0-9]{2}/, m)) {
        key = show " :: " m[0];
        cnt[key]++;
        rows[key, cnt[key]] = mt "\t" sz "\t" p;
      }
    }
    END {
      for (k in cnt) {
        if (cnt[k] < 2) continue;
        best = 1;
        split(rows[k, 1], a, "\t"); best_mt = a[1] + 0;
        for (i = 2; i <= cnt[k]; i++) {
          split(rows[k, i], b, "\t");
          if ((b[1] + 0) > best_mt) { best_mt = b[1] + 0; best = i; }
        }
        split(rows[k, best], keep_f, "\t");
        printf "KEEP\t%s\t%s\t%s\n", keep_f[2], keep_f[1], keep_f[3];
        for (i = 1; i <= cnt[k]; i++) {
          if (i == best) continue;
          split(rows[k, i], rm_f, "\t");
          printf "RM\t%s\t%s\t%s\n", rm_f[2], rm_f[1], rm_f[3];
        }
      }
    }
  ' > "$tmp_list"

  local total_bytes=0
  local count=0
  while IFS=$'\t' read -r action sz mt path; do
    local ts
    ts=$(date -d "@${mt%.*}" '+%Y-%m-%d %H:%M' 2>/dev/null || echo "$mt")
    if [[ "$action" == "KEEP" ]]; then
      echo "  KEEP   ($(human_gb "$sz"), $ts): $path"
    else
      count=$((count + 1))
      total_bytes=$((total_bytes + sz))
      echo "  REMOVE ($(human_gb "$sz"), $ts): $path"
      remove_or_trash "$path"
    fi
  done < "$tmp_list"

  echo "Show dedup summary: ${count} file(s), $(human_gb "$total_bytes") reclaimable."
  echo
}

fix_perms() {
  echo "=== [4] Fixing ownership (993:993) and permissions on ${MEDIA_ROOT} ==="
  if (( APPLY == 0 )); then
    echo "  [dry-run] Would run: chown -R 993:993 ${MEDIA_ROOT}"
    echo "  [dry-run] Would run: chmod -R u+rwX,g+rwX,o+rX,o-w ${MEDIA_ROOT}"
  else
    chown -R 993:993 "$MEDIA_ROOT"
    chmod -R u+rwX,g+rwX,o+rX,o-w "$MEDIA_ROOT"
    echo "  Done."
  fi
  echo
}

if (( APPLY == 0 )); then
  echo "*** DRY-RUN MODE (no files will be modified; pass --apply to execute) ***"
  echo
fi

(( DO_RELINK == 1 )) && relink_downloads
(( DO_MOVIES == 1 )) && dedup_movies
(( DO_SHOWS == 1 )) && dedup_shows
(( DO_PERMS == 1 )) && fix_perms
