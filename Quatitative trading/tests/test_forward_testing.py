from __future__ import annotations

from contextlib import closing, contextmanager
from datetime import date
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd

from quant_trading.forward import ForwardTradingService
from quant_trading.forward.execution import AccountStateError
from quant_trading.forward.market import (
    completed_session_dates,
    get_market_profile,
    market_freshness,
    validate_ohlcv,
)
from quant_trading.forward.scheduler import run_cycle


DAYS = pd.bdate_range("2025-01-06", periods=6).strftime("%Y-%m-%d").tolist()


def baseline_frame():
    return pd.DataFrame(
        {
            "Open": [10.0, 10.1, 11.0, 11.2, 11.3, 11.4],
            "High": [10.3, 10.9, 11.3, 11.5, 11.6, 11.7],
            "Low": [9.8, 10.0, 10.8, 11.0, 11.1, 11.2],
            "Close": [10.0, 10.8, 11.1, 11.3, 11.4, 11.5],
            "Volume": [1000, 2000, 1500, 1200, 1100, 1050],
        },
        index=pd.to_datetime(DAYS),
    )


def benchmark_frame():
    return pd.DataFrame(
        {
            "Open": [100.0, 101.0, 102.0, 103.0, 104.0, 105.0],
            "High": [101.0, 102.0, 103.0, 104.0, 105.0, 106.0],
            "Low": [99.0, 100.0, 101.0, 102.0, 103.0, 104.0],
            "Close": [100.5, 101.5, 102.5, 103.5, 104.5, 105.5],
            "Volume": [100000] * 6,
        },
        index=pd.to_datetime(DAYS),
    )


def write_table(database_path: Path, table: str, frame: pd.DataFrame):
    connection = sqlite3.connect(database_path)
    try:
        output = frame.copy()
        output.index.name = "Date"
        output.reset_index().to_sql(table, connection, if_exists="replace", index=False)
        connection.commit()
    finally:
        connection.close()


class MarketValidationTests(unittest.TestCase):
    def test_ohlcv_validation_detects_duplicates_and_invalid_ranges(self):
        frame = baseline_frame().iloc[:2].copy()
        frame.loc[frame.index[1], "High"] = 9.0
        duplicate = pd.concat([frame, frame.iloc[[0]]])
        result = validate_ohlcv(duplicate)
        self.assertFalse(result.valid)
        self.assertGreater(result.duplicate_dates, 0)
        self.assertGreater(result.invalid_rows, 0)
        self.assertIn("Duplicate", " ".join(result.errors))

    def test_timezone_dst_close_and_holiday_calendar(self):
        us = get_market_profile("us_equity")
        before_close = completed_session_dates(
            ["2026-03-09"],
            us,
            as_of="2026-03-09T19:59:00+00:00",
        )
        at_close = completed_session_dates(
            ["2026-03-09"],
            us,
            as_of="2026-03-09T20:00:00+00:00",
        )
        self.assertEqual(before_close, [])
        self.assertEqual(at_close, ["2026-03-09"])

        custom = get_market_profile(
            "custom",
            {
                "timezone": "Asia/Shanghai",
                "close_time": "15:00:00",
                "weekdays": [0, 1, 2, 3, 4],
                "holidays": ["2026-12-18"],
            },
        )
        self.assertEqual(
            completed_session_dates(
                ["2026-12-18", "2026-12-21"],
                custom,
                as_of="2026-12-21T15:00:00+08:00",
            ),
            ["2026-12-21"],
        )
        freshness = market_freshness(
            "2026-12-18",
            None,
            custom,
            as_of="2026-12-21T15:30:00+08:00",
        )
        self.assertTrue(freshness["stale"])
        self.assertEqual(freshness["status"], "waiting_for_market_data")


class ForwardEngineTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.market_db = self.root / "market.db"
        self.forward_db = self.root / "forward.db"
        write_table(self.market_db, "alpha", baseline_frame())
        write_table(self.market_db, "bench", benchmark_frame())
        self.catalog = {
            "alpha": "ALPHA",
            "bench": "BENCH",
        }

    def tearDown(self):
        self.temporary.cleanup()

    def service(self):
        return ForwardTradingService(
            database_path=self.forward_db,
            market_database_path=self.market_db,
            catalog=self.catalog,
        )

    def create(
        self,
        *,
        start_date=DAYS[2],
        strategies=("VolumeSurgeMomentumStrategy",),
        parameter_overrides=None,
        risk=None,
        instance_id="account",
        commission=0.0002,
        stamp_duty=0.001,
        slippage=0.001,
        benchmark_key="bench",
        symbols=("alpha",),
        stock_tags=None,
        strategy_scopes=None,
        activate=True,
    ):
        service = self.service()
        instance = service.create_instance(
            instance_id=instance_id,
            strategy_ids=list(strategies),
            stock_tags=stock_tags,
            strategy_scopes=strategy_scopes,
            parameter_overrides=parameter_overrides,
            symbols=list(symbols),
            market="custom",
            market_overrides={
                "timezone": "UTC",
                "close_time": "23:59:59",
                "weekdays": [0, 1, 2, 3, 4, 5, 6],
                "benchmark_key": None,
            },
            benchmark_key=benchmark_key,
            start_date=start_date,
            initial_capital=100_000.0,
            commission=commission,
            stamp_duty=stamp_duty,
            slippage=slippage,
            settlement_mode="t+1",
            risk=risk,
        )
        if activate:
            service.start_instance(instance_id)
        return service, instance

    def test_delete_archived_accounts_removes_only_their_history(self):
        service, _ = self.create()
        revised = baseline_frame()
        revised.loc[pd.Timestamp(DAYS[1]), "Close"] = 10.0
        write_table(self.market_db, "alpha", revised)
        service.sync_instance_data("account", as_of=DAYS[2])
        self.assertTrue(service.store.list_corrections("account"))
        service.process_next_session("account", as_of=DAYS[2])
        service.clone_instance("account", instance_id_override="keep")
        service.clone_instance("account", instance_id_override="second")
        service.pause_instance("account")
        service.archive_instance("account")
        service.archive_instance("second")
        service.ingest_market(product_keys=["alpha"], as_of=DAYS[3])
        store = service.store
        history = (
            store.get_instance, store.get_products, store.load_market_bars,
            store.list_sessions, store.list_signals, store.list_orders, store.list_order_events,
            store.list_executions, store.list_snapshots, store.list_position_snapshots,
        )
        survivor = [read("keep") for read in history]
        self.assertTrue(all(survivor))
        ingestion = (store.list_ingestion_runs(), store.list_ingestion_products())
        self.assertTrue(all(ingestion))
        market = self.market_db.read_bytes()

        store.delete_archived_instances(["account", "second"])

        for identifier in ("account", "second"):
            self.assertFalse(store.list_corrections(identifier))
            for read in history:
                self.assertFalse(read(identifier), read.__name__)
        self.assertEqual([read("keep") for read in history], survivor)
        self.assertEqual((store.list_ingestion_runs(), store.list_ingestion_products()), ingestion)
        self.assertEqual(self.market_db.read_bytes(), market)

    def test_delete_archived_accounts_rolls_back_on_failure(self):
        service, _ = self.create(activate=False)
        self.create(instance_id="second", activate=False)
        service.archive_instance("account")
        service.archive_instance("second")
        store = service.store
        before = store.load_market_bars("account")
        with store.transaction() as db:
            db.execute("""
                CREATE TRIGGER fail_second BEFORE DELETE ON instances
                WHEN OLD.instance_id = 'second'
                BEGIN SELECT RAISE(ABORT, 'forced failure'); END
            """)
        with self.assertRaisesRegex(sqlite3.IntegrityError, "forced failure"):
            store.delete_archived_instances(["account", "second"])
        self.assertEqual(store.load_market_bars("account"), before)
        self.assertEqual({row["instance_id"] for row in service.list_instances()}, {"account", "second"})

    def test_delete_api_requires_confirmation_and_an_all_archived_batch(self):
        from quant_trading import config
        from studio import forward_api

        service, _ = self.create(activate=False)
        service.archive_instance("account")
        self.create(instance_id="other", activate=False)
        backtest = self.root / "runs" / "account" / "metrics.json"
        backtest.parent.mkdir(parents=True)
        backtest.write_bytes(b'{"equity": 125000}')
        payload = {"instance_ids": ["account"], "confirmed": True}
        with patch.multiple(config, FORWARD_DATABASE_PATH=self.forward_db, DATABASE_PATH=self.market_db,
                            RESULTS_ROOT=self.root):
            for invalid in (None, {}, {"instance_ids": ["account"]}, {**payload, "confirmed": 1},
                            {**payload, "confirmed": "true"}):
                with self.subTest(body=invalid), self.assertRaises(ValueError):
                    forward_api.delete_instances(invalid)
            for ids in ([], "account", [None], [" "], ["account", "account"], ["account", "missing"]):
                with self.subTest(ids=ids), self.assertRaises(ValueError):
                    forward_api.delete_instances({**payload, "instance_ids": ids})
            for transition in (None, service.start_instance, service.pause_instance, service.stop_instance):
                if transition:
                    transition("other")
                with self.assertRaisesRegex(ValueError, "archived"):
                    forward_api.delete_instances({**payload, "instance_ids": ["account", "other"]})
                self.assertIsNotNone(service.store.get_instance("account"))
            self.assertEqual(forward_api.delete_instances(payload), {"deleted": ["account"]})
            self.assertEqual([row["instance_id"] for row in service.list_instances()], ["other"])
            self.assertEqual(backtest.read_bytes(), b'{"equity": 125000}')

    def test_delete_api_rejects_mixed_databases_and_ambiguous_ids(self):
        from quant_trading import config
        from studio import forward_api, storage

        first, _ = self.create(activate=False)
        first.archive_instance("account")
        other_db = self.root / "other" / "forward.db"
        with patch.object(self, "forward_db", other_db):
            second, _ = self.create(instance_id="other", activate=False)
            second.archive_instance("other")
        with patch.multiple(config, FORWARD_DATABASE_PATH=self.forward_db, DATABASE_PATH=self.market_db,
                            RESULTS_ROOT=self.root):
            storage.register_forward_database(other_db)
            with self.assertRaisesRegex(ValueError, "single database"):
                forward_api.delete_instances({"instance_ids": ["account", "other"], "confirmed": True})
            second.clone_instance("other", config_only=True, instance_id_override="account")
            second.archive_instance("account")
            with self.assertRaisesRegex(ValueError, "single database"):
                forward_api.delete_instances({"instance_ids": ["account"], "confirmed": True})
            self.assertEqual(len(first.list_instances()), 1)
            self.assertEqual(len(second.list_instances()), 2)

    def test_inspection_with_large_history_and_unavailable_temp_directory(self):
        service, _ = self.create(activate=False)
        service.archive_instance("account")
        # Enough distinct dates to exceed SQLite's default temporary sort buffer.
        with service.store.transaction() as db:
            db.execute("""
                WITH RECURSIVE days(n) AS (
                    VALUES(1) UNION ALL SELECT n + 1 FROM days WHERE n < 150000
                )
                INSERT INTO instance_market_bars (
                    instance_id, product_key, date, open, high, low, close, volume,
                    source, first_seen_at, fingerprint
                )
                SELECT 'account', 'alpha', date('2025-12-31', '+' || n || ' days'),
                       10, 11, 9, 10, 1000, 'test', '2025-12-31', 'test'
                FROM days
            """)
        missing = str(self.root / "missing")
        with patch.dict(os.environ, TMP=missing, TEMP=missing):
            account = service.inspect_instance("account", as_of="2026-01-03")
        self.assertEqual(account["next_available_session"], DAYS[2])
        self.assertEqual(account["remaining_available_sessions"], 7)

    def test_session_dates_include_start_and_exclude_processed_dates(self):
        write_table(self.market_db, "alpha", baseline_frame().drop(pd.Timestamp(DAYS[3])))
        write_table(self.market_db, "bench", benchmark_frame().drop(pd.Timestamp(DAYS[4])))
        service, _ = self.create()
        dates = service.store.session_dates
        self.assertEqual(dates("account", start_date=DAYS[2]), [DAYS[2], *DAYS[4:]])
        self.assertEqual(
            dates("account", benchmark_key="bench", start_date=DAYS[2], after_date=DAYS[2]),
            DAYS[3:],
        )
        service.process_next_session("account", as_of=DAYS[2])
        account = service.inspect_instance("account", as_of=DAYS[4])
        self.assertEqual(account["next_available_session"], DAYS[3])
        self.assertEqual(account["remaining_available_sessions"], 2)

    def test_engine_change_rejected_before_claim(self):
        from quant_trading.forward.execution import StrategyCompatibilityError

        service, _ = self.create()
        with patch("quant_trading.forward.service.engine_fingerprint", return_value="changed"):
            with self.assertRaises(StrategyCompatibilityError):
                service.process_next_session("account", as_of=DAYS[2])
        self.assertEqual(service.list_sessions("account"), [])

    def test_replaced_session_cannot_write_or_finish(self):
        service, _ = self.create()
        store = service.store
        store.claim_session("account", DAYS[2], "old")
        with store.transaction() as db:
            db.execute("UPDATE sessions SET updated_at='2000-01-01' WHERE instance_id='account'")
        store.claim_session("account", DAYS[2], "new")
        with self.assertRaisesRegex(RuntimeError, "claim"):
            store.mark_session("account", DAYS[2], "failed", owner="old")
        with self.assertRaisesRegex(RuntimeError, "claim"):
            store.commit_session("account", DAYS[2], owner="old", signals=[], orders=[],
                                 order_events=[], executions=[], snapshot={}, positions=[],
                                 report={}, instance_updates={}, processing_ms=0, data_timestamp=None)
        self.assertEqual(store.get_session("account", DAYS[2])["processing_owner"], "new")

    def test_buy_accounting_and_daily_report(self):
        service, _ = self.create()
        result = service.process_next_session("account", as_of=DAYS[2])
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["executions"], 1)

        orders = service.list_orders("account")
        self.assertEqual(len(orders), 1)
        order = orders[0]
        self.assertEqual(order["status"], "filled")
        self.assertEqual(order["side"], "BUY")
        self.assertEqual(order["filled_quantity"], 1800)

        execution = service.list_executions("account")[0]
        self.assertEqual(execution["quantity"], 1800)
        self.assertAlmostEqual(execution["quoted_price"], 11.0)
        self.assertAlmostEqual(execution["fill_price"], 11.011)
        self.assertAlmostEqual(execution["commission"], 1800 * 11.011 * 0.0002)
        self.assertAlmostEqual(execution["slippage_cost"], 1800 * 0.011)
        self.assertAlmostEqual(execution["stamp_duty"], 0.0)

        account = service.inspect_instance("account")
        self.assertAlmostEqual(
            account["cash"],
            100_000 - 1800 * 11.011 - 1800 * 11.011 * 0.0002,
        )
        self.assertAlmostEqual(account["equity"], 100_156.23604)
        self.assertEqual(account["positions"][0]["quantity"], 1800)
        self.assertAlmostEqual(
            account["positions"][0]["average_entry_price"],
            (1800 * 11.011 + 1800 * 11.011 * 0.0002) / 1800,
        )
        snapshot = service.store.list_snapshots("account")[0]
        self.assertAlmostEqual(snapshot["ending_equity"], account["equity"])
        self.assertAlmostEqual(snapshot["unrealized_pnl"], 1800 * 11.1 - account["positions"][0]["average_entry_price"] * 1800)
        self.assertEqual(snapshot["open_positions"], 1)

        report = service.report("account", DAYS[2])
        self.assertEqual(report["session"]["instance_id"], "account")
        self.assertEqual(report["activity"]["new_signals"], 1)
        self.assertEqual(report["activity"]["executed_orders"], 1)
        markdown = service.report("account", DAYS[2])
        self.assertEqual(report["portfolio"]["current_equity"], markdown["portfolio"]["current_equity"])

    def test_restart_preserves_cash_positions_and_resumes(self):
        service, _ = self.create()
        service.process_next_session("account", as_of=DAYS[3])
        before = service.inspect_instance("account")
        first_snapshot = service.store.list_snapshots("account")[0]

        restarted = self.service()
        result = restarted.process_next_session("account", as_of=DAYS[3])
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["trading_date"], DAYS[3])
        after = restarted.inspect_instance("account")
        self.assertAlmostEqual(after["cash"], before["cash"])
        self.assertEqual(after["positions"][0]["quantity"], 1800)
        self.assertEqual(len(restarted.store.list_snapshots("account")), 2)
        second_snapshot = restarted.store.list_snapshots("account")[1]
        self.assertAlmostEqual(second_snapshot["start_equity"], first_snapshot["ending_equity"])
        self.assertAlmostEqual(
            second_snapshot["ending_equity"],
            after["cash"] + 1800 * 11.3,
        )

    def test_completed_session_is_idempotent(self):
        service, _ = self.create()
        first = service.process_next_session("account", as_of=DAYS[2])
        self.assertFalse(first["already_processed"])
        second = service._process_session(
            service.store.get_instance("account"),
            DAYS[2],
            as_of=DAYS[2],
        )
        self.assertTrue(second["already_processed"])
        self.assertEqual(len(service.list_signals("account")), 1)
        self.assertEqual(len(service.list_orders("account")), 1)
        self.assertEqual(len(service.list_executions("account")), 1)
        self.assertEqual(len(service.store.list_snapshots("account")), 1)

    def test_future_bars_cannot_change_earlier_decisions(self):
        original = baseline_frame()
        changed = baseline_frame()
        changed.loc[pd.Timestamp(DAYS[3]), ["Open", "High", "Low", "Close"]] = [50.0, 60.0, 40.0, 55.0]
        changed.loc[pd.Timestamp(DAYS[4]), ["Open", "High", "Low", "Close"]] = [55.0, 70.0, 45.0, 65.0]

        snapshots = []
        for index, frame in enumerate((original, changed)):
            market_db = self.root / f"market_{index}.db"
            write_table(market_db, "alpha", frame)
            write_table(market_db, "bench", benchmark_frame())
            service = ForwardTradingService(
                database_path=self.root / f"forward_{index}.db",
                market_database_path=market_db,
                catalog=self.catalog,
            )
            service.create_instance(
                instance_id="account",
                strategy_ids=["VolumeSurgeMomentumStrategy"],
                symbols=["alpha"],
                market="custom",
                market_overrides={
                    "timezone": "UTC",
                    "close_time": "23:59:59",
                    "weekdays": [0, 1, 2, 3, 4, 5, 6],
                    "benchmark_key": None,
                },
                benchmark_key="bench",
                start_date=DAYS[2],
                commission=0.0002,
                stamp_duty=0.001,
                slippage=0.001,
            )
            service.start_instance("account")
            service.process_next_session("account", as_of=DAYS[2])
            snapshots.append(
                (
                    service.list_orders("account")[0]["filled_quantity"],
                    service.list_executions("account")[0]["fill_price"],
                    service.store.list_snapshots("account")[0]["ending_equity"],
                )
            )
        self.assertEqual(snapshots[0], snapshots[1])

    def test_same_bar_stop_and_target_prefers_existing_stop_loss(self):
        frame = baseline_frame()
        frame.loc[pd.Timestamp(DAYS[3]), ["Open", "High", "Low", "Close"]] = [10.5, 17.0, 9.0, 12.0]
        write_table(self.market_db, "alpha", frame)
        service, _ = self.create(
            strategies=(
                "VolumeSurgeMomentumStrategy",
                "StopLossStrategy",
                "TakeProfitStrategy",
            )
        )
        results = service.catch_up("account", as_of=DAYS[3])
        self.assertEqual([item["trading_date"] for item in results], [DAYS[2], DAYS[3]])
        day_orders = service.list_orders("account", DAYS[3])
        self.assertEqual(len(day_orders), 2)
        filled = [item for item in day_orders if item["status"] == "filled"]
        rejected = [item for item in day_orders if item["status"] == "rejected"]
        self.assertEqual(len(filled), 1)
        self.assertEqual(len(rejected), 1)
        self.assertEqual(filled[0]["strategy_id"], "StopLossStrategy")
        self.assertEqual(rejected[0]["strategy_id"], "TakeProfitStrategy")
        self.assertEqual(rejected[0]["reason"], "no_sellable_volume")

        executions = service.list_executions("account")
        self.assertEqual(len(executions), 2)
        sell = executions[-1]
        self.assertEqual(sell["side"], "SELL")
        self.assertEqual(sell["quantity"], 1800)
        self.assertAlmostEqual(sell["fill_price"], sell["quoted_price"] * (1 - 0.001))
        self.assertAlmostEqual(sell["stamp_duty"], sell["gross_value"] * 0.001)
        account = service.inspect_instance("account")
        self.assertEqual(account["positions"], [])
        expected_cash = (
            100_000
            - executions[0]["gross_value"]
            - executions[0]["commission"]
            + sell["gross_value"]
            - sell["commission"]
            - sell["stamp_duty"]
        )
        self.assertAlmostEqual(account["cash"], expected_cash, places=6)
        trades = service.trades("account")
        self.assertEqual(len(trades), 1)
        self.assertEqual(trades[0]["entry_strategy_id"], "VolumeSurgeMomentumStrategy")
        self.assertEqual(trades[0]["exit_strategy_id"], "StopLossStrategy")

    def test_partial_profit_state_survives_restart(self):
        frame = baseline_frame()
        frame.loc[pd.Timestamp(DAYS[3]), ["Open", "High", "Low", "Close"]] = [11.2, 17.0, 10.5, 16.0]
        frame.loc[pd.Timestamp(DAYS[4]), ["Open", "High", "Low", "Close"]] = [17.0, 26.0, 16.8, 25.0]
        write_table(self.market_db, "alpha", frame)
        service, _ = self.create(
            strategies=(
                "VolumeSurgeMomentumStrategy",
                "StopLossStrategy",
                "TakeProfitStrategy",
            ),
            parameter_overrides={
                "TakeProfitStrategy": {
                    "functionparameter": {"run_profit": 1.5},
                    "sizerparameter": {"selllimit": 0.5},
                }
            },
        )
        service.catch_up("account", as_of=DAYS[3], max_sessions=2)
        first_target = service.inspect_instance("account")["strategy_state"]["alpha"]["target_price"]
        self.assertGreater(service.inspect_instance("account")["positions"][0]["quantity"], 0)
        held_after_day4 = service.inspect_instance("account")["positions"][0]["quantity"]
        self.assertLess(held_after_day4, 1800)

        restarted = self.service()
        result = restarted.process_next_session("account", as_of=DAYS[4])
        self.assertEqual(result["status"], "completed")
        day5_sell = [
            item for item in restarted.list_executions("account", DAYS[4])
            if item["side"] == "SELL"
        ][0]
        self.assertAlmostEqual(day5_sell["quoted_price"], first_target)
        self.assertAlmostEqual(day5_sell["fill_price"], first_target * (1 - 0.001))
        final_position = restarted.inspect_instance("account")["positions"][0]
        self.assertGreater(final_position["quantity"], 0)
        self.assertNotAlmostEqual(
            restarted.inspect_instance("account")["strategy_state"]["alpha"]["target_price"],
            first_target,
        )

    def test_risk_limit_caps_new_position_size(self):
        service, _ = self.create(
            risk={
                "max_position_fraction": 0.1,
                "max_gross_exposure": 1.0,
                "max_open_positions": 1,
            }
        )
        service.process_next_session("account", as_of=DAYS[2])
        order = service.list_orders("account")[0]
        self.assertEqual(order["status"], "filled")
        self.assertEqual(order["requested_quantity"], 1800)
        self.assertEqual(order["approved_quantity"], 900)
        self.assertEqual(order["risk"]["binding_limit"], "max_position_fraction")
        self.assertEqual(service.inspect_instance("account")["positions"][0]["quantity"], 900)

    def test_missing_symbol_bar_waits_then_backfills_without_skipping(self):
        partial = baseline_frame().drop(pd.Timestamp(DAYS[2]))
        write_table(self.market_db, "alpha", partial)
        service, _ = self.create()
        waiting = service.process_next_session("account", as_of=DAYS[3])
        self.assertEqual(waiting["status"], "waiting_data")
        self.assertEqual(service.store.list_snapshots("account"), [])

        write_table(self.market_db, "alpha", baseline_frame())
        completed = service.process_next_session("account", as_of=DAYS[3])
        self.assertEqual(completed["status"], "completed")
        self.assertEqual(completed["trading_date"], DAYS[2])
        self.assertEqual(service.inspect_instance("account")["last_processed_session"], DAYS[2])

    def test_provider_revision_is_audited_but_does_not_rewrite_pinned_history(self):
        service, _ = self.create()
        revised = baseline_frame()
        revised.loc[pd.Timestamp(DAYS[1]), "Close"] = 10.0
        revised.loc[pd.Timestamp(DAYS[1]), "High"] = 10.1
        write_table(self.market_db, "alpha", revised)
        sync = service.sync_instance_data("account", as_of=DAYS[2])
        self.assertGreaterEqual(sync["corrections_detected"], 1)
        corrections = service.store.list_corrections("account")
        self.assertTrue(corrections)
        pinned = service.store.load_market_bars("account")["alpha"]
        old = next(item for item in pinned if item["date"] == DAYS[1])
        self.assertAlmostEqual(old["close"], 10.8)
        result = service.process_next_session("account", as_of=DAYS[2])
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["signals"], 1)

    def test_strategy_fingerprint_change_fails_safely(self):
        service, _ = self.create()
        connection = sqlite3.connect(self.forward_db)
        try:
            specs = json.loads(
                connection.execute(
                    "SELECT strategy_specs_json FROM instances WHERE instance_id='account'"
                ).fetchone()[0]
            )
            specs[0]["source_fingerprint"] = "changed"
            connection.execute(
                "UPDATE instances SET strategy_specs_json=? WHERE instance_id='account'",
                (json.dumps(specs),),
            )
            connection.commit()
        finally:
            connection.close()
        result = service.process_next_session("account", as_of=DAYS[2])
        self.assertEqual(result["status"], "failed")
        self.assertIn("StrategyCompatibilityError", result["error"])
        self.assertEqual(service.store.list_snapshots("account"), [])

    def test_corrupted_account_checkpoint_rolls_back_session(self):
        service, _ = self.create()
        service.process_next_session("account", as_of=DAYS[2])
        before = service.store.list_snapshots("account")
        connection = sqlite3.connect(self.forward_db)
        try:
            connection.execute(
                "UPDATE instances SET cash = cash + 1 WHERE instance_id='account'"
            )
            connection.commit()
        finally:
            connection.close()
        result = service.process_next_session("account", as_of=DAYS[3])
        self.assertEqual(result["status"], "failed")
        self.assertIn("AccountStateError", result["error"])
        self.assertEqual(len(service.store.list_snapshots("account")), len(before))
        self.assertEqual(len(service.list_executions("account")), 1)

    def test_corrupted_strategy_state_json_is_refused(self):
        service, _ = self.create()
        service.process_next_session("account", as_of=DAYS[2])
        connection = sqlite3.connect(self.forward_db)
        try:
            connection.execute(
                "UPDATE instances SET strategy_state_json='{broken' "
                "WHERE instance_id='account'"
            )
            connection.commit()
        finally:
            connection.close()
        with self.assertRaises(AccountStateError):
            service.process_next_session("account", as_of=DAYS[3])
        self.assertEqual(len(service.store.list_snapshots("account")), 1)

    def test_clone_history_is_independent_and_config_clone_is_fresh(self):
        service, _ = self.create()
        service.process_next_session("account", as_of=DAYS[2])
        clone = service.clone_instance("account", instance_id_override="clone_state")
        fresh = service.clone_instance(
            "account",
            config_only=True,
            instance_id_override="clone_fresh",
        )
        self.assertEqual(clone["status"], "paused")
        self.assertEqual(clone["last_processed_session"], DAYS[2])
        self.assertEqual(fresh["status"], "created")
        self.assertIsNone(fresh["last_processed_session"])

        service.resume_instance("clone_state")
        result = service.process_next_session("clone_state", as_of=DAYS[3])
        self.assertEqual(result["status"], "completed")
        self.assertEqual(
            service.inspect_instance("clone_state")["last_processed_session"],
            DAYS[3],
        )
        self.assertEqual(
            service.inspect_instance("account")["last_processed_session"],
            DAYS[2],
        )
        clone_signals = service.list_signals("clone_state")
        self.assertTrue(clone_signals[0]["signal_id"].startswith("clone_state:"))

    def test_analytics_export_and_benchmark(self):
        service, _ = self.create()
        service.catch_up("account", as_of=DAYS[3])
        analytics = service.analytics("account")
        self.assertEqual(analytics["sample"]["sessions"], 2)
        self.assertIsNone(analytics["metrics"]["cagr"])
        self.assertIsNone(analytics["metrics"]["sharpe"])
        self.assertTrue(analytics["warnings"])
        self.assertIsNotNone(analytics["benchmark"])
        self.assertAlmostEqual(
            analytics["benchmark"]["benchmark_return"],
            103.5 / 102.0 - 1.0,
        )
        output = self.root / "export"
        exported = service.export_instance("account", output)
        self.assertIn("executions.csv", exported["files"])
        self.assertTrue((output / "reports" / f"{DAYS[2]}.md").is_file())
        self.assertTrue((output / "analytics.json").is_file())

    def test_scoped_reference_uses_frozen_tags(self):
        service, _ = self.create(stock_tags={"alpha": ["growth"]},
                                 strategy_scopes={"VolumeSurgeMomentumStrategy": ["growth"]})
        service.catch_up("account", as_of=DAYS[3])
        comparison = service.compare_backtest("account", end_date=DAYS[2])
        reference = comparison["reference_backtest"]["metrics"]
        self.assertGreater(reference["buys"], 0)
        self.assertAlmostEqual(reference["final_value"], comparison["forward"]["ending_equity"])

    def test_reference_backtest_matches_forward_when_assumptions_are_identical(self):
        service, _ = self.create()
        results = service.catch_up("account", as_of=DAYS[2])
        self.assertEqual(results[-1]["status"], "completed")
        comparison = service.compare_backtest("account")
        forward = comparison["forward"]
        reference = comparison["reference_backtest"]["metrics"]
        self.assertAlmostEqual(
            forward["total_return"],
            reference["total_return"],
            places=7,
        )
        self.assertAlmostEqual(
            forward["ending_equity"],
            reference["final_value"],
            places=6,
        )
        self.assertAlmostEqual(
            forward["max_drawdown"],
            reference["max_drawdown"],
            places=10,
        )

    def test_run_cycle_ingests_cached_market_and_catches_up_active_account(self):
        service, _ = self.create()
        result = run_cycle(
            service,
            provider_name="cached",
            as_of=DAYS[3],
        )
        self.assertEqual(result["ingestion"][0]["status"], "completed")
        self.assertEqual(result["instances"][0]["completed_sessions"], 2)
        self.assertEqual(
            service.inspect_instance("account")["last_processed_session"],
            DAYS[3],
        )

    def test_forward_import_can_omit_only_explicitly_approved_pre_start_errors(self):
        frame = baseline_frame()
        frame.iloc[0, frame.columns.get_loc("Open")] = 150
        write_table(self.market_db, "alpha", frame)
        service = self.service()
        kwargs = dict(symbols=["alpha"], benchmark_key=None, strategy_ids=["MACDStrategy"],
                      parameter_overrides={"MACDStrategy": {"functionparameter": {"macd": 0.27}}})
        with self.assertRaisesRegex(ValueError, "Invalid canonical"):
            service.create_instance(**kwargs, start_date=DAYS[1])
        with self.assertRaisesRegex(ValueError, "Invalid canonical"):
            service.create_instance(**kwargs, start_date=DAYS[0], skip_invalid_history=True)
        account = service.create_instance(**kwargs, start_date=DAYS[1], skip_invalid_history=True)
        self.assertIn(DAYS[0], account["config"]["data_warnings"][0])
        self.assertEqual(account["config"]["parameters"]["MACDStrategy"]["functionparameter"]["macd"], .27)
        with closing(sqlite3.connect(self.market_db)) as connection:
            self.assertEqual(connection.execute("SELECT Open FROM alpha ORDER BY Date LIMIT 1").fetchone()[0], 150)
        write_table(self.market_db, "alpha", pd.concat([frame, frame.iloc[[0]]]))
        with self.assertRaisesRegex(ValueError, "Invalid canonical"):
            service.create_instance(**kwargs, start_date=DAYS[1], skip_invalid_history=True)

    def test_invalid_benchmark_row_warns_but_does_not_block_trading(self):
        benchmark = benchmark_frame()
        benchmark.loc[pd.Timestamp(DAYS[1]), ["Open", "High", "Low", "Close"]] = [
            None,
            None,
            None,
            None,
        ]
        write_table(self.market_db, "bench", benchmark)
        service, instance = self.create()
        self.assertTrue(instance["config"]["data_warnings"])
        result = service.process_next_session("account", as_of=DAYS[2])
        self.assertEqual(result["status"], "completed")
        ingestion = service.ingest_market(
            "custom",
            "cached",
            product_keys=["alpha", "bench"],
            as_of=DAYS[2],
            market_overrides=instance["config"]["market_profile"],
        )
        self.assertEqual(ingestion["status"], "completed_with_warnings")
        self.assertTrue(ingestion["warnings"])


if __name__ == "__main__":
    unittest.main()

