# Altair App Store — External Community Catalog

[![Validate Catalog PR](https://github.com/dcryptoniun/altair-catalog/actions/workflows/validate-pr.yml/badge.svg)](https://github.com/dcryptoniun/altair-catalog/actions/workflows/validate-pr.yml)
[![Nightly Catalog Build & Publish](https://github.com/dcryptoniun/altair-catalog/actions/workflows/nightly-catalog.yml/badge.svg)](https://github.com/dcryptoniun/altair-catalog/actions/workflows/nightly-catalog.yml)
[![Verified Apps](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fgithub.com%2Fdcryptoniun%2Faltair-catalog%2Freleases%2Flatest%2Fdownload%2Fmanifest.json&query=%24.app_count&label=verified%20apps&color=0284c7)](https://altair.gerstudio.com/catalog)
[![Categories](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fgithub.com%2Fdcryptoniun%2Faltair-catalog%2Freleases%2Flatest%2Fdownload%2Fmanifest.json&query=%24.category_count&label=categories&color=4f46e5)](https://altair.gerstudio.com/catalog)
[![Starter Packs](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fgithub.com%2Fdcryptoniun%2Faltair-catalog%2Freleases%2Flatest%2Fdownload%2Fmanifest.json&query=%24.pack_count&label=starter%20packs&color=059669)](https://altair.gerstudio.com/catalog)

Community-curated application manifests (verified Windows apps — live counts above), Starter Packs, and nightly SHA-256 verified SQLite FTS5 feeds (`catalog.sqlite.zst` + `manifest.json`) for [**Altair App Store**](https://github.com/dcryptoniun/AltairAppStore).

## How Altair Consumes This Catalog

- **Endpoints (HTTPS-only):**
  - **Manifest:** `https://github.com/dcryptoniun/altair-catalog/releases/latest/download/manifest.json`
  - **Database:** `https://github.com/dcryptoniun/altair-catalog/releases/latest/download/catalog.sqlite.zst`
- **Client Sync (Altair App Store `v0.5.0+`):** Auto-syncs at startup (`auto_sync_remote_catalog`) or on demand via **Settings → Packages & Hooks → Sync Catalog Now** or headless CLI:
  ```powershell
  altair sync
  altair sync --url https://github.com/dcryptoniun/altair-catalog/releases/latest/download/manifest.json
  ```
- **Security & Integrity (v0.5.1+):** Altair enforces `https://` feed URLs, bounded download & zstd decompression limits, mandatory SHA-256 verification against `manifest.json`, read-only SQLite `PRAGMA integrity_check`, schema validation, and automatic `.bak` rollback on swap failure.

## Catalog Refresh & Build Timing

The rolling release feed (`catalog.sqlite.zst` + `manifest.json`) is built and published by [`.github/workflows/nightly-catalog.yml`](.github/workflows/nightly-catalog.yml):

| Trigger | Timing / Behavior |
| :--- | :--- |
| **Scheduled nightly build** | `cron: "0 2 * * *"` — **02:00 UTC daily** (**07:30 IST**). Note that GitHub Actions may queue `schedule` runs during peak load (recent runs have fired around **08:06–09:18 UTC** / **13:36–14:48 IST**). |
| **App manifest PR merges (`catalog/**`)** | **Batched — does not trigger an immediate rebuild.** Newly merged apps go live on the next scheduled nightly build (or sooner via manual dispatch below). |
| **Pipeline changes (`scripts/**`, workflow file)** | Triggers an immediate rebuild on push to `main`. |
| **Manual trigger (`workflow_dispatch`)** | Maintainers can publish immediately from **Actions → Nightly Catalog Build & Publish → Run workflow**. |

- **Typical build duration:** **~5–7 minutes** end-to-end (Windows `winget show` metadata enrichment via `scripts/enrich_winget.py` → Ubuntu schema validation, unit tests, SQLite + FTS5 build, `.zst` compression, SHA-256 `manifest.json`, and GitHub Release publish as `catalog-YYYY.MM.DD-<run>`).
- **Concurrency:** Runs are queued sequentially (`group: nightly-catalog`, `cancel-in-progress: false`) so publishes never cancel or overwrite one another mid-flight.
- **When merged apps appear everywhere:** Once a nightly (or manual) release publishes, the live README count badges, `releases/latest/download/*` endpoints, and **Altair App Store** (`altair sync` / next startup) all pick up the new apps. The workflow also sends a `catalog_updated` repository dispatch to rebuild [`dcryptoniun/altair-website`](https://github.com/dcryptoniun/altair-website) automatically (when `WEBSITE_DISPATCH_TOKEN` is configured).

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

<p>
  <a href="https://altair.gerstudio.com/docs#badges"><img src="https://altair.gerstudio.com/badges/install-sky-md.svg" alt="Install with Altair (medium, sky)" height="36" /></a>
  <a href="https://altair.gerstudio.com/docs#badges"><img src="https://altair.gerstudio.com/badges/install-indigo-md.svg" alt="Install with Altair (medium, indigo)" height="36" /></a>
  <a href="https://altair.gerstudio.com/docs#badges"><img src="https://altair.gerstudio.com/badges/install-emerald-md.svg" alt="Install with Altair (medium, emerald)" height="36" /></a>
</p>
<p>
  <a href="https://altair.gerstudio.com/docs#badges"><img src="https://altair.gerstudio.com/badges/listed-sky-lg.svg" alt="Listed on Altair App Store (large, sky)" height="54" /></a>
  <a href="https://altair.gerstudio.com/docs#badges"><img src="https://altair.gerstudio.com/badges/install-indigo-lg.svg" alt="Install with Altair App Store (large, indigo)" height="54" /></a>
</p>

```markdown
<!-- Large button badge (54px) -->
[![Install with Altair](https://altair.gerstudio.com/badges/install-indigo-lg.svg)](https://altair.gerstudio.com/apps/<slug>?launch=1)

<!-- Medium button badge (36px) -->
[![Listed on Altair](https://altair.gerstudio.com/badges/listed-sky-md.svg)](https://altair.gerstudio.com/apps/<slug>?launch=1)

<!-- Listed on Altair (default sky blue, compact 20px) -->
[![Listed on Altair](https://altair.gerstudio.com/badge.svg)](https://altair.gerstudio.com/apps/<slug>?launch=1)

<!-- Install with Altair (color options: sky | indigo | emerald | slate | violet | amber | rose) -->
[![Install with Altair](https://altair.gerstudio.com/badges/install-emerald.svg)](https://altair.gerstudio.com/apps/<slug>?launch=1)
```

Available static SVG URLs:
- `https://altair.gerstudio.com/badge.svg` (default `listed on | Altair`, sky blue, `102×20`)
- `https://altair.gerstudio.com/badges/listed-<color>.svg` (`102×20`) / `install-<color>.svg` (`114×20`)
- `https://altair.gerstudio.com/badges/listed-<color>-md.svg` (`152×36`) / `install-<color>-md.svg` (`164×36`)
- `https://altair.gerstudio.com/badges/listed-<color>-lg.svg` (`220×54`) / `install-<color>-lg.svg` (`236×54`)

Colors: `sky` (`#0284c7`) · `indigo` (`#4f46e5`) · `emerald` (`#059669`) · `slate` (`#334155`) · `violet` (`#7c3aed`) · `amber` (`#b45309`) · `rose` (`#e11d48`).

Not listed yet? [Submit a 1-PR manifest](CONTRIBUTING.md) or [suggest an app via GitHub Issues](https://github.com/dcryptoniun/altair-catalog/issues/new/choose).
