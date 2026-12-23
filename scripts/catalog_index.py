#!/usr/bin/env python3
"""Fast local O(1) catalog lookup index & duplicate checker for Altair Catalog.

Builds a lightweight gitignored JSON index under `.cache/catalog_index.json` (or
scans directly in <50ms) so maintainers and contributors never accidentally add
duplicate apps by slug, alias, WinGet ID, Scoop package, Chocolatey ID, GitHub
`owner/repo`, normalized name, or homepage URL.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
import tomllib
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

DEFAULT_CATALOG_DIR = Path("catalog")
DEFAULT_INDEX_PATH = Path(".cache/catalog_index.json")
STANDARD_SCOOP_BUCKETS = ("main/", "extras/", "games/", "versions/")


def normalize_name(raw: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", raw.strip().lower())


def normalize_homepage(raw: str) -> str:
    text = raw.strip()
    if not text:
        return ""
    parsed = urlparse(text if "://" in text else f"https://{text}")
    host = parsed.netloc.lower().removeprefix("www.")
    path = parsed.path.rstrip("/").lower()
    if not host:
        return ""
    return f"{host}{path}"


def extract_github_slug(raw: str) -> str | None:
    text = raw.strip().rstrip("/").removesuffix(".git")
    m = re.match(r"^(?:https?://github\.com/)?([A-Za-z0-9._-]+/[A-Za-z0-9._-]+)$", text)
    if not m:
        return None
    slug = m.group(1).lower()
    if ".." in slug or any(part in (".", "..") for part in slug.split("/")):
        return None
    return slug


def catalog_source_files(catalog_dir: Path) -> list[Path]:
    files: list[Path] = []
    curated = catalog_dir / "curated.toml"
    if curated.exists():
        files.append(curated)
    apps_dir = catalog_dir / "apps"
    if apps_dir.is_dir():
        files.extend(sorted(apps_dir.glob("*.toml")))
    return files


def compute_catalog_fingerprint(catalog_dir: Path) -> str:
    h = hashlib.sha256()
    for path in catalog_source_files(catalog_dir):
        stat = path.stat()
        rel = path.relative_to(catalog_dir).as_posix()
        h.update(f"{rel}:{stat.st_size}:{stat.st_mtime_ns}:".encode("utf-8"))
        h.update(path.read_bytes())
        h.update(b"\n")
    return h.hexdigest()


def load_apps_with_origin(catalog_dir: Path) -> list[tuple[str, dict[str, Any]]]:
    entries: list[tuple[str, dict[str, Any]]] = []
    for file in catalog_source_files(catalog_dir):
        data = tomllib.loads(file.read_text(encoding="utf-8"))
        if "apps" in data:
            for app in data["apps"]:
                entries.append((str(file), app))
        elif "slug" in data:
            entries.append((str(file), data))
    return entries


def build_index(catalog_dir: Path, source_fingerprint: str | None = None) -> dict[str, Any]:
    fingerprint = source_fingerprint if source_fingerprint is not None else compute_catalog_fingerprint(catalog_dir)
    entries = load_apps_with_origin(catalog_dir)
    records: dict[str, dict[str, str]] = {}
    by_slug: dict[str, str] = {}
    by_alias: dict[str, str] = {}
    by_winget: dict[str, str] = {}
    by_scoop: dict[str, str] = {}
    by_choco: dict[str, str] = {}
    by_github: dict[str, str] = {}
    by_name: dict[str, str] = {}
    by_homepage: dict[str, str] = {}

    for origin, app in entries:
        slug = str(app.get("slug", "")).strip()
        if not slug:
            continue
        sources = app.get("sources", {})
        rec = {
            "slug": slug,
            "name": str(app.get("name", "")),
            "origin": origin.replace("\\", "/"),
            "winget": str(sources.get("winget") or ""),
            "scoop": str(sources.get("scoop") or ""),
            "choco": str(sources.get("choco") or ""),
            "github_repo": str(sources.get("github_repo") or ""),
            "homepage": str(app.get("homepage") or ""),
        }
        records[slug] = rec
        by_slug[slug.lower()] = slug
        for alias in app.get("aliases", []):
            a = str(alias).strip().lower()
            if a:
                by_alias[a] = slug
        if rec["winget"]:
            by_winget[rec["winget"].lower()] = slug
        if rec["scoop"]:
            by_scoop[rec["scoop"].rsplit("/", 1)[-1].lower()] = slug
            by_scoop[rec["scoop"].lower()] = slug
        if rec["choco"]:
            by_choco[rec["choco"].lower()] = slug
        if rec["github_repo"]:
            by_github[rec["github_repo"].lower()] = slug
        norm_name = normalize_name(rec["name"])
        if norm_name:
            by_name[norm_name] = slug
        norm_home = normalize_homepage(rec["homepage"])
        if norm_home:
            by_homepage[norm_home] = slug

    return {
        "source_fingerprint": fingerprint,
        "app_count": len(records),
        "records": records,
        "by_slug": by_slug,
        "by_alias": by_alias,
        "by_winget": by_winget,
        "by_scoop": by_scoop,
        "by_choco": by_choco,
        "by_github": by_github,
        "by_name": by_name,
        "by_homepage": by_homepage,
    }


def lookup_matches(index: dict[str, Any], query: str) -> list[tuple[str, dict[str, str]]]:
    raw = query.strip()
    if not raw:
        return []
    lower = raw.lower()
    norm_n = normalize_name(raw)
    norm_h = normalize_homepage(raw)
    gh = extract_github_slug(raw)
    scoop_short = lower.rsplit("/", 1)[-1]
    is_explicit_github = lower.startswith(("https://github.com/", "http://github.com/")) or lower.endswith(".git")
    is_standard_scoop = lower.startswith(STANDARD_SCOOP_BUCKETS)
    scoop_exact = index["by_scoop"].get(lower) if not is_explicit_github else None

    hits: list[tuple[str, str]] = []
    seen: set[str] = set()

    def add(reason: str, slug: str | None) -> None:
        if slug and slug not in seen:
            seen.add(slug)
            hits.append((reason, slug))

    add("slug", index["by_slug"].get(lower))
    add("alias", index["by_alias"].get(lower))
    add("winget", index["by_winget"].get(lower))
    if scoop_exact:
        add("scoop", scoop_exact)
    elif is_standard_scoop:
        add("scoop", index["by_scoop"].get(scoop_short))
    else:
        if gh:
            add("github_repo", index["by_github"].get(gh))
        else:
            add("scoop", index["by_scoop"].get(scoop_short))
    add("choco", index["by_choco"].get(lower))
    if norm_n:
        add("name", index["by_name"].get(norm_n))
    if norm_h:
        add("homepage", index["by_homepage"].get(norm_h))

    return [(reason, index["records"][slug]) for reason, slug in hits]


def save_index(index: dict[str, Any], out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(index, indent=2, sort_keys=True) + "\n"
    fd, tmp_name = tempfile.mkstemp(
        dir=out_path.parent,
        prefix=f".{out_path.name}.",
        suffix=".tmp",
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, out_path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def load_or_build(catalog_dir: Path, index_path: Path, rebuild: bool = False) -> dict[str, Any]:
    current_fingerprint = compute_catalog_fingerprint(catalog_dir)
    if not rebuild and index_path.is_file():
        try:
            cached = json.loads(index_path.read_text(encoding="utf-8"))
            if isinstance(cached, dict) and cached.get("source_fingerprint") == current_fingerprint:
                return cached
        except (OSError, json.JSONDecodeError, ValueError):
            pass
    idx = build_index(catalog_dir, source_fingerprint=current_fingerprint)
    save_index(idx, index_path)
    return idx


def main() -> int:
    parser = argparse.ArgumentParser(description="Fast Altair Catalog duplicate lookup index")
    parser.add_argument("--catalog-dir", default=str(DEFAULT_CATALOG_DIR))
    parser.add_argument("--index", default=str(DEFAULT_INDEX_PATH))
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("build", help="Rebuild local .cache/catalog_index.json")
    sub.add_parser("stats", help="Show index counts")

    p_check = sub.add_parser("check", help="Check one or more queries for duplicates")
    p_check.add_argument("queries", nargs="+")
    p_check.add_argument("--rebuild", action="store_true")

    p_batch = sub.add_parser("check-file", help="Check one query per line from a text file")
    p_batch.add_argument("file")
    p_batch.add_argument("--rebuild", action="store_true")

    args = parser.parse_args()
    cat_dir = Path(args.catalog_dir)
    idx_path = Path(args.index)

    if args.cmd == "build":
        idx = build_index(cat_dir)
        save_index(idx, idx_path)
        print(f"Indexed {idx['app_count']} apps -> {idx_path}")
        return 0

    if args.cmd == "stats":
        idx = load_or_build(cat_dir, idx_path, rebuild=True)
        print(
            f"apps={idx['app_count']} winget={len(idx['by_winget'])} "
            f"scoop={len(idx['by_scoop'])} choco={len(idx['by_choco'])} "
            f"github={len(idx['by_github'])} aliases={len(idx['by_alias'])}"
        )
        return 0

    queries: list[str] = []
    if args.cmd == "check":
        queries = args.queries
    elif args.cmd == "check-file":
        queries = [
            line.strip()
            for line in Path(args.file).read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]

    idx = load_or_build(cat_dir, idx_path, rebuild=args.rebuild)
    found_any = False
    for q in queries:
        matches = lookup_matches(idx, q)
        if matches:
            found_any = True
            for reason, rec in matches:
                print(
                    f"DUPLICATE [{reason}] '{q}' -> slug={rec['slug']} name='{rec['name']}' "
                    f"winget='{rec['winget']}' github='{rec['github_repo']}' ({rec['origin']})"
                )
        else:
            print(f"NEW '{q}'")
    return 1 if found_any else 0


if __name__ == "__main__":
    raise SystemExit(main())
