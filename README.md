# Altair App Store — External Community Catalog

[![Validate Catalog PR](https://github.com/dcryptoniun/altair-catalog/actions/workflows/validate-pr.yml/badge.svg)](https://github.com/dcryptoniun/altair-catalog/actions/workflows/validate-pr.yml)
[![Nightly Catalog Build & Publish](https://github.com/dcryptoniun/altair-catalog/actions/workflows/nightly-catalog.yml/badge.svg)](https://github.com/dcryptoniun/altair-catalog/actions/workflows/nightly-catalog.yml)

Community-curated application manifests (**1,024 verified Windows apps**), Starter Packs, and nightly SHA-256 verified SQLite FTS5 feeds (`catalog.sqlite.zst` + `manifest.json`) for [**Altair App Store**](https://github.com/dcryptoniun/AltairAppStore).

## How Altair Consumes This Catalog

- **Endpoints (HTTPS-only):**
  - **Manifest:** `https://github.com/dcryptoniun/altair-catalog/releases/latest/download/manifest.json`
  - **Database:** `https://github.com/dcryptoniun/altair-catalog/releases/latest/download/catalog.sqlite.zst`
- **Schedule & Manual Sync:**
  - `.github/workflows/nightly-catalog.yml` runs a Windows `winget show` metadata enrichment pass (`scripts/enrich_winget.py`), validates all manifests, rebuilds SQLite + FTS5, compresses `.zst`, computes a 64-char SHA-256 checksum into `manifest.json`, and publishes a rolling nightly release.
  - Altair App Store (`v0.5.0+`) auto-syncs at startup (`auto_sync_remote_catalog`) or on demand via **Settings → Packages & Hooks → Sync Catalog Now** or headless CLI:
    ```powershell
    altair sync
    altair sync --url https://github.com/dcryptoniun/altair-catalog/releases/latest/download/manifest.json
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

## Local Validation & Fast Duplicate Lookup

Check whether an app already exists in milliseconds (matches slugs, aliases, WinGet IDs, Scoop/Choco IDs, GitHub `owner/repo`, normalized names, and homepages) using the gitignored local index (`.cache/catalog_index.json`):

```bash
python3 scripts/catalog_index.py build
python3 scripts/catalog_index.py check builtbybel/Bloatynosy ShareX.ShareX "Obsidian"
python3 scripts/catalog_index.py stats
```

Run the full CI test suite and catalog validator (hard-fails on duplicate `slug`, `alias`, `winget`, `scoop`, `choco`, `github_repo`, or normalized `name`):

```bash
python3 scripts/build_catalog.py --check
python3 -m unittest discover -s tests
```

## Developer Badges (Listed on Altair / Install with Altair)

Once your app is merged into this catalog, embed an official badge in your README, website, or docs using the interactive generator at **[altair.gerstudio.com/docs#badges](https://altair.gerstudio.com/docs#badges)** (Markdown, HTML, reStructuredText, AsciiDoc, and BBCode). Linking with `?launch=1` opens your app directly in Altair (`altair://app/<slug>` on v0.6.3+) and falls back cleanly to the app's web page if Altair isn't installed.

<p>
  <a href="https://altair.gerstudio.com/docs#badges"><img src="https://altair.gerstudio.com/badges/listed-sky.svg" alt="Listed on Altair (sky)" height="20" /></a>
  <a href="https://altair.gerstudio.com/docs#badges"><img src="https://altair.gerstudio.com/badges/listed-indigo.svg" alt="Listed on Altair (indigo)" height="20" /></a>
  <a href="https://altair.gerstudio.com/docs#badges"><img src="https://altair.gerstudio.com/badges/listed-emerald.svg" alt="Listed on Altair (emerald)" height="20" /></a>
  <a href="https://altair.gerstudio.com/docs#badges"><img src="https://altair.gerstudio.com/badges/listed-slate.svg" alt="Listed on Altair (slate)" height="20" /></a>
  <a href="https://altair.gerstudio.com/docs#badges"><img src="https://altair.gerstudio.com/badges/listed-violet.svg" alt="Listed on Altair (violet)" height="20" /></a>
  <a href="https://altair.gerstudio.com/docs#badges"><img src="https://altair.gerstudio.com/badges/listed-amber.svg" alt="Listed on Altair (amber)" height="20" /></a>
  <a href="https://altair.gerstudio.com/docs#badges"><img src="https://altair.gerstudio.com/badges/listed-rose.svg" alt="Listed on Altair (rose)" height="20" /></a>
</p>
<p>
  <a href="https://altair.gerstudio.com/docs#badges"><img src="https://altair.gerstudio.com/badges/install-sky.svg" alt="Install with Altair (sky)" height="20" /></a>
  <a href="https://altair.gerstudio.com/docs#badges"><img src="https://altair.gerstudio.com/badges/install-indigo.svg" alt="Install with Altair (indigo)" height="20" /></a>
  <a href="https://altair.gerstudio.com/docs#badges"><img src="https://altair.gerstudio.com/badges/install-emerald.svg" alt="Install with Altair (emerald)" height="20" /></a>
  <a href="https://altair.gerstudio.com/docs#badges"><img src="https://altair.gerstudio.com/badges/install-slate.svg" alt="Install with Altair (slate)" height="20" /></a>
  <a href="https://altair.gerstudio.com/docs#badges"><img src="https://altair.gerstudio.com/badges/install-violet.svg" alt="Install with Altair (violet)" height="20" /></a>
  <a href="https://altair.gerstudio.com/docs#badges"><img src="https://altair.gerstudio.com/badges/install-amber.svg" alt="Install with Altair (amber)" height="20" /></a>
  <a href="https://altair.gerstudio.com/docs#badges"><img src="https://altair.gerstudio.com/badges/install-rose.svg" alt="Install with Altair (rose)" height="20" /></a>
</p>

```markdown
<!-- Listed on Altair (default sky blue) -->
[![Listed on Altair](https://altair.gerstudio.com/badge.svg)](https://altair.gerstudio.com/apps/<slug>?launch=1)

<!-- Install with Altair (color options: sky | indigo | emerald | slate | violet | amber | rose) -->
[![Install with Altair](https://altair.gerstudio.com/badges/install-emerald.svg)](https://altair.gerstudio.com/apps/<slug>?launch=1)
```

Available static SVG URLs:
- `https://altair.gerstudio.com/badge.svg` (default `listed on | Altair`, sky blue, `102×20`)
- `https://altair.gerstudio.com/badges/listed-<color>.svg` (`102×20`)
- `https://altair.gerstudio.com/badges/install-<color>.svg` (`114×20`)

Colors: `sky` (`#0284c7`) · `indigo` (`#4f46e5`) · `emerald` (`#059669`) · `slate` (`#334155`) · `violet` (`#7c3aed`) · `amber` (`#b45309`) · `rose` (`#e11d48`).

Not listed yet? [Submit a 1-PR manifest](CONTRIBUTING.md) or [suggest an app via GitHub Issues](https://github.com/dcryptoniun/altair-catalog/issues/new/choose).
