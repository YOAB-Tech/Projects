# Forward paper account engine upgrades

Forward testing is simulated. Accounts retain the engine identity and pinned
strategy sources from creation. A source fingerprint difference alone is not
proof that old positions and historical sessions are compatible with new code.

## Upgrade a reviewed account in Studio

1. Restart Studio after editing the Python engine. Refresh the browser.
2. Open Forward testing and select the existing account. Expand account
   settings and inspect the engine compatibility result separately from data
   availability. A current engine can process normally; an incompatible
   engine cannot process or refresh-and-process, but its history remains
   accessible.
3. If **Upgrade Engine** is enabled, select it. The server checks the exact
   transition and the stored account checkpoint. Review the account ID,
   fingerprints, explanation and boundary in the confirmation dialog.
4. Confirm only if you want to continue that same paper account with the
   reviewed engine. The server backs up the database, rechecks the plan,
   updates the engine identity and appends a migration event atomically.
   No session is processed as part of the upgrade.
5. Once the account shows Current, process the next unprocessed session when
   its market data is available. Account balance, holdings and prior sessions
   remain unchanged.

If the current engine is incompatible, do not overwrite the saved fingerprint
manually. Restore an appropriate known engine or implement and verify a
specific compatibility transition. Missing provider data is a separate issue.

## CLI

Use PowerShell from the project directory. This read-only dry run never
applies the upgrade:

```powershell
.\.venv\Scripts\python.exe -m quant_trading forward-test engine-compatibility 377564 --database data/forward_trading.db --json
```

An approved apply requires the exact current values returned by a fresh
dry run (replace the placeholders, including the checkpoint token):

```powershell
.\.venv\Scripts\python.exe -m quant_trading forward-test upgrade-engine 377564 --database data/forward_trading.db --transition-id <transition_id> --expected-old-fingerprint <old_fingerprint> --expected-new-fingerprint <new_fingerprint> --expected-checkpoint <expected_checkpoint> --reason "Reviewed compatible change" --confirm --json
```

The explicit confirmation flag is required; a wrong or stale checkpoint is
rejected. An identical completed request is idempotent. The dry-run token
binds the database, account, engine and checkpoint; do not reuse it on a
different copy of a database.

## Engineering and recovery

- `quant_trading/forward/compatibility.py` owns the reviewed transition
  registry. The registered `stock-window-return-v1` transition is restricted
  to the exact original and current hashes, the verified additive Stock
  method, and unchanged shared components and pinned strategy sources.
- `upgrade.py` checks the completed session boundary, data fingerprints,
  contiguous ledger sequences, reconstruction, positions, strategy state,
  cash, equity, lots and corporate-action entitlements. A v1 account lacks
  independent historical state digests; reconstruction is not proof against
  all possible historical corruption.
- `store.py` reserves the writer transaction, creates a SQLite online backup
  under the database's `backups/engine-upgrades/` directory, verifies its
  integrity and records its hash in the private event. Upgrade and claim
  revision/owner checks prevent stale workers from committing. The history
  event records the effective-after date; the first completed new-engine
  session is derived from its claim revision.
- Future engine changes require an exact reviewed transition and checkpoint
  proof. An arbitrary force-continue operation is intentionally unsupported.
  A behavior-changing transition additionally needs a versioned state
  adapter or an independently proven compatible persistent state contract.
  Do not label a behavior-changing epoch as equivalent to prior history.
- Exports include `engine_history.json` and new sessions' engine metadata.
  Existing reports are not rewritten; comparison allows a reviewed
  behavior-equivalent history only. A reference backtest is diagnostic.
- If confirmation/apply fails, inspect the reason, restart after source
  edits, and obtain a fresh plan. Never manually modify engine hashes or
  delete the upgrade event. The backup is for recovery; restoring it would
  restore the entire database, potentially rolling other accounts back too.
  Do not restore over a running database or after subsequent sessions without
  a separate reviewed recovery plan.

## Verified recovery of account 377564

A production read-only check on Dec 31/Jan 1 found the exact reviewed
`stock-window-return-v1` transition, eleven unchanged pinned strategies,
two completed sessions ending 2026-12-30 and one waiting session. Cash and
equity were CNY 100,000; there were no positions or executions. Applying to
an isolated SQLite online copy and reopening it preserved the account ID,
all non-engine account fields, 3 sessions, 2 snapshots, 201,643 stored bars,
47 instrument rows, 1 signal and 1 order. The copy could process afterwards;
no session was run. Production was not changed. Waiting Yahoo market data
for December 31 remains a separate condition.
