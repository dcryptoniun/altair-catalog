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
        if wid and wid not in seen:
            seen.add(wid)
            ids.append(wid)
    return ids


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

    raw: dict[str, str] = {}
    for line in proc.stdout.splitlines():
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        k_clean = k.strip()
        v_clean = v.strip()
        if k_clean and v_clean:
            raw[k_clean] = v_clean

    entry: dict[str, str] = {}
    if raw.get("Version"):
        entry["version"] = raw["Version"]
    if raw.get("Installer Type"):
        entry["installer_type"] = raw["Installer Type"]
    if raw.get("Installer Url"):
        entry["installer_url"] = raw["Installer Url"]
    if raw.get("Installer SHA256"):
        entry["installer_sha256"] = raw["Installer SHA256"]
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
