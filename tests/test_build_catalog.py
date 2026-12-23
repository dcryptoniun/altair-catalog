"""Unit tests for Altair external catalog validation and deterministic SQLite builds."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import build_catalog as bc  # noqa: E402


def make_app(slug: str, **overrides: object) -> dict:
    app: dict = {
        "slug": slug,
        "name": slug.title(),
        "publisher": "Example Team",
        "summary": "A verified utility for Windows desktops.",
        "categories": ["utilities"],
        "badges": ["verified"],
        "license": "MIT",
        "homepage": "https://example.com/",
        "sources": {"winget": f"Example.{slug.title()}"},
    }
    app.update(overrides)
    return app


class BuildCatalogTests(unittest.TestCase):
    def test_valid_minimal_catalog_passes(self) -> None:
        errors, warnings = bc.validate_catalog([make_app("demo-app")], [], [], [])
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])

    def test_duplicate_winget_id_fails(self) -> None:
        apps = [
            make_app("app-one", sources={"winget": "Vendor.Shared"}),
            make_app("app-two", sources={"winget": "vendor.shared"}),
        ]
        errors, _ = bc.validate_catalog(apps, [], [], [])
        self.assertTrue(any("duplicates winget ID" in e for e in errors))

    def test_alias_collision_with_slug_fails(self) -> None:
        apps = [
            make_app("old-name"),
            make_app("new-name", aliases=["old-name"]),
        ]
        errors, _ = bc.validate_catalog(apps, [], [], [])
        self.assertTrue(any("collides with an existing app slug" in e for e in errors))

    def test_no_admin_badge_requires_flag(self) -> None:
        apps = [make_app("bad-scope", badges=["no-admin"], no_admin_required=False)]
        errors, _ = bc.validate_catalog(apps, [], [], [])
        self.assertTrue(any("no-admin" in e for e in errors))

    def test_duplicate_github_repo_and_name_fail(self) -> None:
        apps = [
            make_app(
                "app-one",
                name="Cool Tool",
                sources={"github_repo": "Owner/CoolTool"},
            ),
            make_app(
                "app-two",
                name="cool-tool",
                sources={"github_repo": "owner/cooltool"},
            ),
        ]
        errors, _ = bc.validate_catalog(apps, [], [], [])
        self.assertTrue(any("duplicates github_repo" in e for e in errors))
        self.assertTrue(any("duplicates normalized name" in e for e in errors))

    def test_duplicate_scoop_and_choco_fail(self) -> None:
        apps = [
            make_app(
                "app-a",
                sources={"scoop": "main/demo", "choco": "demo-pkg"},
            ),
            make_app(
                "app-b",
                sources={"scoop": "extras/demo", "choco": "DEMO-PKG"},
            ),
        ]
        errors, _ = bc.validate_catalog(apps, [], [], [])
        self.assertTrue(any("duplicates scoop package" in e for e in errors))
        self.assertTrue(any("duplicates chocolatey ID" in e for e in errors))

    def test_catalog_index_lookup_matches_github_and_name(self) -> None:
        import catalog_index as ci

        with tempfile.TemporaryDirectory() as tmp:
            cat_dir = Path(tmp)
            (cat_dir / "curated.toml").write_text(
                """
[[apps]]
slug = "sharex"
name = "ShareX"
publisher = "ShareX Team"
summary = "Open-source screen capture utility for Windows."
categories = ["utilities"]
homepage = "https://getsharex.com/"
[apps.sources]
winget = "ShareX.ShareX"
scoop = "extras/sharex"
github_repo = "ShareX/ShareX"
""",
                encoding="utf-8",
            )
            idx = ci.build_index(cat_dir)
            self.assertTrue(ci.lookup_matches(idx, "https://github.com/ShareX/ShareX"))
            self.assertTrue(ci.lookup_matches(idx, "sharex.sharex"))
            self.assertTrue(ci.lookup_matches(idx, "extras/sharex"))
            self.assertFalse(ci.lookup_matches(idx, "completely-new-app"))

    def test_deterministic_sqlite_order(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_a = Path(tmp) / "a.sqlite"
            db_b = Path(tmp) / "b.sqlite"
            apps_a = [make_app("zeta"), make_app("alpha")]
            apps_b = [make_app("alpha"), make_app("zeta")]
            bc.build_sqlite(apps_a, [], [], [], db_a, "2026.12.20")
            bc.build_sqlite(apps_b, [], [], [], db_b, "2026.12.20")
            import sqlite3

            conn_a = sqlite3.connect(db_a)
            conn_b = sqlite3.connect(db_b)
            try:
                slugs_a = [r[0] for r in conn_a.execute("SELECT slug FROM apps")]
                slugs_b = [r[0] for r in conn_b.execute("SELECT slug FROM apps")]
            finally:
                conn_a.close()
                conn_b.close()
            self.assertEqual(slugs_a, ["alpha", "zeta"])
            self.assertEqual(slugs_b, ["alpha", "zeta"])


if __name__ == "__main__":
    unittest.main()
