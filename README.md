# cleanGalaxyWatch

Tools for investigating Galaxy Watch 4 battery life and performance during workouts. The CLI supports inventory, candidate previews, configuration snapshots, approved group or single-package application, and individual or total rollback. Validation on the real watch is tracked in [issue #7](https://github.com/CelioJr/cleanGalaxyWatch/issues/7).

## Requirements

- macOS with Python 3.9 or newer.
- Android SDK Platform Tools (`adb`) on `PATH`.
- A Galaxy Watch 4 with wireless debugging enabled.

Samsung documents [wireless pairing](https://developer.samsung.com/health/sensor/guide/connect-watch.html). Connect the Mac and watch to the same network, enable Developer options and wireless debugging on the watch, then run `adb pair` with the address and pairing code shown on the watch. Run `adb connect` with the connection address, then confirm the connection with `adb devices -l`.

## Inventory

```sh
python3 scripts/watchctl.py inspect
```

For local JSON output:

```sh
python3 scripts/watchctl.py inspect --json
```

The command requires exactly one connected ADB device and confirms it is a Galaxy Watch 4 before reading its packages. It reports the model, Android version, build ID, a fingerprint derived from the Android ID, and packages enabled or disabled for the primary user. It does not change package state.

Inventory output may include the watch connection identifier. Do not publish raw output to the repository. If the model, version, or connection is unknown, stop before planning an optimization.

## Candidate preview

After reviewing the inventory, copy the [example catalog](examples/candidates.example.json) to `.local/candidates.json` and replace the fictional package with packages you have associated with a dispensable function. Each local catalog candidate must include `package`, `function`, `reason`, `risk` (`low`, `medium`, or `high`), and `group`. The example is not a validated Galaxy Watch 4 package list.

```sh
mkdir -p .local
cp examples/candidates.example.json .local/candidates.json
python3 scripts/watchctl.py plan --catalog .local/candidates.json --dispensable music
```

Repeat `--dispensable` for each function you do not use. The plan shows only enabled packages present in the catalog and associated with the selected functions. Essential functions such as health, heart rate, GPS, sync, notifications, calls, and updates cannot be marked dispensable by their reserved names. Packages in the Android, Google, Samsung, and Sec namespaces are excluded from candidate plans. Review each catalog association: an incorrect function name can still misclassify other packages. Keep the local catalog and raw output out of Git.

## Snapshot, application, and rollback

Create a configuration snapshot before making any changes:

```sh
python3 scripts/watchctl.py snapshot
```

The snapshot and journal are stored in `~/Library/Application Support/cleanGalaxyWatch`, outside the repository. The snapshot is never overwritten. After reviewing the plan, apply one group per stage:

```sh
python3 scripts/watchctl.py apply --catalog .local/candidates.json --dispensable music --group media
```

The CLI previews each candidate in the group, including its package, risk, and reason, then asks you to type the exact group name to approve it. After approval, it rechecks device identity and package state immediately before each write. If the state changed after the preview, it stops the group and records the conflict without treating that external change as a CLI operation. The example package is fictional; replace it with real candidates from your preview. To approve only one package, use `--package <package>` instead of `--group <group>`. Writes use only `pm disable-user --user 0`.

If a package operation fails, the group stops immediately. The journal records each completed package as `applied` and the uncertain attempt as `unconfirmed`; later packages are not attempted. Check the watch and roll back recorded changes before trying again.

After each group, quickly check Samsung Health, heart rate, GPS, sync, notifications, and calls on the watch. If an essential function fails, stop the optimization and roll back before proceeding.

To restore one package change:

```sh
python3 scripts/watchctl.py rollback --package com.example.music
```

To restore all recorded changes in reverse order:

```sh
python3 scripts/watchctl.py rollback --all
```

Total rollback previews the package list and asks you to type `ALL`. Each package that needs a write also requires its exact confirmation. The CLI only touches packages with recorded operations in the journal. If a package state diverged because of an external action, the CLI asks for specific approval before disabling it again. If the package is already in its previous state, the CLI records that no write was needed. The journal preserves application and rollback attempts whose outcomes could not be confirmed.

If ADB disconnects, reconnect the watch before rollback: run `adb pair` over Wi-Fi if needed, run `adb connect` with the current connection address, then confirm that `adb devices -l` shows only the watch. The Wi-Fi address may change, but the stable device fingerprint remains linked to the snapshot.

A system update or model variant change invalidates the session snapshot for new applications. `apply` refreshes the inventory and preview and refuses a different variant, Android version, or build. Run `inspect` and `plan` to review the updated system, then create a snapshot in a separate private directory for a new session; do not overwrite the old snapshot. For example, run `python3 scripts/watchctl.py snapshot --state-dir "$HOME/Library/Application Support/cleanGalaxyWatch/R870XXU2"` and pass that same `--state-dir` to `apply` and `rollback` in the new session. The old journal remains linked to the watch by its stable fingerprint and variant. To roll back an old operation after an update, confirm the exact package name before restoring it. A configuration snapshot covers only package states and changes made by the CLI; it is not a backup of personal data or apps.

## Development

```sh
python3 -m unittest discover -s tests
```

The tests exercise the CLI with simulated ADB and do not require a connected watch.
