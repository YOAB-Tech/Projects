from __future__ import annotations

import json

from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest

import pandas as pd

from fool.core import Portfolio
from studio import analytics, market, preferences, presets, run_metadata


class LotLookupCacheTests(unittest.TestCase):
    def test_per_stock_index_and_cache_preserve_cutoff_semantics(self):
        portfolio = Portfolio.Portfolio()
        first_stock = SimpleNamespace(name="first")
        second_stock = SimpleNamespace(name="second")
        day_one = pd.Timestamp("2026-01-02")
        day_two = pd.Timestamp("2026-01-05")

        portfolio._record_operation(
            {
                "name": "first",
                "date": day_one,
                "price": 10.0,
                "volume": 100,
                "buy": True,
                "totalprice": 1000.0,
            }
        )
        portfolio._record_operation(
            {
                "name": "first",
                "date": day_two,
                "price": 11.0,
                "volume": 100,
                "buy": True,
                "totalprice": 1100.0,
            }
        )
        portfolio._record_operation(
            {
                "name": "second",
                "date": day_one,
                "price": 20.0,
                "volume": 200,
                "buy": True,
                "totalprice": 4000.0,
            }
        )

        self.assertEqual(
            portfolio._remaining_lots(first_stock, day_one),
            [{"date": day_one, "volume": 100}],
        )
        self.assertEqual(
            portfolio._remaining_lots(first_stock, day_two),
            [
                {"date": day_one, "volume": 100},
                {"date": day_two, "volume": 100},
            ],
        )
        self.assertEqual(len(portfolio._remaining_lots_cache), 2)

        portfolio._record_operation(
            {
                "name": "first",
                "date": day_two,
                "price": 12.0,
                "volume": 50,
                "buy": False,
                "totalprice": -600.0,
            }
        )
        self.assertEqual(
            portfolio._remaining_lots(first_stock, day_two),
            [
                {"date": day_one, "volume": 50},
                {"date": day_two, "volume": 100},
            ],
        )
        self.assertEqual(
            portfolio._remaining_lots(second_stock, day_one),
            [{"date": day_one, "volume": 200}],
        )


class StudioPreferenceTests(unittest.TestCase):
    def test_three_new_themes_only(self):
        self.assertEqual(preferences.ALLOWED["theme"], {"graphite-ember", "deep-navy", "carbon-teal"})
        self.assertEqual(preferences.defaults()["theme"], "graphite-ember")
        self.assertEqual(preferences.defaults()["accent_color"], "#e8a35d")

    def test_current_legacy_palette_migrates_without_resetting_layout(self):
        original = preferences.PREFERENCES_PATH
        with tempfile.TemporaryDirectory(prefix="studio-theme-migration-") as temp:
            preferences.PREFERENCES_PATH = Path(temp) / "preferences.json"
            try:
                preferences.PREFERENCES_PATH.write_text(
                    '{"theme":"midnight","style_version":4,"background":"#000000","accent_color":"#43f4d7","sidebar_width":332,"gain_loss_colors":"china"}',
                    encoding="utf-8",
                )
                migrated = preferences.load()
                self.assertEqual(migrated["theme"], "graphite-ember")
                self.assertEqual(migrated["background"], "#101114")
                self.assertEqual(migrated["accent_color"], "#e8a35d")
                self.assertEqual(migrated["sidebar_width"], 332)
                self.assertEqual(migrated["gain_loss_colors"], "china")
                self.assertEqual(preferences.load(), migrated)
            finally:
                preferences.PREFERENCES_PATH = original


    def test_preferences_are_validated_and_persisted(self):
        original = preferences.PREFERENCES_PATH
        with tempfile.TemporaryDirectory(prefix="studio-preferences-") as temp:
            preferences.PREFERENCES_PATH = Path(temp) / "preferences.json"
            try:
                saved = preferences.save(
                    {
                        "theme": "deep-navy",
                        "text_scale": 1.4,
                        "gain_loss_colors": "china",
                    }
                )
                self.assertEqual(preferences.load(), saved)
                self.assertEqual(saved["theme"], "deep-navy")
                self.assertEqual(saved["text_scale"], 1.4)
                with self.assertRaises(ValueError):
                    preferences.save({"theme": "not-a-theme"})
            finally:
                preferences.PREFERENCES_PATH = original

    def test_expanded_appearance_settings_round_trip(self):
        original = preferences.PREFERENCES_PATH
        with tempfile.TemporaryDirectory(prefix="studio-appearance-") as temp:
            preferences.PREFERENCES_PATH = Path(temp) / "preferences.json"
            try:
                values = preferences.load()
                values.update(
                    {
                        "accent_color": "#12ABEF",
                        "chart_font_size": 13,
                        "table_font_size": 12,
                        "number_size": 20,
                        "panel_spacing": 16,
                        "sidebar_width": 320,
                        "default_timeframe": "1y",
                        "chart_precision": 4,
                    }
                )
                saved = preferences.save(values)
                self.assertEqual(saved["accent_color"], "#12abef")
                self.assertEqual(saved["sidebar_width"], 320)
                with self.assertRaises(ValueError):
                    preferences.save({"accent_color": "orange"})
            finally:
                preferences.PREFERENCES_PATH = original

    def test_legacy_style_migrates_palette_and_preserves_noncolor_values(self):
        original = preferences.PREFERENCES_PATH
        with tempfile.TemporaryDirectory(prefix="studio-migration-") as temp:
            preferences.PREFERENCES_PATH = Path(temp) / "preferences.json"
            try:
                preferences.PREFERENCES_PATH.write_text(
                    '{"theme":"midnight","text_scale":1.24,'
                    '"accent_color":"#123456","sidebar_width":332}',
                    encoding="utf-8",
                )
                migrated = preferences.load()
                self.assertEqual(migrated["theme"], "graphite-ember")
                self.assertEqual(migrated["text_scale"], 1.24)
                self.assertEqual(migrated["style_version"], 5)
                self.assertEqual(migrated["accent_color"], "#e8a35d")
                self.assertEqual(migrated["background"], "#101114")
                self.assertEqual(json.loads(preferences.PREFERENCES_PATH.read_text(encoding="utf-8")), migrated)
                self.assertEqual(migrated["sidebar_width"], 332)
            finally:
                preferences.PREFERENCES_PATH = original


