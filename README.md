# Altair App Store — External Community Catalog

[![Validate Catalog PR](https://github.com/dcryptoniun/altair-catalog/actions/workflows/validate-pr.yml/badge.svg)](https://github.com/dcryptoniun/altair-catalog/actions/workflows/validate-pr.yml)
[![Nightly Catalog Build & Publish](https://github.com/dcryptoniun/altair-catalog/actions/workflows/nightly-catalog.yml/badge.svg)](https://github.com/dcryptoniun/altair-catalog/actions/workflows/nightly-catalog.yml)

Community-curated application manifests (**269+ verified Windows apps**), Starter Packs, and nightly SHA-256 verified SQLite FTS5 feeds (`catalog.sqlite.zst` + `manifest.json`) for [**Altair App Store**](https://github.com/dcryptoniun/AltairAppStore).

## How Altair Consumes This Catalog

- **Endpoints (HTTPS-only):**
  - **Manifest:** `https://github.com/dcryptoniun/altair-catalog/releases/latest/download/manifest.json`
  - **Database:** `https://github.com/dcryptoniun/altair-catalog/releases/latest/download/catalog.sqlite.zst`
- **Schedule & Manual Sync:**
  - `.github/workflows/nightly-catalog.yml` runs a Windows `winget show` metadata enrichment pass (`scripts/enrich_winget.py`), validates all manifests, rebuilds SQLite + FTS5, compresses `.zst`, computes a 64-char SHA-256 checksum into `manifest.json`, and publishes a rolling nightly release.
  - Altair App Store (`v0.5.0+`) auto-syncs at startup (`auto_sync_remote_catalog`) or on demand via **Settings → Packages & Dependencies → Sync Catalog Now** or headless CLI:
    ```powershell
    altair.exe sync
    altair.exe sync --url https://github.com/dcryptoniun/altair-catalog/releases/latest/download/manifest.json
    ```
- **Security & Integrity (v0.5.1+):** Altair enforces `https://` feed URLs, bounded download & zstd decompression limits, mandatory SHA-256 verification against `manifest.json`, read-only SQLite `PRAGMA integrity_check`, schema validation, and automatic `.bak` rollback on swap failure.

## Repository Structure

- `catalog/categories.toml` — Externalized category definitions, aliases, Lucide icons, and multi-locale translations (`meta.categories_json`)
- `catalog/discover_collections.toml` — Discover storefront editorial collection rules & multi-locale metadata (`meta.discover_collections_json`)
- `catalog/curated.toml` — Core bundled curated Windows applications
- `catalog/apps/*.toml` — Categorized & individual community app manifests (**recommended 1-PR path** with zero merge conflicts)
- `catalog/starter_packs.toml` — Curated Starter Packs referencing validated app slugs + multi-locale `i18n` (`meta.starter_packs_i18n_json`)
- `scripts/enrich_winget.py` — Live `winget show` version, installer type, and SHA-256 enrichment generator
- `scripts/build_catalog.py` — Strict TOML schema validator, FTS5 SQLite builder, `.zst` compressor, and `manifest.json` generator

## Local Validation

```bash
python3 scripts/build_catalog.py --check
```
