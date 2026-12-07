# Altair App Store — External Community Catalog

[![Validate Catalog PR](https://github.com/dcryptoniun/altair-catalog/actions/workflows/validate-pr.yml/badge.svg)](https://github.com/dcryptoniun/altair-catalog/actions/workflows/validate-pr.yml)
[![Nightly Catalog Build & Publish](https://github.com/dcryptoniun/altair-catalog/actions/workflows/nightly-catalog.yml/badge.svg)](https://github.com/dcryptoniun/altair-catalog/actions/workflows/nightly-catalog.yml)

Community-curated application manifests, Starter Packs, and nightly SHA-256 verified SQLite FTS5 feeds (`catalog.sqlite.zst` + `manifest.json`) for [**Altair App Store**](https://github.com/dcryptoniun/AltairAppStore).

## Feed Endpoints

Altair App Store checks the following default feed automatically (and via **Settings → Packages & Dependencies → Sync Catalog Now**):

- **Manifest:** `https://github.com/dcryptoniun/altair-catalog/releases/latest/download/manifest.json`
- **Database:** `https://github.com/dcryptoniun/altair-catalog/releases/latest/download/catalog.sqlite.zst`

## Structure

- `catalog/curated.toml` — Core curated Windows applications
- `catalog/apps/*.toml` — Individual community app manifests (recommended for **1-PR App Submissions** to avoid merge conflicts)
- `catalog/starter_packs.toml` — Curated Starter Packs referencing validated app slugs
- `scripts/build_catalog.py` — Schema validator and SQLite + FTS5 `.zst` + `manifest.json` packager

## Local Validation

```bash
python3 scripts/build_catalog.py --check
```