class StudioResearchFeatureTests(unittest.TestCase):
    def test_dataset_explorer_matches_configured_sqlite_cache(self):
        from quant_trading import config

        from studio import instruments

        payload = market.datasets()
        active = set(instruments.symbols())
        self.assertEqual(payload["stock_count"], len(active))
        self.assertEqual({row["key"] for row in payload["items"] if row.get("active")}, active)
        self.assertEqual(
            payload["benchmark_count"],
            len(config.INDEX_DICTIONARY),
        )
        keys = {item["key"] for item in payload["items"]}
        self.assertTrue(
            active.issubset(keys)
        )
        self.assertTrue(
            set(config.INDEX_DICTIONARY).issubset(keys)
        )
        for item in payload["items"]:
            self.assertIn(item["kind"], {"stock", "benchmark", "other"})
            self.assertIn(item["quality"], {"ok", "review"})
            self.assertGreater(item["row_count"], 0)

    def test_derived_trade_uses_engine_average_cost_and_saved_costs(self):
        trades, costs, positions = analytics.derive_trades(
            [
                {
                    "name": "alpha",
                    "date": "2026-01-02",
                    "price": 10.0,
                    "volume": 100,
                    "buy": True,
                },
                {
                    "name": "alpha",
                    "date": "2026-01-05",
                    "price": 12.0,
                    "volume": 100,
                    "buy": False,
                },
            ],
            {"commission": 0.001, "stamp": 0.001},
        )
        self.assertEqual(len(trades), 1)
        self.assertAlmostEqual(trades[0]["entry_price"], 10.01)
        self.assertAlmostEqual(trades[0]["net_pnl"], 196.6)
        self.assertAlmostEqual(trades[0]["fees"], 2.4)
        self.assertAlmostEqual(costs, 3.4)
        self.assertEqual(positions["alpha"]["volume"], 0)

    def test_presets_and_run_metadata_persist_separately(self):
        original_presets = presets.PRESETS_PATH
        original_metadata = run_metadata.METADATA_PATH
        with tempfile.TemporaryDirectory(prefix="studio-research-") as temp:
            presets.PRESETS_PATH = Path(temp) / "presets.json"
            run_metadata.METADATA_PATH = Path(temp) / "metadata.json"
            try:
                preset = presets.save_preset(
                    "Quality momentum",
                    "quick",
                    {"products": ["工业富联"], "strategies": ["MACDStrategy"]},
                )
                self.assertEqual(presets.load()["presets"][0]["id"], preset["id"])
                metadata = run_metadata.update(
                    "search",
                    "run_1",
                    {"favorite": True, "tags": ["quality", "quality"], "notes": "review"},
                )
                self.assertTrue(metadata["favorite"])
                self.assertEqual(metadata["tags"], ["quality"])
                self.assertEqual(
                    run_metadata.get("search", "run_1")["notes"],
                    "review",
                )
            finally:
                presets.PRESETS_PATH = original_presets
                run_metadata.METADATA_PATH = original_metadata


if __name__ == "__main__":
    unittest.main()
