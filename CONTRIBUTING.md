# Contributing to Altair Catalog

Thank you for helping grow Altair App Store's curated Windows catalog! Every merged submission flows out automatically in the nightly catalog release without waiting for an Altair binary release.

## 1-PR App Submission (Recommended)

Add a single file under `catalog/apps/<slug>.toml` (lowercase kebab-case filename matching `slug`, e.g. `catalog/apps/sharex.toml`):

```toml
[[apps]]
slug = "sharex"
name = "ShareX"
publisher = "ShareX Team"
summary = "Open-source screen capture, file sharing, and productivity tool."
description = "Optional multi-sentence summary displayed on the App Detail page."
categories = ["utilities", "design"]
tags = ["screenshot", "recorder", "foss"]
badges = ["foss", "portable", "verified", "no-telemetry"]
license = "GPL-3.0"
homepage = "https://getsharex.com/"
repository = "https://github.com/ShareX/ShareX"
popularity_score = 88

[apps.sources]
winget = "ShareX.ShareX"
scoop = "extras/sharex"
# Optional:
# choco = "sharex"
# github_repo = "ShareX/ShareX"
# github_setup_asset = "ShareX-{version}-setup.exe"
# github_portable_asset = "ShareX-*-portable.zip"
# github_arm64_asset = "ShareX-*-arm64.exe"
portable_available = true
```

## Schema Rules & Verification Guidelines

- **`slug`:** Globally unique, lowercase `a-z`, `0-9`, and `-`.
- **Identifiers (`winget`, `scoop`, `choco`):** Must match the upstream WinGet (`winget show <Id>`), Scoop bucket/package, or Chocolatey package ID cleanly without spaces or leading `-` / `/`.
- **GitHub Asset Hints (`github_setup_asset`, `github_portable_asset`, `github_arm64_asset` — optional):** Exact filename or glob pattern (supports `{version}`, `{tag}`, and `*`, e.g., `"App-{version}-x64-setup.exe"` or `"*-portable-win64.zip"`; filename only, no slashes or URLs) so Altair picks setup/portable/ARM64 assets accurately.
- **URLs (`homepage`, `repository`):** Must be valid `https://` URLs.
- **Categories (at least 1):** `browsers`, `developer`, `media`, `design`, `productivity`, `utilities`, `customization`, `hardware`, `gaming`, `security`, `communication`, `ai`, `cloud`, `education`, `finance`, `foss-gems`.
- **Trust Badges:** Apply only verified attributes: `foss`, `portable`, `verified`, `no-telemetry`, `self-updating`, `no-admin`.
- **Starter Packs (`catalog/starter_packs.toml`):** Every slug inside `app_slugs` must exist in `catalog/curated.toml` or `catalog/apps/*.toml`.

## Check Locally Before Opening a PR

Check for duplicates instantaneously against all existing slugs, aliases, WinGet IDs, Scoop/Choco IDs, GitHub `owner/repo` slugs, names, and homepages:

```bash
python3 scripts/catalog_index.py check <slug-or-winget-or-github-url>
python3 scripts/catalog_index.py stats
```

Then validate schemas, duplicate guards, unit tests, and the SQLite build:

```bash
python3 -m unittest discover -s tests
python3 scripts/build_catalog.py --check
```

## Embed Your App Badge After Merging

Once merged and published, grab your **Listed on Altair** or **Install with Altair** badge in any of 7 colors (`sky`, `indigo`, `emerald`, `slate`, `violet`, `amber`, `rose`) from **[altair.gerstudio.com/docs#badges](https://altair.gerstudio.com/docs#badges)**:

```markdown
[![Listed on Altair](https://altair.gerstudio.com/badge.svg)](https://altair.gerstudio.com/apps/<slug>?launch=1)
[![Install with Altair](https://altair.gerstudio.com/badges/install-indigo.svg)](https://altair.gerstudio.com/apps/<slug>?launch=1)
```

## Review & Publish Policy

- `.github/workflows/validate-pr.yml` automatically checks every PR for duplicate slugs, missing required fields, invalid categories/badges, broken Starter Pack references, and builds a test `catalog.sqlite.zst` archive.
- Maintainers review metadata accuracy and WinGet/Scoop IDs before merging to `main`.
- Merged additions are published automatically by `.github/workflows/nightly-catalog.yml` (or manual workflow dispatch).
