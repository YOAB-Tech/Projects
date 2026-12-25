from __future__ import annotations

import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

import pandas as pd

from quant_trading import config
from quant_trading import replay


def make_custom(tmp_path):
    return SimpleNamespace(
        SOURCE_RUN_ID=None,
        TOP_N=10,
        UNIQUE_CONFIGURATIONS=True,
        PRODUCT_KEYS=["工业富联", "巨化股份"],
        CUSTOM_PRODUCTS=None,
        INDEX_KEYS=None,
        CUSTOM_INDEXES=None,
        ENGINE_OVERRIDES={"refresh": False, "cash": 50_000, "commission": 0.0003},
        BENCHMARK_INDEX_WEIGHTS={"szzs": 1.0},
        SCORE_FUNCTION=None,
        SCORE_DESCRIPTION=None,
        SAVE_RESULTS=True,
        MAKE_PLOT=False,
        SHOW_PLOT=False,
        REPLAYS_SUBDIR="custom_replays_test",
        tmp_path=tmp_path,
    )


class ReplayLoaderTests(unittest.TestCase):
    def make_fake_run(self, tmp_path):
        results = tmp_path / "results"
        runs = results / "runs"
        r0 = runs / "r0_running"
        r1 = runs / "r1_completed"
        r0.mkdir(parents=True)
        r1.mkdir(parents=True)
        rows = []
        for i in range(11):
            configuration = {
                "ma_strategy": {
                    "sizerparameter": {
                        "buy_parameter": round(0.1 + i * 0.01, 2),
                        "sell_parameter": 1,
                    },
                    "functionparameter": {},
                }
            }
            rows.append(
                {
                    "run": 1000 + i,
                    "phase": "test",
                    "strategy": "ma_strategy",
                    "configuration_json": json.dumps(configuration),
                    "score": float(i),
                    "total_return": float(i) / 10,
                    "max_drawdown": -0.1,
                    "final_profit": float(i) * 1000,
                    "error": "",
                }
            )
        # Duplicate a configuration with a lower score: unique loader skips it.
        duplicate = dict(rows[-1])
        duplicate["run"] = 2000
        duplicate["score"] = -1.0
        rows.append(duplicate)
        pd.DataFrame(rows).to_csv(r1 / "leaderboard.csv", index=False)
        registry = {
            "schema_version": 1,
            "latest_run_id": "r0_running",
            "runs": [
                {"run_id": "r0_running", "directory": str(r0), "status": "running"},
                {
                    "run_id": "r1_completed",
                    "directory": str(r1),
                    "status": "completed",
                },
            ],
        }
        (results / "run_index.json").write_text(
            json.dumps(registry), encoding="utf-8"
        )
        return results, r1

    def test_resolve_latest_completed_and_load_top10_unique(self):
        with tempfile.TemporaryDirectory() as temporary:
            tmp = Path(temporary)
            results, r1 = self.make_fake_run(tmp)
            self.assertEqual(
                replay.resolve_run_directory("latest", results_root=results),
                r1.resolve(),
            )
            selected = replay.load_top_configurations(r1, top_n=10, unique_configurations=True)
            self.assertEqual(len(selected), 10)
            configs = {
                json.dumps(item.configuration, sort_keys=True) for item in selected
            }
            self.assertEqual(len(configs), 10)
            self.assertEqual(selected[0].source_run, 1010)
            self.assertEqual(selected[0].source_rank, 1)
            self.assertEqual(
                list(selected[0].configuration),
                ["MovingAverageCrossoverStrategy"],
            )
            self.assertEqual(
                selected[0].strategy_label,
                "MovingAverageCrossoverStrategy",
            )

    def test_build_replay_settings_customizes_products_and_engine(self):
        with tempfile.TemporaryDirectory() as temporary:
            custom = make_custom(Path(temporary))
            settings = replay.build_replay_settings(custom)
            self.assertEqual(list(settings.STOCK_DICTIONARY), ["工业富联", "巨化股份"])
            self.assertEqual(settings.ENGINE_SETTINGS["cash"], 50_000)
            self.assertEqual(settings.ENGINE_SETTINGS["commission"], 0.0003)
            self.assertEqual(settings.ENGINE_SETTINGS["mode"], config.ENGINE_SETTINGS["mode"])
            self.assertEqual(settings.BENCHMARK_INDEX_WEIGHTS, {"szzs": 1.0})
            with self.assertRaises(KeyError):
                replay.build_replay_settings(custom, product_keys=["not_a_stock"])

    def test_replay_and_save_custom_results(self):
        with tempfile.TemporaryDirectory() as temporary:
            tmp = Path(temporary)
            custom = make_custom(tmp)
            item = replay.TopConfiguration(
                source_rank=1,
                source_run=888,
                source_phase="test",
                strategy_label="ma_strategy",
                source_score=3.0,
                source_total_return=0.5,
                source_max_drawdown=-0.1,
                source_final_profit=50_000.0,
                configuration={
                    "ma_strategy": {
                        "sizerparameter": {
                            "buy_parameter": 0.3,
                            "sell_parameter": 1,
                        },
                        "functionparameter": {},
                    }
                },
            )
            settings = replay.build_replay_settings(custom)
            result = replay.replay_top_configurations([item], run_settings=settings)
            self.assertEqual(len(result.leaderboard), 1)
            self.assertEqual(len(result.curves), 1)
            self.assertEqual(result.leaderboard.iloc[0]["source_run"], 888)
            self.assertIn(
                "MovingAverageCrossoverStrategy",
                result.leaderboard.iloc[0]["configuration_json"],
            )
            self.assertTrue(pd.notna(result.leaderboard.iloc[0]["score"]))
            with mock.patch.object(config, "RESULTS_ROOT", tmp / "results_out"):
                replay_id, directory = replay.save_replay_results(
                    result,
                    source_run_dir=tmp / "source_run",
                    custom_module=custom,
                )
                self.assertTrue((directory / "replayed_leaderboard.csv").exists())
                self.assertTrue((directory / "replay_config.json").exists())
                self.assertTrue((directory / "equity_curves").exists())
                registry = json.loads(
                    (
                        tmp
                        / "results_out"
                        / "custom_replays_test"
                        / "run_index.json"
                    ).read_text(encoding="utf-8")
                )
                self.assertEqual(registry["latest_run_id"], replay_id)


if __name__ == "__main__":
    unittest.main()

