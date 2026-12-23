#!/usr/bin/env python3
"""Enriches Altair catalog manifests using live `winget show` metadata and SHA-256 hashes."""

from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import json
import shutil
import subprocess
import tomllib
from pathlib import Path


def collect_winget_ids(catalog_dir: Path) -> list[str]:
    apps: list[dict] = []
    curated = catalog_dir / "curated.toml"
    if curated.is_file():
        apps.extend(tomllib.loads(curated.read_text(encoding="utf-8")).get("apps", []))
    apps_dir = catalog_dir / "apps"
    if apps_dir.is_dir():
        for file in sorted(apps_dir.glob("*.toml")):
            data = tomllib.loads(file.read_text(encoding="utf-8"))
            if "apps" in data:
                apps.extend(data["apps"])
            elif "slug" in data:
                apps.append(data)

    seen: set[str] = set()
    ids: list[str] = []
    for app in apps:
        wid = str((app.get("sources") or {}).get("winget") or "").strip()
        wid_key = wid.lower()
        if wid and wid_key not in seen:
            seen.add(wid_key)
            ids.append(wid)
    return ids


KNOWN_TOP_SECTIONS = {
    "Version",
    "Publisher",
    "Publisher Url",
    "Publisher Support Url",
    "Author",
    "Moniker",
    "Description",
    "Homepage",
    "License",
    "License Url",
    "Privacy Url",
    "Copyright",
    "Copyright Url",
    "Release Notes",
    "Release Notes Url",
    "Purchase Url",
    "Installation Notes",
    "Documentations",
    "Tags",
    "Agreements",
    "Installer",
}

FREE_TEXT_SECTIONS = {
    "Description",
    "Release Notes",
    "Installation Notes",
    "Agreements",
}


def parse_winget_show_output(stdout: str) -> dict[str, str]:
    """Parse top-level Version and direct Installer metadata without block bleed."""
    entry: dict[str, str] = {}
    current_section: str | None = None
    installer_indent: int | None = None

    for line in stdout.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        indent = len(line) - len(line.lstrip(" \t"))
        if indent == 0:
            if ":" not in line:
                continue
            k, v = line.split(":", 1)
            k_clean = k.strip()
            v_clean = v.strip()
            if current_section in FREE_TEXT_SECTIONS and k_clean not in KNOWN_TOP_SECTIONS:
                continue
            if k_clean == "Installer" and v_clean:
                continue
            if k_clean == "Version" and current_section in FREE_TEXT_SECTIONS:
                continue
            current_section = k_clean
            installer_indent = None
            if k_clean == "Version" and v_clean and "version" not in entry:
                entry["version"] = v_clean
        else:
            if current_section != "Installer":
                continue
            if installer_indent is None:
                installer_indent = indent
            if indent != installer_indent or ":" not in stripped:
                continue
            k, v = stripped.split(":", 1)
            k_clean = k.strip()
            v_clean = v.strip()
            if not v_clean:
                continue
            if k_clean == "Installer Type" and "installer_type" not in entry:
                entry["installer_type"] = v_clean
            elif k_clean == "Installer Url" and "installer_url" not in entry:
                entry["installer_url"] = v_clean
            elif k_clean == "Installer SHA256" and "installer_sha256" not in entry:
                entry["installer_sha256"] = v_clean

    return entry


def query_winget_show(winget_bin: str, package_id: str) -> tuple[str, dict[str, str] | None]:
    try:
        proc = subprocess.run(
            [winget_bin, "show", "--id", package_id, "--exact", "--accept-source-agreements"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        return package_id, None

    if proc.returncode != 0:
        return package_id, None

    entry = parse_winget_show_output(proc.stdout)
    if entry:
        entry["updated_at"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    return package_id, entry or None


def main() -> int:
    parser = argparse.ArgumentParser(description="Enrich Altair catalog using winget show")
    parser.add_argument("--catalog-dir", default="catalog")
    parser.add_argument("--out", default="dist/winget_enrichment.json")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--limit", type=int, default=0, help="Optional cap on number of IDs queried (0 = all)")
    parser.add_argument("--strict", action="store_true", help="Exit non-zero if winget CLI is unavailable")
    args = parser.parse_args()

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    winget_bin = shutil.which("winget")
    ids = collect_winget_ids(Path(args.catalog_dir))
    if args.limit > 0:
        ids = ids[: args.limit]

    packages: dict[str, dict[str, str]] = {}
    if not winget_bin:
        msg = "winget CLI not found on PATH; writing empty enrichment payload."
        if args.strict:
            raise SystemExit(msg)
        print(msg)
    else:
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
            for wid, meta in pool.map(lambda pkg: query_winget_show(winget_bin, pkg), ids):
                if meta:
                    packages[wid] = meta

    payload = {
        "generated_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        "queried_count": len(ids),
        "enriched_count": len(packages),
        "packages": packages,
    }
    out_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {out_path} ({len(packages)}/{len(ids)} enriched packages).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
