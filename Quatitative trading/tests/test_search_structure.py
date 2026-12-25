from __future__ import annotations

import io
import json
from pathlib import Path
import sqlite3
import tempfile
import types
import unittest

import pandas as pd

from quant_trading import config
from quant_trading import execute
from quant_trading import plots
from quant_trading import strategies as strategy_module


def reduced_settings(results_root):
    namespace = {
        name: getattr(config, name)
        for name in dir(config)
        if name.isupper()
    }
    namespace.update(
        {
            "RESULTS_ROOT": Path(results_root),
            "STOCK_DICTIONARY": {
                "工业富联": "601138.SS",
                "巨化股份": "600160.SS",
            },
            "INDEX_DICTIONARY": {"szzs": "000001.SS"},
            "ENGINE_SETTINGS": {**config.ENGINE_SETTINGS, "refresh": False},
            "STAGE1_ACTIVATED": True,
            "TOP_SUBSET_COUNT": 1,
            "RANDOM_CONFIGURATIONS_PER_SUBSET": 2,
            "STAGE1_USE_DEFAULT_CONFIGURATIONS": False,
            "SAVED_EQUITY_COUNT": 2,
            "ALL_STRATEGIES": (
                config.MACDStrategy,
                config.TakeProfitStrategy,
            ),
            "FACTOR_STRATEGIES": (config.MACDStrategy,),
            "EXIT_STRATEGIES": (config.TakeProfitStrategy,),
            "SEARCH_RANGES": {
                config.MACDStrategy: {
                    "sizerparameter": {"buy_parameter": [0.2, 0.3]},
                    "functionparameter": {
                        "macd": [0.05, 0.1],
                        "macdbefore": [0.5],
                    },
                },
                config.TakeProfitStrategy: {
                    "sizerparameter": {"selllimit": [0.5]},
                    "functionparameter": {"run_profit": [1.3, 1.5]},
                },
            },
        }
    )
    return types.SimpleNamespace(**namespace)


