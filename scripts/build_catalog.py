#!/usr/bin/env python3
"""Validates Altair curated catalogs and compiles `catalog.sqlite.zst` + `manifest.json`."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tomllib
from pathlib import Path
from urllib.parse import urlparse

FALLBACK_CATEGORIES = {
    "browsers",
    "developer",
    "media",
    "design",
    "productivity",
    "utilities",
    "customization",
    "hardware",
    "gaming",
    "security",
    "communication",
    "ai",
    "cloud",
    "education",
    "finance",
    "foss-gems",
}

SUPPORTED_I18N_LOCALES = ("de-DE", "es-ES", "fr-FR", "hi-IN", "ja-JP", "pt-BR", "th-TH", "tr-TR", "uk-UA", "zh-CN")

VALID_BADGES = {
    "foss",
    "portable",
    "verified",
    "no-telemetry",
    "self-updating",
    "no-admin",
}

VALID_SCOOP_BUCKETS = ("main/", "extras/", "games/", "versions/")

VALID_ASSET_EXTENSIONS = (
    ".exe",
    ".msi",
    ".msix",
    ".msixbundle",
    ".appx",
    ".appxbundle",
    ".zip",
    ".7z",
)


def _is_https_url(value: object) -> bool:
    if not isinstance(value, str):
        return False
    url = value.strip()
    if not url.startswith("https://") or any(ch.isspace() or ord(ch) < 32 for ch in url):
        return False
    parsed = urlparse(url)
    return parsed.scheme == "https" and bool(parsed.netloc)


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS apps (
    slug TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    publisher TEXT NOT NULL,
    summary TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    categories_json TEXT NOT NULL DEFAULT '[]',
    tags_json TEXT NOT NULL DEFAULT '[]',
    badges_json TEXT NOT NULL DEFAULT '[]',
    license TEXT NOT NULL DEFAULT '',
    homepage TEXT NOT NULL DEFAULT '',
    repository TEXT,
    version TEXT NOT NULL DEFAULT '',
    size_mb REAL,
    installer_type TEXT NOT NULL DEFAULT '',
    self_updating INTEGER NOT NULL DEFAULT 0,
    no_admin_required INTEGER NOT NULL DEFAULT 0,
    winget_id TEXT,
    scoop_id TEXT,
    choco_id TEXT,
    github_repo TEXT,
    github_setup_asset TEXT,
    github_portable_asset TEXT,
    github_arm64_asset TEXT,
    portable_available INTEGER NOT NULL DEFAULT 0,
    icon_path TEXT,
    screenshots_json TEXT NOT NULL DEFAULT '[]',
    is_curated INTEGER NOT NULL DEFAULT 1,
    popularity_score INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_apps_winget_id ON apps(winget_id);
CREATE INDEX IF NOT EXISTS idx_apps_curated_pop ON apps(is_curated, popularity_score DESC);

CREATE VIRTUAL TABLE IF NOT EXISTS apps_fts USING fts5(
    slug UNINDEXED,
    name,
    publisher,
    summary,
    tags,
    winget_id,
    tokenize = 'unicode61 remove_diacritics 1'
);

CREATE TABLE IF NOT EXISTS starter_packs (
    slug TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    tagline TEXT NOT NULL,
    description TEXT NOT NULL,
    app_slugs_json TEXT NOT NULL,
    accent_hex TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def load_catalog(
    catalog_dir: Path,
) -> tuple[list[dict], list[dict], list[dict], list[dict]]:
    curated_path = catalog_dir / "curated.toml"
    packs_path = catalog_dir / "starter_packs.toml"
    categories_path = catalog_dir / "categories.toml"
    collections_path = catalog_dir / "discover_collections.toml"

    apps: list[dict] = []
    if curated_path.exists():
        apps.extend(tomllib.loads(curated_path.read_text(encoding="utf-8")).get("apps", []))

    apps_dir = catalog_dir / "apps"
    if apps_dir.is_dir():
        for file in sorted(apps_dir.glob("*.toml")):
            data = tomllib.loads(file.read_text(encoding="utf-8"))
            if "apps" in data:
                apps.extend(data["apps"])
            elif "slug" in data:
                apps.append(data)

    packs: list[dict] = []
    if packs_path.exists():
        packs.extend(tomllib.loads(packs_path.read_text(encoding="utf-8")).get("packs", []))

    categories: list[dict] = []
    if categories_path.exists():
        categories.extend(
            tomllib.loads(categories_path.read_text(encoding="utf-8")).get("categories", [])
        )

    collections: list[dict] = []
    if collections_path.exists():
        collections.extend(
            tomllib.loads(collections_path.read_text(encoding="utf-8")).get("collections", [])
        )

    return apps, packs, categories, collections


def load_enrichment(path: str | None) -> dict[str, dict]:
    if not path:
        return {}
    p = Path(path)
    if not p.is_file():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        pkgs = data.get("packages", {})
        return pkgs if isinstance(pkgs, dict) else {}
    except Exception as exc:
        print(f"WARNING: Failed to load enrichment file '{p}': {exc}", file=sys.stderr)
        return {}


def validate_catalog(
    apps: list[dict],
    packs: list[dict],
    categories: list[dict],
    collections: list[dict],
) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    seen_slugs: set[str] = set()
    seen_aliases: dict[str, str] = {}
    seen_winget_ids: dict[str, str] = {}
    seen_scoop_ids: dict[str, str] = {}
    seen_choco_ids: dict[str, str] = {}
    seen_github_repos: dict[str, str] = {}
    seen_names: dict[str, str] = {}
    seen_homepages: dict[str, str] = {}
    slug_re = re.compile(r"^[a-z0-9][a-z0-9-]{1,63}$")
    gh_re = re.compile(r"^(?!.*\.\.)(?!\./)(?!.*/\.$)[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$")
    hex_color_re = re.compile(r"^#[0-9A-Fa-f]{6}$")

    valid_categories: set[str] = set()
    if categories:
        seen_cats: set[str] = set()
        seen_cat_aliases: dict[str, str] = {}
        for idx, cat in enumerate(categories):
            cslug = str(cat.get("slug", "")).strip()
            if not cslug or not slug_re.match(cslug):
                errors.append(f"Category #{idx + 1} has invalid or missing slug '{cslug}'")
                continue
            if cslug in seen_cats:
                errors.append(f"Duplicate category slug '{cslug}'")
            seen_cats.add(cslug)
            valid_categories.add(cslug)
            cat_aliases = cat.get("aliases", [])
            if not isinstance(cat_aliases, list):
                errors.append(f"Category '{cslug}' field 'aliases' must be a list of slug strings")
            else:
                for alias in cat_aliases:
                    a_s = str(alias).strip()
                    if not slug_re.match(a_s):
                        errors.append(f"Category '{cslug}' has invalid alias '{alias}'")
                    elif a_s == cslug:
                        warnings.append(f"Category '{cslug}' repeats its own slug in aliases")
                    elif a_s in seen_cat_aliases and seen_cat_aliases[a_s] != cslug:
                        errors.append(
                            f"Category '{cslug}' alias '{a_s}' duplicates alias already claimed by '{seen_cat_aliases[a_s]}'"
                        )
                    else:
                        seen_cat_aliases[a_s] = cslug
            for field in ("display_name", "short_name"):
                if not str(cat.get(field, "")).strip():
                    errors.append(f"Category '{cslug}' missing required '{field}'")
            i18n = cat.get("i18n", {})
            if not isinstance(i18n, dict):
                errors.append(f"Category '{cslug}' i18n must be a table")
            else:
                for loc in SUPPORTED_I18N_LOCALES:
                    loc_tbl = i18n.get(loc)
                    if not isinstance(loc_tbl, dict) or not str(loc_tbl.get("display_name", "")).strip():
                        warnings.append(f"Category '{cslug}' missing '{loc}' translation (will fall back to en-US)")
        for alias_slug in sorted(seen_cat_aliases):
            if alias_slug in seen_cats:
                errors.append(
                    f"Category alias '{alias_slug}' (for '{seen_cat_aliases[alias_slug]}') collides with an existing category slug"
                )
    else:
        valid_categories = set(FALLBACK_CATEGORIES)

    if not apps:
        errors.append("No applications found in catalog.")

    for idx, app in enumerate(apps):
        slug = str(app.get("slug", "")).strip()
        if not slug:
            errors.append(f"App #{idx + 1} is missing required 'slug'")
            continue
        if not slug_re.match(slug):
            errors.append(f"App '{slug}' has invalid slug format (expected lowercase alphanumeric & hyphens, length 2-64)")
        if slug in seen_slugs:
            errors.append(f"Duplicate app slug: '{slug}'")
        seen_slugs.add(slug)

        aliases = app.get("aliases", [])
        if aliases:
            if not isinstance(aliases, list):
                errors.append(f"App '{slug}' field 'aliases' must be a list of slug strings")
            else:
                for alias in aliases:
                    a_s = str(alias).strip()
                    if not slug_re.match(a_s):
                        errors.append(f"App '{slug}' has invalid alias '{alias}'")
                    elif a_s == slug:
                        warnings.append(f"App '{slug}' repeats its own slug in aliases")
                    elif a_s in seen_aliases and seen_aliases[a_s] != slug:
                        errors.append(f"App '{slug}' alias '{a_s}' conflicts with '{seen_aliases[a_s]}'")
                    else:
                        seen_aliases[a_s] = slug

        for req in ("name", "publisher", "summary", "license"):
            if not str(app.get(req, "")).strip():
                errors.append(f"App '{slug}' missing non-empty '{req}'")
        if len(str(app.get("summary", "")).strip()) < 12:
            errors.append(f"App '{slug}' summary is too short (minimum 12 characters for catalog quality)")

        norm_name = re.sub(r"[^a-z0-9]+", "", str(app.get("name", "")).strip().lower())
        if norm_name:
            prev_n = seen_names.get(norm_name)
            if prev_n and prev_n != slug:
                errors.append(f"App '{slug}' duplicates normalized name of '{prev_n}'")
            seen_names[norm_name] = slug

        homepage = str(app.get("homepage", "")).strip()
        if not _is_https_url(app.get("homepage")):
            errors.append(f"App '{slug}' missing valid https:// homepage URL")
        else:
            hp_norm = homepage.split("://", 1)[1].rstrip("/").lower().removeprefix("www.")
            prev_hp = seen_homepages.get(hp_norm)
            if prev_hp and prev_hp != slug:
                warnings.append(f"App '{slug}' shares homepage '{homepage}' with '{prev_hp}'")
            seen_homepages[hp_norm] = slug

        if "repository" in app and app.get("repository") is not None:
            if not _is_https_url(app.get("repository")):
                errors.append(f"App '{slug}' repository URL must use https://")

        media = app.get("media")
        if media is not None:
            if not isinstance(media, dict):
                errors.append(f"App '{slug}' field 'media' must be a table")
            else:
                icon = media.get("icon")
                if icon is not None and not _is_https_url(icon):
                    errors.append(f"App '{slug}' media.icon URL must use https://")
                screenshots = media.get("screenshots")
                if screenshots is not None:
                    if not isinstance(screenshots, list):
                        errors.append(f"App '{slug}' field 'media.screenshots' must be a list")
                    else:
                        for ss in screenshots:
                            if not _is_https_url(ss):
                                errors.append(f"App '{slug}' media.screenshots entry must use https://")

        if "popularity_score" in app and app.get("popularity_score") is not None:
            pop = app.get("popularity_score")
            if isinstance(pop, bool) or not isinstance(pop, int) or pop < 0:
                errors.append(f"App '{slug}' popularity_score must be a non-negative integer")

        cats = app.get("categories", [])
        if not isinstance(cats, list):
            errors.append(f"App '{slug}' field 'categories' must be a list")
            cats = []
        elif not cats:
            errors.append(f"App '{slug}' must belong to at least one category")
        for cat in cats:
            if cat not in valid_categories:
                errors.append(f"App '{slug}' has invalid category '{cat}'")

        tags = app.get("tags", [])
        if not isinstance(tags, list):
            errors.append(f"App '{slug}' field 'tags' must be a list")

        badges = app.get("badges", [])
        if not isinstance(badges, list):
            errors.append(f"App '{slug}' field 'badges' must be a list")
            badges = []
        for badge in badges:
            if badge not in VALID_BADGES:
                errors.append(f"App '{slug}' has invalid badge '{badge}'")
        if "no-admin" in badges and not app.get("no_admin_required", False):
            errors.append(f"App '{slug}' carries 'no-admin' badge while no_admin_required is false")

        sources = app.get("sources", {})
        if not isinstance(sources, dict):
            errors.append(f"App '{slug}' field 'sources' must be a table")
            sources = {}
        if not any(sources.get(k) for k in ("winget", "scoop", "choco", "github_repo")):
            errors.append(f"App '{slug}' has no package source (winget/scoop/choco/github_repo)")

        wg_id = sources.get("winget")
        if wg_id is not None:
            wg_s = str(wg_id).strip()
            if not wg_s or "." not in wg_s or any(ch.isspace() for ch in wg_s) or wg_s.startswith("-"):
                errors.append(f"App '{slug}' has malformed winget ID '{wg_id}'")
            else:
                prev = seen_winget_ids.get(wg_s.lower())
                if prev and prev != slug:
                    errors.append(f"App '{slug}' duplicates winget ID '{wg_s}' already claimed by '{prev}'")
                seen_winget_ids[wg_s.lower()] = slug

        gh_repo = sources.get("github_repo")
        if gh_repo is not None:
            gh_s = str(gh_repo).strip()
            if not gh_re.match(gh_s):
                errors.append(f"App '{slug}' has invalid github_repo '{gh_repo}' (expected clean owner/repo without '..' or '.' segments)")
            else:
                prev_gh = seen_github_repos.get(gh_s.lower())
                if prev_gh and prev_gh != slug:
                    errors.append(
                        f"App '{slug}' duplicates github_repo '{gh_s}' already claimed by '{prev_gh}'"
                    )
                seen_github_repos[gh_s.lower()] = slug

        for asset_field in ("github_setup_asset", "github_portable_asset", "github_arm64_asset"):
            asset_pat = sources.get(asset_field)
            if asset_pat is not None:
                pat_s = str(asset_pat).strip()
                if (
                    not pat_s
                    or len(pat_s) > 160
                    or any(ch.isspace() or ord(ch) < 32 for ch in pat_s)
                    or "/" in pat_s
                    or "\\" in pat_s
                    or ".." in pat_s
                    or pat_s.startswith("-")
                ):
                    errors.append(
                        f"App '{slug}' has invalid {asset_field} '{asset_pat}' (expected filename/pattern without spaces, slashes, '..', URLs, or leading '-')"
                    )
                elif not pat_s.lower().endswith(VALID_ASSET_EXTENSIONS):
                    errors.append(
                        f"App '{slug}' {asset_field} '{asset_pat}' must end with a valid Windows asset extension ({', '.join(VALID_ASSET_EXTENSIONS)})"
                    )

        scoop_id = sources.get("scoop")
        if scoop_id is not None:
            sc_s = str(scoop_id).strip()
            if (
                not sc_s
                or any(ch.isspace() for ch in sc_s)
                or sc_s.startswith("-")
                or sc_s.count("/") != 1
                or not sc_s.startswith(VALID_SCOOP_BUCKETS)
                or not sc_s.split("/", 1)[1]
            ):
                errors.append(
                    f"App '{slug}' has invalid scoop ID '{scoop_id}' (expected bucket/package with bucket in {', '.join(VALID_SCOOP_BUCKETS)})"
                )
            else:
                sc_short = sc_s.rsplit("/", 1)[-1].lower()
                prev = seen_scoop_ids.get(sc_short)
                if prev and prev != slug:
                    errors.append(
                        f"App '{slug}' duplicates scoop package '{sc_s}' already claimed by '{prev}'"
                    )
                seen_scoop_ids[sc_short] = slug

        choco_id = sources.get("choco")
        if choco_id is not None:
            ch_s = str(choco_id).strip()
            if not ch_s or any(ch.isspace() for ch in ch_s) or ch_s.startswith("-"):
                errors.append(f"App '{slug}' has invalid choco ID '{choco_id}'")
            else:
                prev = seen_choco_ids.get(ch_s.lower())
                if prev and prev != slug:
                    errors.append(
                        f"App '{slug}' duplicates chocolatey ID '{ch_s}' already claimed by '{prev}'"
                    )
                seen_choco_ids[ch_s.lower()] = slug

    for alias_slug in sorted(seen_aliases):
        if alias_slug in seen_slugs:
            errors.append(
                f"Alias '{alias_slug}' (for '{seen_aliases[alias_slug]}') collides with an existing app slug"
            )

    seen_packs: set[str] = set()
    for pack in packs:
        pslug = str(pack.get("slug", "")).strip()
        if not pslug:
            errors.append("Starter pack missing 'slug'")
            continue
        if pslug in seen_packs:
            errors.append(f"Duplicate starter pack slug: '{pslug}'")
        seen_packs.add(pslug)
        accent_hex = pack.get("accent_hex", "")
        if not isinstance(accent_hex, str) or not hex_color_re.match(accent_hex.strip()):
            errors.append(f"Starter pack '{pslug}' has invalid accent_hex '{accent_hex}' (expected #RRGGBB)")
        app_slugs = pack.get("app_slugs", [])
        if not isinstance(app_slugs, list):
            errors.append(f"Starter pack '{pslug}' field 'app_slugs' must be a list")
            app_slugs = []
        for app_slug in app_slugs:
            if app_slug not in seen_slugs:
                errors.append(f"Starter pack '{pslug}' references unknown app slug '{app_slug}'")
        i18n = pack.get("i18n", {})
        if not isinstance(i18n, dict):
            errors.append(f"Starter pack '{pslug}' i18n must be a table")
        else:
            for loc in SUPPORTED_I18N_LOCALES:
                loc_tbl = i18n.get(loc)
                if not isinstance(loc_tbl, dict) or not str(loc_tbl.get("name", "")).strip():
                    warnings.append(f"Starter pack '{pslug}' missing '{loc}' translation (will fall back to en-US)")

    seen_cols: set[str] = set()
    for idx, col in enumerate(collections):
        cid = str(col.get("id", "")).strip()
        if not cid or not slug_re.match(cid):
            errors.append(f"Discover collection #{idx + 1} has invalid or missing id '{cid}'")
            continue
        if cid in seen_cols:
            errors.append(f"Duplicate discover collection id '{cid}'")
        seen_cols.add(cid)
        if not str(col.get("title", "")).strip():
            errors.append(f"Discover collection '{cid}' missing required 'title'")
        priority_slugs = col.get("priority_slugs", [])
        if not isinstance(priority_slugs, list):
            errors.append(f"Discover collection '{cid}' field 'priority_slugs' must be a list")
            priority_slugs = []
        for app_slug in priority_slugs:
            if app_slug not in seen_slugs:
                errors.append(f"Discover collection '{cid}' references unknown app slug '{app_slug}'")
        category_slugs = col.get("category_slugs", [])
        if not isinstance(category_slugs, list):
            errors.append(f"Discover collection '{cid}' field 'category_slugs' must be a list")
            category_slugs = []
        for cat in category_slugs:
            if cat not in valid_categories:
                errors.append(f"Discover collection '{cid}' references unknown category '{cat}'")
        required_badges = col.get("required_badges", [])
        if not isinstance(required_badges, list):
            errors.append(f"Discover collection '{cid}' field 'required_badges' must be a list")
            required_badges = []
        for badge in required_badges:
            if badge not in VALID_BADGES:
                errors.append(f"Discover collection '{cid}' references invalid badge '{badge}'")
        i18n = col.get("i18n", {})
        if not isinstance(i18n, dict):
            errors.append(f"Discover collection '{cid}' i18n must be a table")
        else:
            for loc in SUPPORTED_I18N_LOCALES:
                loc_tbl = i18n.get(loc)
                if not isinstance(loc_tbl, dict) or not str(loc_tbl.get("title", "")).strip():
                    warnings.append(f"Discover collection '{cid}' missing '{loc}' translation (will fall back to en-US)")

    return errors, warnings


def build_sqlite(
    apps: list[dict],
    packs: list[dict],
    categories: list[dict],
    collections: list[dict],
    sqlite_path: Path,
    version: str,
    enrichment: dict[str, dict] | None = None,
) -> None:
    if sqlite_path.exists():
        sqlite_path.unlink()
    conn = sqlite3.connect(sqlite_path)
    try:
        conn.executescript(SCHEMA_SQL)
        with conn:
            for app in sorted(apps, key=lambda a: str(a.get("slug", ""))):
                sources = app.get("sources", {})
                media = app.get("media", {})
                tags = app.get("tags", [])
                winget_id = sources.get("winget")
                enriched = (enrichment or {}).get(winget_id, {}) if winget_id else {}
                eff_version = enriched.get("version") or app.get("version", "")
                eff_installer_type = app.get("installer_type", "") or enriched.get("installer_type", "")
                eff_updated_at = app.get("updated_at") or enriched.get("updated_at")
                conn.execute(
                    """
                    INSERT INTO apps (
                        slug, name, publisher, summary, description,
                        categories_json, tags_json, badges_json,
                        license, homepage, repository, version, size_mb, installer_type,
                        self_updating, no_admin_required,
                        winget_id, scoop_id, choco_id, github_repo,
                        github_setup_asset, github_portable_asset, github_arm64_asset, portable_available,
                        icon_path, screenshots_json, is_curated, popularity_score, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        app["slug"],
                        app["name"],
                        app["publisher"],
                        app["summary"],
                        app.get("description", ""),
                        json.dumps(app.get("categories", [])),
                        json.dumps(tags),
                        json.dumps(app.get("badges", [])),
                        app.get("license", ""),
                        app.get("homepage", ""),
                        app.get("repository"),
                        eff_version,
                        app.get("size_mb"),
                        eff_installer_type,
                        1 if app.get("self_updating", False) else 0,
                        1 if app.get("no_admin_required", False) else 0,
                        winget_id,
                        sources.get("scoop"),
                        sources.get("choco"),
                        sources.get("github_repo"),
                        sources.get("github_setup_asset"),
                        sources.get("github_portable_asset"),
                        sources.get("github_arm64_asset"),
                        1 if sources.get("portable_available", False) else 0,
                        media.get("icon"),
                        json.dumps(media.get("screenshots", [])),
                        1 if app.get("is_curated", True) else 0,
                        int(app.get("popularity_score", 0)),
                        eff_updated_at,
                    ),
                )
                conn.execute(
                    "INSERT INTO apps_fts (slug, name, publisher, summary, tags, winget_id) VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        app["slug"],
                        app["name"],
                        app["publisher"],
                        app["summary"],
                        " ".join(str(t) for t in tags),
                        winget_id or "",
                    ),
                )

            for pack in sorted(packs, key=lambda p: str(p.get("slug", ""))):
                conn.execute(
                    "INSERT INTO starter_packs (slug, name, tagline, description, app_slugs_json, accent_hex) VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        pack["slug"],
                        pack["name"],
                        pack["tagline"],
                        pack["description"],
                        json.dumps(pack.get("app_slugs", [])),
                        pack["accent_hex"],
                    ),
                )

            conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('catalog_version', ?)", (version,))
            conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('taxonomy_schema_version', '1')")
            if categories:
                normalized_cats = [
                    {
                        "slug": cat["slug"],
                        "aliases": cat.get("aliases", []),
                        "icon": cat.get("icon", "folder"),
                        "order": int(cat.get("order", (idx + 1) * 10)),
                        "quick_discover": bool(cat.get("quick_discover", False)),
                        "display_name": cat["display_name"],
                        "short_name": cat["short_name"],
                        "description": cat.get("description", ""),
                        "i18n": cat.get("i18n", {}),
                    }
                    for idx, cat in enumerate(sorted(categories, key=lambda c: int(c.get("order", 999))))
                ]
                conn.execute(
                    "INSERT OR REPLACE INTO meta (key, value) VALUES ('categories_json', ?)",
                    (json.dumps(normalized_cats, ensure_ascii=False),),
                )
            if collections:
                normalized_cols = [
                    {
                        "id": col["id"],
                        "order": int(col.get("order", (idx + 1) * 10)),
                        "max_items": int(col.get("max_items", 6)),
                        "icon": col.get("icon", "sparkles"),
                        "title": col["title"],
                        "subtitle": col.get("subtitle", ""),
                        "priority_slugs": col.get("priority_slugs", []),
                        "category_slugs": col.get("category_slugs", []),
                        "required_badges": col.get("required_badges", []),
                        "backfill_from_curated": bool(col.get("backfill_from_curated", True)),
                        "i18n": col.get("i18n", {}),
                    }
                    for idx, col in enumerate(sorted(collections, key=lambda c: int(c.get("order", 999))))
                ]
                conn.execute(
                    "INSERT OR REPLACE INTO meta (key, value) VALUES ('discover_collections_json', ?)",
                    (json.dumps(normalized_cols, ensure_ascii=False),),
                )
            packs_i18n = {
                pack["slug"]: pack["i18n"]
                for pack in packs
                if isinstance(pack.get("i18n"), dict) and pack["i18n"]
            }
            if packs_i18n:
                conn.execute(
                    "INSERT OR REPLACE INTO meta (key, value) VALUES ('starter_packs_i18n_json', ?)",
                    (json.dumps(packs_i18n, ensure_ascii=False),),
                )
        conn.execute("PRAGMA journal_mode = DELETE")
        conn.execute("VACUUM")
    finally:
        conn.close()


