## App / Catalog Submission

- [ ] Verified exact case-sensitive WinGet ID (`winget show --id <Id> --exact`) and/or prefixed Scoop (`bucket/pkg`), Chocolatey, or `owner/repo` GitHub identifier
- [ ] For `github_repo` entries with setup/portable/ARM64 assets, added exact/pattern `github_setup_asset` / `github_portable_asset` hints where helpful
- [ ] Checked `winget show --id <Id> --exact --scope user` (or Scoop/portable user install) before setting `no_admin_required = true` or badge `no-admin`
- [ ] Confirmed official upstream publisher source (no third-party repacks, adware/PUP installers, or abandonware)
- [ ] Provided valid HTTPS `homepage`, concise `summary` (12+ chars), valid category slug(s), and verified trust badges only
- [ ] `python3 scripts/build_catalog.py --check` passes cleanly
