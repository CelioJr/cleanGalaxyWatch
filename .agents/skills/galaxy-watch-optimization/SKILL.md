---
name: galaxy-watch-optimization
description: Guide a safe Galaxy Watch 4 inventory before planning battery and performance optimizations.
---

# Galaxy Watch Optimization

Read `GLOSSARY.md` and the project specification before advising changes to the watch. The CLI supports inventory, previews, configuration snapshots, approved group or single-package application, and rollback. Validation on the real watch is still pending.

1. Help the user pair the Galaxy Watch 4 over Wi-Fi ADB using [Samsung's instructions](https://developer.samsung.com/health/sensor/guide/connect-watch.html). Confirm that `adb devices -l` shows only the watch.
2. Run `python3 scripts/watchctl.py inspect` to see the model, build, and packages. Use `--json` only when local processing is needed.
3. If ADB is missing, more than one device is connected, the device is offline, or the model is not a Galaxy Watch 4, stop and explain the error. Do not guess which packages to disable.
4. After reviewing the inventory with the user, help them fill in a local candidate catalog with each package's function, reason, risk, and group. Run `python3 scripts/watchctl.py plan --catalog <local-catalog> --dispensable <function>` to preview only candidates associated with functions the user marked dispensable. Make sure no **essential function** is classified as dispensable. The preview from `apply --group <group>` lists all eligible candidates in the group and requires explicit approval before any write.
5. Treat raw output and the local catalog as user data. Do not publish device identifiers or complete inventories to GitHub.
6. Before the first application, run `python3 scripts/watchctl.py snapshot`. Confirm that the preview is for the same watch and that each package is associated with a **dispensable function**. The user must type the exact group name (or package name when using `--package`) to approve; do not enter this confirmation for them. If the build, system version, or variant changed after the snapshot, stop. Take a new inventory and plan, then create a snapshot in a different private directory before starting a session on that system version.
7. After each group, quickly check the **essential functions**: Samsung Health, heart rate, GPS, sync, notifications, and calls. If anything fails, stop and roll back recorded changes before continuing. An ADB error stops the group; the journal records each applied package and the attempt with an unconfirmed outcome so the user can see the partial state.
8. To undo one recorded change, run `python3 scripts/watchctl.py rollback --package <package>`. To restore all recorded changes, run `python3 scripts/watchctl.py rollback --all`. If ADB disconnected, reconnect before rollback: pair over Wi-Fi with `adb pair` if needed, run `adb connect` with the connection address, and confirm with `adb devices -l` that only the watch is connected. Rollback asks for confirmation before restoring a recorded operation; after a system update, it also asks for the exact package name. Do not declare a **validated profile** before testing on the real watch.