def compress_zstd(src: Path, dst: Path) -> None:
    zstd_bin = shutil.which("zstd")
    if zstd_bin:
        subprocess.run([zstd_bin, "-f", "-19", str(src), "-o", str(dst)], check=True)
        return
    try:
        import zstandard as zstd  # type: ignore
    except ImportError as exc:
        raise RuntimeError("Neither `zstd` CLI nor Python `zstandard` package is installed.") from exc
    cctx = zstd.ZstdCompressor(level=19)
    dst.write_bytes(cctx.compress(src.read_bytes()))


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate & package Altair external catalog")
    parser.add_argument("--catalog-dir", default="catalog")
    parser.add_argument("--out-dir", default="dist")
    parser.add_argument("--version", default=dt.datetime.now(dt.timezone.utc).strftime("%Y.%m.%d"))
    parser.add_argument(
        "--catalog-url",
        default="https://github.com/dcryptoniun/altair-catalog/releases/latest/download/catalog.sqlite.zst",
    )
    parser.add_argument("--enrichment", default="", help="Optional winget_enrichment.json path")
    parser.add_argument("--check", action="store_true", help="Validate TOML schemas and build test SQLite without zstd")
    args = parser.parse_args()

    apps, packs, categories, collections = load_catalog(Path(args.catalog_dir))
    errors, warnings = validate_catalog(apps, packs, categories, collections)
    for warn in warnings:
        print(f"WARNING: {warn}", file=sys.stderr)
    if errors:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 1

    enrichment = load_enrichment(args.enrichment)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    sqlite_path = out_dir / "catalog.sqlite"
    build_sqlite(apps, packs, categories, collections, sqlite_path, args.version, enrichment=enrichment)

    if args.check:
        print(
            f"OK: Validated {len(apps)} apps, {len(packs)} starter packs, "
            f"{len(categories)} categories, and {len(collections)} discover collections."
        )
        return 0

    zst_path = out_dir / "catalog.sqlite.zst"
    compress_zstd(sqlite_path, zst_path)
    sha256 = hashlib.sha256(zst_path.read_bytes()).hexdigest()

    manifest = {
        "schema_version": 2,
        "min_altair_version": "0.5.1",
        "version": args.version,
        "sha256": sha256,
        "catalog_url": args.catalog_url,
        "app_count": len(apps),
        "category_count": len(categories),
        "pack_count": len(packs),
        "generated_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
    }
    commit_sha = os.environ.get("GITHUB_SHA", "").strip()
    if commit_sha:
        manifest["commit_sha"] = commit_sha
    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    sqlite_path.unlink(missing_ok=True)
    print(f"Built {zst_path} ({zst_path.stat().st_size} bytes, sha256={sha256[:12]}...) for {len(apps)} apps.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
