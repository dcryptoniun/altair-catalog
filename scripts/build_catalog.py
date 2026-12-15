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

VALID_CATEGORIES = {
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

VALID_BADGES = {
    "foss",
    "portable",
    "verified",
    "no-telemetry",
    "self-updating",
    "no-admin",
}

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


def load_catalog(catalog_dir: Path) -> tuple[list[dict], list[dict]]:
    curated_path = catalog_dir / "curated.toml"
    packs_path = catalog_dir / "starter_packs.toml"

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

    return apps, packs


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
    except Exception:
        return {}


def validate_catalog(apps: list[dict], packs: list[dict]) -> list[str]:
    errors: list[str] = []
    seen_slugs: set[str] = set()
    seen_winget_ids: dict[str, str] = {}
    slug_re = re.compile(r"^[a-z0-9][a-z0-9-]{1,63}$")
    gh_re = re.compile(r"^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$")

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

        for req in ("name", "publisher", "summary"):
            if not str(app.get(req, "")).strip():
                errors.append(f"App '{slug}' missing non-empty '{req}'")
        if len(str(app.get("summary", "")).strip()) < 12:
            errors.append(f"App '{slug}' summary is too short (minimum 12 characters for catalog quality)")

        homepage = str(app.get("homepage", "")).strip()
        if not (homepage.startswith("https://") or homepage.startswith("http://")):
            errors.append(f"App '{slug}' missing valid http(s):// homepage URL")

        cats = app.get("categories", [])
        if not cats:
            errors.append(f"App '{slug}' must belong to at least one category")
        for cat in cats:
            if cat not in VALID_CATEGORIES:
                errors.append(f"App '{slug}' has invalid category '{cat}'")

        badges = app.get("badges", [])
        for badge in badges:
            if badge not in VALID_BADGES:
                errors.append(f"App '{slug}' has invalid badge '{badge}'")
        if "no-admin" in badges and not app.get("no_admin_required", False):
            errors.append(f"App '{slug}' carries 'no-admin' badge while no_admin_required is false")

        sources = app.get("sources", {})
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
                errors.append(f"App '{slug}' has invalid github_repo '{gh_repo}' (expected clean owner/repo)")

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
                    or pat_s.startswith("-")
                ):
                    errors.append(
                        f"App '{slug}' has invalid {asset_field} '{asset_pat}' (expected filename/pattern without spaces, slashes, URLs, or leading '-')"
                    )

        scoop_id = sources.get("scoop")
        if scoop_id is not None:
            sc_s = str(scoop_id).strip()
            if not sc_s or any(ch.isspace() for ch in sc_s) or sc_s.startswith("-"):
                errors.append(f"App '{slug}' has invalid scoop ID '{scoop_id}'")

    seen_packs: set[str] = set()
    for pack in packs:
        pslug = str(pack.get("slug", "")).strip()
        if not pslug:
            errors.append("Starter pack missing 'slug'")
            continue
        if pslug in seen_packs:
            errors.append(f"Duplicate starter pack slug: '{pslug}'")
        seen_packs.add(pslug)
        for app_slug in pack.get("app_slugs", []):
            if app_slug not in seen_slugs:
                errors.append(f"Starter pack '{pslug}' references unknown app slug '{app_slug}'")

    return errors


def build_sqlite(
    apps: list[dict],
    packs: list[dict],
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
            for app in apps:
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

            for pack in packs:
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

    apps, packs = load_catalog(Path(args.catalog_dir))
    errors = validate_catalog(apps, packs)
    if errors:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 1

    enrichment = load_enrichment(args.enrichment)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    sqlite_path = out_dir / "catalog.sqlite"
    build_sqlite(apps, packs, sqlite_path, args.version, enrichment=enrichment)

    if args.check:
        print(f"OK: Validated {len(apps)} apps and {len(packs)} starter packs.")
        return 0

    zst_path = out_dir / "catalog.sqlite.zst"
    compress_zstd(sqlite_path, zst_path)
    sha256 = hashlib.sha256(zst_path.read_bytes()).hexdigest()

    manifest = {
        "version": args.version,
        "sha256": sha256,
        "catalog_url": args.catalog_url,
        "app_count": len(apps),
        "generated_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
    }
    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    sqlite_path.unlink(missing_ok=True)
    print(f"Built {zst_path} ({zst_path.stat().st_size} bytes, sha256={sha256[:12]}...) for {len(apps)} apps.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
