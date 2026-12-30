# AI Agent Instructions — Altair Community Catalog (`altair-catalog`)

Follow these rules whenever adding, modifying, or reviewing application manifests or build scripts in this repository:

## Provider, ID & Scope Accuracy Rules

1. **Exact Case-Sensitive WinGet IDs (`sources.winget`):**
   - Always verify live package existence with `winget show --id <Id> --exact` (e.g., `kangfenmao.CherryStudio`, not `KangfenMao.CherryStudio`; `Jan.Jan`, not `Homebrew.Jan`).
   - Never guess or invent `Publisher.App` IDs, and remove upstream-deleted WinGet IDs promptly instead of leaving broken `No package found` entries.
   - No duplicate `winget` IDs across different curated slugs.

2. **Install Scope & Elevation Accuracy (`no_admin_required` / `"no-admin"`):**
   - Before setting `no_admin_required = true` or adding `"no-admin"` to `badges`, verify `winget show --id <Id> --exact --scope user` actually returns a valid user-scoped installer (or that a user-space Scoop / portable package is present and verified).
   - If a WinGet installer only ships a `machine`-scoped setup (`winget show --id <Id> --exact --scope user` reports `No applicable installer found`, e.g., `Ray-lea.Argus`), set `no_admin_required = false` and omit `"no-admin"`.

3. **Scoop, Chocolatey & GitHub Release Sources:**
   - **Scoop (`sources.scoop`):** Prefix bucket packages accurately (`main/<pkg>`, `extras/<pkg>`, `games/<pkg>`). Verify GUI apps exist in `ScoopInstaller/Extras` (`extras/<pkg>`) rather than leaving unprefixed names.
   - **Chocolatey (`sources.choco`):** Verify exact Chocolatey community package IDs.
   - **GitHub (`sources.github_repo` + optional asset hints):** Use clean `owner/repo` format only (no `https://github.com/` prefix), verify the repository returns HTTP `200`, and confirm releases contain native Windows assets (`.msi`, `.msix`, `.exe`, or `.zip`). When a repo publishes ambiguous, multi-platform, or both setup and portable assets, add exact filenames or patterns (supporting `{version}` without leading `v`, `{tag}`, and `*` wildcards — no URLs or slashes) via `sources.github_setup_asset`, `sources.github_portable_asset`, and optionally `sources.github_arm64_asset` so Altair downloads the right asset without guesswork.

## Quality Gate & Rejecting Low-Quality Submissions

- Only accept applications from the **official upstream publisher or maintainer** — reject third-party repacks, adware/PUP-bundled installers, malware mirrors, abandonware, or empty placeholder stubs.
- Require an authentic `https://` official `homepage`, a clear non-trivial `summary` (`12+` chars), accurate `license`, valid categories, and strictly verified `badges`.
- This repository is the **sole source of truth** for curated apps, categories, Discover collections, and Starter Packs — always sync schema changes with **`dcryptoniun/AltairAppStore`** (`crates/altair-core/src/models.rs` and `crates/altair-core/src/taxonomy.rs`).

## Duplicate App Guard (Mandatory Before Adding Apps / Committing / Opening PRs)

- **Always check for duplicates BEFORE creating a manifest, committing, or opening a PR:**
  - Rebuild or query the fast local O(1) lookup index (`scripts/catalog_index.py`) by slug, alias, WinGet ID, Scoop/Choco ID, GitHub `owner/repo`, normalized name, and homepage URL.
  - Never add duplicate `slug`, `aliases`, `winget`, `scoop`, `choco`, `github_repo`, or normalized `name` entries — `scripts/build_catalog.py --check` enforces all of these as hard errors in CI (`.github/workflows/validate-pr.yml`).
  - If an app already exists under another slug or rebrands, update the existing manifest (and add the old slug to `aliases`) instead of adding a second file.

```bash
python scripts/catalog_index.py build
python scripts/catalog_index.py check <slug> <winget-id> <owner/repo> "<App Name>"
```

## Verification Before Committing

```bash
python scripts/catalog_index.py build
python -m unittest discover -s tests
python scripts/build_catalog.py --check
```
