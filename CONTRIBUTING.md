# Contributing to Altair Catalog

Thank you for helping grow Altair App Store's curated Windows catalog!

## 1-PR App Submission (Recommended)

Add a single file under `catalog/apps/<slug>.toml` (using lowercase kebab-case, e.g. `catalog/apps/sharex.toml`):

```toml
[[apps]]
slug = "sharex"
name = "ShareX"
publisher = "ShareX Team"
summary = "Open-source screen capture, file sharing, and productivity tool."
categories = ["utilities", "design"]
tags = ["screenshot", "recorder", "foss"]
badges = ["foss", "portable", "verified", "no-telemetry"]
license = "GPL-3.0"
homepage = "https://getsharex.com/"
repository = "https://github.com/ShareX/ShareX"
popularity_score = 88

[apps.sources]
winget = "ShareX.ShareX"
scoop = "sharex"
portable_available = true
```

## Valid Category Slugs

`browsers`, `developer`, `media`, `design`, `productivity`, `utilities`, `gaming`, `security`, `communication`, `ai`, `cloud`, `foss-gems`

## Valid Trust Badges

`foss`, `portable`, `verified`, `no-telemetry`, `self-updating`, `no-admin`

## Check Locally Before Opening a PR

```bash
python3 scripts/build_catalog.py --check
```
