# Pre-Refactor Restore Point

This directory contains a backup of the project as committed in Git `HEAD`
before the 2026-12-09 infrastructure refactor.

## Files

- `pre_refactor_2026-12-09.zip`: tracked project files from the original commit.
- `refactor_changes_2026-12-09.patch`: complete working-tree diff introduced by
  the refactor.

## Restore the original files

Review the patch first:

```powershell
git apply --stat .\backups\refactor_changes_2026-12-09.patch
git apply --check -R .\backups\refactor_changes_2026-12-09.patch
```

Reverse the refactor while preserving the backup files:

```powershell
git apply -R .\backups\refactor_changes_2026-12-09.patch
```

Alternatively, extract `pre_refactor_2026-12-09.zip` to a separate directory
and compare or copy individual files.

Do not overwrite `stocks.db`; it is an untracked local market-data cache and is
not part of the source snapshot.