class ProductUniverseTests(unittest.TestCase):
    def test_strategy_priorities_are_unique(self):
        priorities = [cls.priority for cls in config.ALL_STRATEGIES]
        self.assertEqual(len(priorities), len(set(priorities)))

    def test_legacy_strategy_names_resolve_to_canonical_public_names(self):
        for legacy, canonical in strategy_module.LEGACY_STRATEGY_ALIASES.items():
            with self.subTest(legacy=legacy, canonical=canonical):
                self.assertIs(
                    getattr(strategy_module, legacy),
                    getattr(strategy_module, canonical),
                )
                self.assertIs(
                    getattr(config, legacy),
                    getattr(config, canonical),
                )
        normalized = strategy_module.normalize_strategy_configuration(
            {
                "jumpthrough": {
                    "sizerparameter": {"buy": 0.2},
                    "functionparameter": {"jumpthrough_gauge": 0.05},
                }
            }
        )
        self.assertEqual(
            list(normalized),
            ["SwingLevelBreakoutStrategy"],
        )
        self.assertEqual(
            list(normalized["SwingLevelBreakoutStrategy"]["functionparameter"]),
            ["breakout_gauge"],
        )
        self.assertEqual(
            strategy_module.canonical_strategy_subset_label(
                "macdstrategy+pursue_trending+limit_prevent_loss_strategy"
            ),
            "MACDStrategy+VolumeSurgeMomentumStrategy+StopLossStrategy",
        )

    def test_strategy_ids_are_semantic_pascal_case(self):
        for cls in config.ALL_STRATEGIES:
            with self.subTest(strategy=cls.__name__):
                self.assertTrue(cls.__name__.endswith("Strategy"))
                self.assertTrue(cls.__name__[0].isupper())
                self.assertNotIn("_", cls.__name__)

    def test_config_has_unique_symbols_and_database_tables(self):
        symbols = list(config.STOCK_DICTIONARY.values())
        names = list(config.STOCK_DICTIONARY)
        self.assertEqual(len(config.STOCK_DICTIONARY), 90)
        self.assertEqual(len(set(symbols)), len(symbols))
        self.assertEqual(len(set(names)), len(names))
        connection = sqlite3.connect(config.DATABASE_PATH)
        try:
            tables = {
                row[0]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
        finally:
            connection.close()
        for table in [*config.STOCK_DICTIONARY, *config.INDEX_DICTIONARY]:
            self.assertIn(table, tables)

    def test_random_configurations_are_full_holistic_and_deterministic(self):
        strategies = (config.MACDStrategy, config.TakeProfitStrategy)
        first = execute._random_configurations(strategies, 3, 123)
        second = execute._random_configurations(strategies, 3, 123)
        self.assertEqual(first, second)
        self.assertEqual(len(first), 3)
        keys = {
            execute._configuration_json(strategies, item) for item in first
        }
        self.assertEqual(len(keys), 3)
        for configuration in first:
            macd_settings = configuration[config.MACDStrategy]
            for group_name, parameters in config.SEARCH_RANGES[
                config.MACDStrategy
            ].items():
                for parameter_name, choices in parameters.items():
                    self.assertIn(
                        macd_settings[group_name][parameter_name],
                        choices,
                    )

    def test_strategy_grid_is_full_cartesian_product_without_coordinate_passes(self):
        grid = list(execute._strategy_grid(config.MACDStrategy))
        self.assertEqual(len(grid), execute._strategy_grid_size(config.MACDStrategy))
        expected = 1
        for parameters in config.SEARCH_RANGES[config.MACDStrategy].values():
            for choices in parameters.values():
                if choices:
                    expected *= len(choices)
        self.assertEqual(len(grid), expected)
        signatures = {
            json.dumps(settings, sort_keys=True) for _, settings in grid
        }
        self.assertEqual(len(signatures), len(grid))

    def test_score_formula_comes_from_config(self):
        metrics = {
            "initial_cash": 100_000.0,
            "final_value": 120_000.0,
            "total_return": 0.20,
            "final_profit": 20_000.0,
            "max_profit": 25_000.0,
            "max_drawdown": -0.10,
            "sharpe": 1.25,
            "sortino": 1.80,
            "win_day_rate": 0.55,
            "excess_return": 0.08,
        }
        configured_score = execute._calculate_score(metrics, config)
        self.assertTrue(float(configured_score) == float(configured_score))
        self.assertAlmostEqual(configured_score, config.calculate_score(metrics))

        fallback_settings = types.SimpleNamespace(
            SCORE_FUNCTION=None,
            SCORE_MIN_DRAWDOWN=0.01,
        )
        self.assertAlmostEqual(
            execute._calculate_score(metrics, fallback_settings), 2.0
        )
        custom = types.SimpleNamespace(
            SCORE_FUNCTION=lambda values: values["sharpe"] * 10.0,
            SCORE_DESCRIPTION="sharpe * 10",
        )
        self.assertAlmostEqual(
            execute._calculate_score(metrics, custom),
            12.5,
        )
        self.assertEqual(execute._score_description(custom), "sharpe * 10")


class SearchIntegrationTests(unittest.TestCase):
    def test_small_end_to_end_search_creates_unique_registered_run(self):
        with tempfile.TemporaryDirectory() as temporary:
            run_settings = reduced_settings(temporary)
            templates = execute._prepare_data_templates(run_settings)
            progress_output = io.StringIO()
            result = execute.run_strategy_search(
                run_settings=run_settings,
                prepared_templates=templates,
                progress=plots.SearchProgressPrinter(stream=progress_output),
            )
            self.assertEqual(result.best_engine.portfolio.initialcash, 100_000)
            self.assertTrue(result.results_dir.exists())
            self.assertEqual(result.results_dir.parent.name, "runs")
            self.assertTrue((result.results_dir / "leaderboard.csv").exists())
            self.assertTrue((result.results_dir / "subset_ranking.csv").exists())
            self.assertTrue((result.results_dir / "exhaustive_summary.csv").exists())
            self.assertTrue((result.results_dir / "best_strategy.json").exists())
            self.assertTrue((result.results_dir / "best_equity_curve.csv").exists())
            self.assertTrue((result.results_dir / "best_operations.csv").exists())

            index_path = Path(temporary) / run_settings.RUN_INDEX_FILENAME
            run_index = json.loads(index_path.read_text(encoding="utf-8"))
            self.assertEqual(run_index["latest_run_id"], result.run_id)
            entry = run_index["runs"][-1]
            self.assertEqual(entry["status"], "completed")
            self.assertEqual(Path(entry["directory"]), result.results_dir)
            self.assertGreaterEqual(entry["total_candidates"], 7)

            phases = set(result.leaderboard["phase"].astype(str))
            self.assertIn("subset_random", phases)
            self.assertTrue(any(phase.startswith("exhaustive_") for phase in phases))
            stage1 = result.leaderboard[result.leaderboard["phase"] == "subset_random"]
            self.assertFalse(stage1.empty)
            self.assertTrue(
                stage1["strategy"].str.contains(
                    "TakeProfitStrategy", regex=False
                ).all()
            )
            self.assertTrue(
                result.subset_summary["subset"].str.contains(
                    "TakeProfitStrategy", regex=False
                ).all()
            )
            self.assertFalse(
                any(
                    name.lower().startswith("random")
                    for name in run_settings.ALL_STRATEGIES[0].__name__.split("+")
                )
            )

            plot_path = result.results_dir / "plots" / "best_return.png"
            plots.plot_best_strategy(
                result.best_engine.portfolio.equity_curve,
                output_path=plot_path,
            )
            self.assertGreater(plot_path.stat().st_size, 1000)
            progress_text = progress_output.getvalue()
            self.assertIn("[STAGE 1/2]", progress_text)
            self.assertIn("[RUN 00001]", progress_text)
            self.assertIn("[STAGE 2/2]", progress_text)
            self.assertIn("[DONE]", progress_text)

    def test_stage1_default_configuration_modes(self):
        with tempfile.TemporaryDirectory() as temporary:
            for index, overrides in enumerate(
                (
                    {
                        "STAGE1_USE_DEFAULT_CONFIGURATIONS": True,
                        "RANDOM_CONFIGURATIONS_PER_SUBSET": 2,
                    },
                    {
                        "STAGE1_USE_DEFAULT_CONFIGURATIONS": False,
                        "RANDOM_CONFIGURATIONS_PER_SUBSET": 0,
                    },
                )
            ):
                with self.subTest(overrides=overrides):
                    root = Path(temporary) / str(index)
                    run_settings = reduced_settings(root)
                    for key, value in overrides.items():
                        setattr(run_settings, key, value)
                    templates = execute._prepare_data_templates(run_settings)
                    result = execute.run_strategy_search(
                        run_settings=run_settings,
                        prepared_templates=templates,
                    )
                    stage1 = result.leaderboard[
                        result.leaderboard["phase"] == "subset_random"
                    ]
                    # Two reduced factor subsets: exits-only and macd+exits.
                    self.assertEqual(len(stage1), 2)
                    self.assertEqual(len(stage1["trial"].unique()), 1)
                    self.assertEqual(int(stage1["trial"].iloc[0]), 0)
                    self.assertTrue(
                        (result.subset_summary["trials_requested"] == 1).all()
                    )
                    macd_rows = stage1[
                        stage1["strategy"].str.contains(
                            "MACDStrategy", regex=False
                        )
                    ]
                    self.assertEqual(len(macd_rows), 1)
                    configuration = json.loads(
                        macd_rows.iloc[0]["configuration_json"]
                    )
                    self.assertEqual(
                        configuration["MACDStrategy"],
                        execute._default_configuration(
                            [config.MACDStrategy]
                        )[config.MACDStrategy],
                    )

    def test_second_search_never_overwrites_first_directory(self):
        with tempfile.TemporaryDirectory() as temporary:
            run_settings = reduced_settings(temporary)
            templates = execute._prepare_data_templates(run_settings)
            first = execute.run_strategy_search(
                run_settings=run_settings,
                prepared_templates=templates,
            )
            second = execute.run_strategy_search(
                run_settings=run_settings,
                prepared_templates=templates,
            )
            self.assertNotEqual(first.run_id, second.run_id)
            self.assertNotEqual(first.results_dir, second.results_dir)
            self.assertTrue(first.results_dir.exists())
            self.assertTrue(second.results_dir.exists())
            index = json.loads(
                (Path(temporary) / run_settings.RUN_INDEX_FILENAME).read_text(
                    encoding="utf-8"
                )
            )
            self.assertEqual(len(index["runs"]), 2)
            self.assertEqual(index["latest_run_id"], second.run_id)


if __name__ == "__main__":
    unittest.main()

