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

Repeat `--dispensable` for each function you do not use. The plan shows only enabled packages present in the catalog and associated with the selected functions. Essential functions such as health, heart rate, GPS, sync, notifications, calls, and updates cannot be marked dispensable by their reserved names. Packages in the Android, Google, Samsung, and Sec namespaces are excluded from candidate plans except for the four exact owner-reviewed packages in the SM-R860 catalog below. Review each catalog association: an incorrect function name can still misclassify other packages. Keep personal local catalogs and raw output out of Git.

### Reviewed candidates for one SM-R860 build

[`examples/candidates.sm-r860-reviewed.json`](examples/candidates.sm-r860-reviewed.json) records four owner-reviewed candidate associations from the owner's read-only inventory for Galaxy Watch 4 model `SM-R860`, build `BP2A.250325.020.R860XXS2JZG3`. It is a maintained candidate catalog, not a raw inventory, a validated profile, or proof of battery improvement. Samsung Internet was absent from the reviewed inventory and is not listed. Package references include the archived [Galaxy Watch 4 removal script](https://github.com/doubleangels/galaxywatch4/blob/main/remove_bloat.sh) and the [DroidWin system-app guide](https://droidwin.com/how-to-disable-enable-system-apps-in-galaxy-watch-4/); these sources identify packages but do not establish safety or battery gains. [Google Play currently lists `com.google.android.wearable.assistant` as Google Gemini on Wear OS](https://play.google.com/store/apps/details?id=com.google.android.wearable.assistant), so confirm Gemini is also unused before considering that candidate. Google's [Wear OS Gemini announcement](https://blog.google/products-and-platforms/platforms/wear-os/gemini-wear-os-watches/) describes the voice assistant rollout.

First verify the live `inspect` output matches the catalog's model and build, then record two baseline reference workouts. Preview the catalog and review every reason and high-risk label:

```sh
python3 scripts/watchctl.py measure record --phase before
python3 scripts/watchctl.py measure record --phase before
python3 scripts/watchctl.py plan --catalog examples/candidates.sm-r860-reviewed.json \
  --dispensable bixby --dispensable google-assistant --dispensable payments
```

The CLI permits only these four exact packages through the Google/Samsung namespace filter; other packages in protected namespaces remain excluded. Each candidate still requires its function to be explicitly selected. If the live plan is correct, create a configuration snapshot and apply only one group at a time, reviewing the plan and checking essential functions after every group. The group order is `01-bixby-wakeup`, `02-bixby-agent`, `03-google-assistant`, then `04-samsung-pay`. `apply` still requires the exact group confirmation. Record two after measurements and compare them with `measure compare`; no battery gain is guaranteed.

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

## Reference-workout measurements

Record two measurements before applying an optimization and two after applying the groups you want to evaluate. Each record is tied to the watch identity, Android version, and build from a read-only ADB inventory.

```sh
python3 scripts/watchctl.py measure record --phase before
```

Run the command twice with `--phase before`, then twice with `--phase after`. Each run guides you through the 30-minute duration, workout conditions, starting and ending battery percentage, a 1-to-5 responsiveness score and notes, and checks for Samsung Health workout recording, heart rate, GPS, phone sync, notifications, calls, and watch update availability. Keep the activity and settings consistent across all four measurements.

Compare the records after all four workouts:

```sh
python3 scripts/watchctl.py measure compare
python3 scripts/watchctl.py measure compare --json
```

The comparison reports average battery drain and responsiveness changes separately. If a sample is missing, the report identifies the missing count and can show an observed change from the available samples, marked as an incomplete sample. If either phase has no samples, it reports that measure as missing data. It rejects comparisons with different workout conditions, watch identity, model, Android version, or build. A profile is marked validated only when all essential-function checks pass, at least one measure improves, and neither battery drain nor responsiveness regresses. Missing data, an essential-function failure, no measurable gain, or mixed results cannot validate a profile.

Raw measurements and comparison reports are saved as `measurements.json` and `comparison.json` in the private state directory. The default directory is `~/Library/Application Support/cleanGalaxyWatch`, outside the repository; both the directory and reports use private permissions. Keep any custom `--state-dir` outside Git or under the ignored `.local/` directory. Do not publish raw reports or watch identifiers.

## Development

```sh
python3 -m unittest discover -s tests
```

The tests exercise the CLI with simulated ADB and do not require a connected watch.
