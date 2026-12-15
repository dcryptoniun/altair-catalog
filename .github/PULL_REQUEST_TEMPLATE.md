## App / Catalog Submission

- [ ] Verified exact case-sensitive WinGet ID (`winget show --id <Id> --exact`) and/or prefixed Scoop (`bucket/pkg`), Chocolatey, or `owner/repo` GitHub identifier
- [ ] Checked `winget show --id <Id> --exact --scope user` (or Scoop/portable user install) before setting `no_admin_required = true` or badge `no-admin`
- [ ] Confirmed official upstream publisher source (no third-party repacks, adware/PUP installers, or abandonware)
- [ ] Provided valid HTTPS `homepage`, concise `summary` (12+ chars), valid category slug(s), and verified trust badges only
- [ ] `python3 scripts/build_catalog.py --check` passes cleanly
