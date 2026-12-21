#!/usr/bin/env python3
"""Inspect and cautiously change one Galaxy Watch package through ADB."""

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import watch_state
import reference_workout


WATCH4_MODELS = re.compile(r"SM-R(?:860|865|870|875|880|885|890|895)[A-Z]?")
PACKAGE_NAME = re.compile(r"(?:android|[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)+)")
ESSENTIAL_FUNCTIONS = {
    "health",
    "samsung-health",
    "heart-rate",
    "gps",
    "sync",
    "notifications",
    "calls",
    "updates",
}
PROTECTED_PACKAGE_PREFIXES = (
    "android.",
    "com.android.",
    "com.google.",
    "com.samsung.",
    "com.sec.",
)
PROTECTED_PACKAGE_NAMES = {"android"}
# These exact, owner-reviewed voice/payment packages may be previewed when explicitly selected.
# All other packages in protected namespaces remain excluded from candidate plans.
REVIEWED_SYSTEM_CANDIDATE_PACKAGES = {
    "com.samsung.android.bixby.agent",
    "com.samsung.android.bixby.wakeup",
    "com.google.android.wearable.assistant",
    "com.samsung.android.samsungpay.gear",
}
REVIEWED_CATALOG_MODEL = "SM-R860"
REVIEWED_CATALOG_BUILD = "BP2A.250325.020.R860XXS2JZG3"


class InspectError(Exception):
    pass


def adb(*args):
    try:
        result = subprocess.run(
            ["adb", *args], capture_output=True, text=True, timeout=15, check=False
        )
    except FileNotFoundError as error:
        raise InspectError("ADB was not found. Install Android SDK Platform Tools.") from error
    except subprocess.TimeoutExpired as error:
        raise InspectError("ADB did not respond within 15 seconds.") from error
    if result.returncode:
        detail = result.stderr.strip() or result.stdout.strip()
        raise InspectError(f"ADB command failed: {detail or 'no response'}")
    return result.stdout.strip()


def connected_watch():
    lines = adb("devices", "-l").splitlines()
    devices = []
    for line in lines:
        if not line.strip() or line.startswith("List of devices attached"):
            continue
        fields = line.split()
        if len(fields) < 2:
            raise InspectError(f"Invalid response from ADB devices: {line}")
        devices.append((fields[0], fields[1]))
    if not devices:
        raise InspectError("No ADB device is connected. Connect the watch over Wi-Fi.")
    if len(devices) != 1:
        raise InspectError("More than one ADB device is connected. Disconnect the others before inspecting.")
    serial, state = devices[0]
    if state != "device":
        raise InspectError(f"ADB device is unavailable ({state}). Reconnect the watch.")
    return serial


def property_value(serial, name):
    value = adb("-s", serial, "shell", "getprop", name)
    if not value:
        raise InspectError(f"The watch did not report {name}.")
    return value


def packages(serial, flag):
    output = adb("-s", serial, "shell", "pm", "list", "packages", "--user", "0", flag)
    names = set()
    for line in output.splitlines():
        if not line.startswith("package:"):
            raise InspectError(f"Invalid response from package manager: {line}")
        name = line.removeprefix("package:")
        if not PACKAGE_NAME.fullmatch(name):
            raise InspectError(f"Invalid package name: {name}")
        names.add(name)
    return names


def inspect():
    serial = connected_watch()
    model = property_value(serial, "ro.product.model")
    if not WATCH4_MODELS.fullmatch(model):
        raise InspectError(f"Incompatible model: {model}. This version supports the Galaxy Watch 4.")
    android_version = property_value(serial, "ro.build.version.release")
    build = property_value(serial, "ro.build.display.id")
    android_id = adb("-s", serial, "shell", "settings", "get", "secure", "android_id")
    if not re.fullmatch(r"[0-9a-fA-F]{1,16}", android_id):
        raise InspectError("The watch did not report a stable identifier; no changes are allowed.")
    fingerprint = hashlib.sha256(android_id.casefold().encode("ascii")).hexdigest()
    enabled = packages(serial, "-e")
    disabled = packages(serial, "-d")
    overlap = enabled & disabled
    if overlap:
        raise InspectError(f"Inconsistent package states: {', '.join(sorted(overlap))}")
    return {
        "device": {
            "serial": serial,
            "model": model,
            "android_version": android_version,
            "build": build,
            "device_fingerprint": fingerprint,
        },
        "packages": [
            {"name": name, "state": "enabled" if name in enabled else "disabled"}
            for name in sorted(enabled | disabled)
        ],
    }


def plan(catalog_path, dispensable):
    protected = {name for name in dispensable if name.casefold() in ESSENTIAL_FUNCTIONS}
    if protected:
        raise InspectError(f"An essential function cannot be marked dispensable: {', '.join(sorted(protected))}")
    inventory = inspect()
    try:
        catalog = json.loads(Path(catalog_path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise InspectError(f"Catalog is invalid or inaccessible: {error}") from error
    if not isinstance(catalog, dict) or not isinstance(catalog.get("candidates"), list):
        raise InspectError("Invalid catalog: expected an object with a 'candidates' list.")
    target = catalog.get("target")
    if target is not None:
        if (
            not isinstance(target, dict)
            or not isinstance(target.get("model"), str)
            or not isinstance(target.get("build"), str)
        ):
            raise InspectError("Invalid catalog: target scope must include a model and build.")
        if inventory["device"]["model"] != target["model"] or inventory["device"]["build"] != target["build"]:
            raise InspectError(
                f"Catalog is scoped to {target['model']} build {target['build']}; "
                "the connected watch does not match."
            )

    states = {item["name"]: item["state"] for item in inventory["packages"]}
    candidates = []
    seen = set()
    for item in catalog["candidates"]:
        if not isinstance(item, dict) or any(
            not isinstance(item.get(key), str) or not item[key].strip()
            for key in ("package", "function", "reason", "risk", "group")
        ):
            raise InspectError("Invalid catalog: incomplete candidate.")
        name = item["package"]
        if not PACKAGE_NAME.fullmatch(name) or item["risk"] not in {"low", "medium", "high"}:
            raise InspectError(f"Invalid catalog: unknown package or risk for {name}.")
        if name in seen:
            raise InspectError(f"Invalid catalog: duplicate package {name}.")
        seen.add(name)
        if (
            item["function"] not in dispensable
            or states.get(name) != "enabled"
            or name in PROTECTED_PACKAGE_NAMES
            or (
                name.startswith(PROTECTED_PACKAGE_PREFIXES)
                and not (
                    name in REVIEWED_SYSTEM_CANDIDATE_PACKAGES
                    and isinstance(target, dict)
                    and target.get("model") == REVIEWED_CATALOG_MODEL
                    and target.get("build") == REVIEWED_CATALOG_BUILD
                )
            )
        ):
            continue
        candidates.append(
            {
                "package": name,
                "function": item["function"],
                "reason": item["reason"],
                "risk": item["risk"],
                "group": item["group"],
                "state": "enabled",
                "operation": "disable-user",
                "reversal_after_snapshot": "enable",
            }
        )
    candidates.sort(key=lambda item: (item["group"], item["package"]))
    return {
        "device": inventory["device"],
        "dispensable_functions": sorted(dispensable),
        "candidates": candidates,
    }


def require_same_device(expected, actual):
    identity_fields = ("device_fingerprint", "model", "android_version", "build")
    if any(expected.get(field) != actual.get(field) for field in identity_fields):
        raise InspectError("The watch or build changed since the snapshot. Run a new inventory.")


def require_same_watch(expected, actual):
    identity_fields = ("device_fingerprint", "model")
    if any(expected.get(field) != actual.get(field) for field in identity_fields):
        raise InspectError("The connected watch does not match the snapshot; rollback stopped.")


def apply_candidates(args):
    preview = plan(args.catalog, set(args.dispensable))
    if args.group is not None:
        candidates = [item for item in preview["candidates"] if item["group"] == args.group]
        approval = args.group
        selection_description = f"group {args.group}"
    else:
        candidates = [item for item in preview["candidates"] if item["package"] == args.package]
        approval = args.package
        selection_description = f"package {args.package}"
    if not candidates:
        raise InspectError("Selection is not an enabled candidate in the current plan.")
    snapshot = watch_state.load_snapshot(args.state_dir)
    require_same_device(snapshot["device"], preview["device"])
    for candidate in candidates:
        if snapshot["packages"].get(candidate["package"]) != "enabled":
            raise InspectError(
                f"The snapshot does not record {candidate['package']} as enabled. "
                "External changes cannot be included in this plan."
            )
    journal = watch_state.load_journal(args.state_dir)
    unresolved = next(
        (
            entry
            for entry in reversed(journal)
            if entry.get("status") in {"pending", "unconfirmed", "rollback_pending", "rollback_unconfirmed"}
        ),
        None,
    )
    if unresolved is not None:
        raise InspectError(
            f"There is an unconfirmed operation for {unresolved.get('package', 'unknown package')}. "
            "Check the watch and run rollback before another application."
        )

    print(f"Preview for {preview['device']['model']} · build {preview['device']['build']}")
    print(f"Selection: {selection_description}")
    for candidate in candidates:
        print(
            f"  {candidate['package']} · enabled · risk: {candidate['risk']} · "
            f"{candidate['operation']}"
        )
        print(f"    {candidate['reason']}")
    print("Operation: disable-user --user 0; rollback: enable --user 0")
    try:
        confirmation = input(f"Type {approval} to approve: ")
    except EOFError as error:
        raise InspectError("Approval is missing; no changes were applied.") from error
    if confirmation != approval:
        raise InspectError("Approval does not match; no changes were applied.")

    active_entries = {}
    for candidate in candidates:
        name = candidate["package"]
        previous = next(
            (
                item
                for item in reversed(journal)
                if item.get("package") == name and item.get("status") != "restored"
            ),
            None,
        )
        if previous is not None:
            if previous.get("status") != "applied":
                raise InspectError(
                    f"There is an unconfirmed attempt for {name}; check the watch and run rollback."
                )
            active_entries[name] = previous

    approved_conflicts = set()
    for name, previous in active_entries.items():
        if previous.get("after_state", "disabled") == "enabled":
            raise InspectError(f"The active history for {name} does not allow another safe disable operation.")
        print(
            f"Conflict: {name} was disabled by the CLI but is enabled now. "
            "An external action may have changed the watch."
        )
        try:
            conflict_confirmation = input(f"Type {name} to disable it anyway: ")
        except EOFError as error:
            raise InspectError("Confirmation is missing; no changes were applied.") from error
        if conflict_confirmation != name:
            raise InspectError("Conflict was not approved; no changes were applied.")
        approved_conflicts.add(name)

    for candidate in candidates:
        name = candidate["package"]
        entry = {
            "package": name,
            "group": candidate["group"],
            "before_state": "enabled",
            "after_state": "disabled",
            "status": "pending",
            "started_at": watch_state.now(),
        }
        if name in approved_conflicts:
            entry["overwrote_external_change"] = True
        journal.append(entry)
        watch_state.save_journal(args.state_dir, journal)
        try:
            latest = inspect()
            require_same_device(preview["device"], latest["device"])
        except InspectError as error:
            entry["status"] = "unconfirmed"
            entry["error"] = f"Pre-write check failed: {error}"
            watch_state.save_journal(args.state_dir, journal)
            raise InspectError(
                f"Group stopped before writing {name}; check the watch and run rollback. {error}"
            ) from error
        latest_states = {item["name"]: item["state"] for item in latest["packages"]}
        if latest_states.get(name) != "enabled":
            entry["status"] = "external_conflict"
            entry["expected_state"] = "enabled"
            entry["observed_state"] = latest_states.get(name, "missing")
            entry["detected_at"] = watch_state.now()
            watch_state.save_journal(args.state_dir, journal)
            raise InspectError(
                f"Conflict: the state of {name} changed after preview and approval "
                f"({entry['observed_state']}); no write was made for this package."
            )
        try:
            adb("-s", preview["device"]["serial"], "shell", "pm", "disable-user", "--user", "0", name)
            if name not in packages(preview["device"]["serial"], "-d"):
                raise InspectError("ADB did not confirm the package disable operation.")
        except InspectError as error:
            entry["status"] = "unconfirmed"
            entry["error"] = str(error)
            watch_state.save_journal(args.state_dir, journal)
            raise InspectError(
                f"Group stopped after a failure on {name}; the attempt was recorded. "
                f"Change is unconfirmed: {error}. Check the watch and run rollback."
            ) from error
        entry["status"] = "applied"
        entry["finished_at"] = watch_state.now()
        watch_state.save_journal(args.state_dir, journal)
        print(f"Disabled: {name}. The local journal supports rollback.")


def rollback_one(args):
    snapshot = watch_state.load_snapshot(args.state_dir)
    journal = watch_state.load_journal(args.state_dir)
    entry = next(
        (
            item
            for item in reversed(journal)
            if item.get("package") == args.package
            and item.get("status")
            in {"pending", "applied", "unconfirmed", "rollback_pending", "rollback_unconfirmed"}
        ),
        None,
    )
    if entry is None:
        raise InspectError("No active recorded change exists for this package.")
    inventory = inspect()
    require_same_watch(snapshot["device"], inventory["device"])
    build_changed = any(
        snapshot["device"].get(field) != inventory["device"].get(field)
        for field in ("android_version", "build")
    )
    if snapshot["packages"].get(args.package) != "enabled":
        raise InspectError("The snapshot does not allow this package to be restored safely.")
    states = {item["name"]: item["state"] for item in inventory["packages"]}
    current = states.get(args.package)
    if current not in {"enabled", "disabled"}:
        raise InspectError("Package not found on the watch; rollback stopped.")
    before_state = entry.get("before_state", "enabled")
    after_state = entry.get("after_state", "disabled")
    if current == after_state:
        print(f"Rollback: {args.package} is {current}; the CLI recorded {after_state}.")
        print(f"Target state before the change: {before_state}.")
        if build_changed:
            print(
                f"The version or build changed since the snapshot: {snapshot['device'].get('build')} "
                f"→ {inventory['device'].get('build')}. Confirm rollback for this recorded operation."
            )
        try:
            confirmation = input(f"Type {args.package} to roll it back: ")
        except EOFError as error:
            raise InspectError("Confirmation is missing; no rollback was applied.") from error
        if confirmation != args.package:
            raise InspectError("Confirmation does not match the package; no rollback was applied.")
        entry["status"] = "rollback_pending"
        entry["rollback_started_at"] = watch_state.now()
        watch_state.save_journal(args.state_dir, journal)
        try:
            if before_state == "enabled":
                adb("-s", inventory["device"]["serial"], "shell", "pm", "enable", "--user", "0", args.package)
            elif before_state == "disabled":
                adb("-s", inventory["device"]["serial"], "shell", "pm", "disable-user", "--user", "0", args.package)
            else:
                raise InspectError("The recorded original state is unknown; rollback stopped.")
            expected_flag = "-e" if before_state == "enabled" else "-d"
            if args.package not in packages(inventory["device"]["serial"], expected_flag):
                raise InspectError("ADB did not confirm the package rollback.")
        except InspectError as error:
            entry["status"] = "rollback_unconfirmed"
            entry["rollback_error"] = str(error)
            watch_state.save_journal(args.state_dir, journal)
            raise InspectError(f"Rollback is unconfirmed: {error}. Reconnect and retry rollback.") from error
        entry.pop("rollback_error", None)
        entry["rollback_result"] = before_state
    elif current == before_state:
        print(
            f"Conflict resolved without a write: {args.package} was changed outside the CLI and is already "
            f"in the target state {before_state}."
        )
        entry["rollback_result"] = f"already {before_state}; no write needed"
    else:
        raise InspectError("Package state differs from the journal; rollback stopped.")
    entry["status"] = "restored"
    entry["restored_at"] = watch_state.now()
    watch_state.save_journal(args.state_dir, journal)
    print(f"Rolled back: {args.package}.")


def rollback_all(args):
    journal = watch_state.load_journal(args.state_dir)
    operations = [
        entry["package"]
        for entry in reversed(journal)
        if entry.get("status")
        in {"pending", "applied", "unconfirmed", "rollback_pending", "rollback_unconfirmed"}
        and isinstance(entry.get("package"), str)
    ]
    if not operations:
        raise InspectError("No active recorded changes exist for total rollback.")
    print(f"Total rollback preview: {len(operations)} recorded operation(s), in reverse order.")
    for name in operations:
        print(f"  {name}")
    try:
        confirmation = input("Type ALL to roll back all recorded changes: ")
    except EOFError as error:
        raise InspectError("Confirmation is missing; no rollback was applied.") from error
    if confirmation != "ALL":
        raise InspectError("Total rollback approval does not match; no rollback was applied.")
    failures = []
    failed_packages = set()
    for name in operations:
        if name in failed_packages:
            continue
        try:
            rollback_one(argparse.Namespace(package=name, state_dir=args.state_dir))
        except (InspectError, watch_state.StateError) as error:
            failures.append(f"{name}: {error}")
            failed_packages.add(name)
    if failures:
        raise InspectError("Total rollback is incomplete; reconnect ADB and retry. " + "; ".join(failures))


def main():
    parser = argparse.ArgumentParser(description="Safely inspect and optimize a Galaxy Watch 4")
    commands = parser.add_subparsers(dest="command", required=True)
    inspect_parser = commands.add_parser("inspect", help="Read device identity and packages without changing the watch")
    inspect_parser.add_argument("--json", action="store_true", help="Print JSON for local use")
    plan_parser = commands.add_parser("plan", help="Preview candidates without changing the watch")
    plan_parser.add_argument("--catalog", required=True, help="Reviewed local JSON catalog")
    plan_parser.add_argument(
        "--dispensable", action="append", required=True, help="Function you do not use; repeatable"
    )
    plan_parser.add_argument("--json", action="store_true", help="Print JSON for local use")
    snapshot_parser = commands.add_parser("snapshot", help="Save state before the first change")
    snapshot_parser.add_argument(
        "--state-dir", type=Path, default=watch_state.DEFAULT_STATE_DIR, help="Private state directory on the Mac"
    )
    apply_parser = commands.add_parser("apply", help="Disable approved candidates")
    apply_parser.add_argument("--catalog", required=True, help="Reviewed local JSON catalog")
    apply_parser.add_argument("--dispensable", action="append", required=True)
    apply_selection = apply_parser.add_mutually_exclusive_group(required=True)
    apply_selection.add_argument("--group", help="Apply all approved candidates in a group")
    apply_selection.add_argument("--package", help="Apply only one approved candidate")
    apply_parser.add_argument("--state-dir", type=Path, default=watch_state.DEFAULT_STATE_DIR)
    rollback_parser = commands.add_parser("rollback", help="Roll back recorded changes")
    rollback_selection = rollback_parser.add_mutually_exclusive_group(required=True)
    rollback_selection.add_argument("--package", help="Roll back a recorded change for this package")
    rollback_selection.add_argument("--all", action="store_true", help="Roll back all recorded changes")
    rollback_parser.add_argument("--state-dir", type=Path, default=watch_state.DEFAULT_STATE_DIR)
    measurement_parser = commands.add_parser("measure", help="Record or compare reference-workout measurements")
    measurement_commands = measurement_parser.add_subparsers(dest="measurement_command", required=True)
    record_parser = measurement_commands.add_parser("record", help="Record one 30-minute reference workout")
    record_parser.add_argument("--phase", choices=("before", "after"), required=True)
    record_parser.add_argument("--state-dir", type=Path, default=watch_state.DEFAULT_STATE_DIR)
    compare_parser = measurement_commands.add_parser("compare", help="Compare two before and two after workouts")
    compare_parser.add_argument("--state-dir", type=Path, default=watch_state.DEFAULT_STATE_DIR)
    compare_parser.add_argument("--json", action="store_true", help="Print the comparison report as JSON")
    args = parser.parse_args()

    try:
        if args.command == "snapshot":
            path = watch_state.create_snapshot(args.state_dir, inspect())
            print(f"Configuration snapshot saved at {path}.")
            return 0
        if args.command == "apply":
            apply_candidates(args)
            return 0
        if args.command == "rollback":
            rollback_all(args) if args.all else rollback_one(args)
            return 0
        if args.command == "measure":
            if args.measurement_command == "record":
                reference_workout.record_measurement(args.state_dir, args.phase, inspect()["device"])
                return 0
            report, path = reference_workout.compare_measurements(args.state_dir)
            if args.json:
                print(json.dumps(report, ensure_ascii=False, indent=2))
            else:
                print(reference_workout.format_report(report))
                print(f"Private comparison report saved at {path}.")
            return 0
        result = inspect() if args.command == "inspect" else plan(args.catalog, set(args.dispensable))
    except (InspectError, watch_state.StateError, reference_workout.MeasurementError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif args.command == "inspect":
        device = result["device"]
        print(f"Galaxy Watch 4: {device['model']} ({device['serial']})")
        print(f"Android {device['android_version']} · build {device['build']}")
        print(f"Packages: {len(result['packages'])}")
        for package in result["packages"]:
            print(f"  {package['state']:8} {package['name']}")
    else:
        device = result["device"]
        print(f"Plan for {device['model']} ({device['serial']}) · build {device['build']}")
        print(f"Dispensable functions: {', '.join(result['dispensable_functions'])}")
        if not result["candidates"]:
            print("No enabled candidates found in the catalog.")
        for item in result["candidates"]:
            print(
                f"[{item['group']}] {item['package']} · {item['state']} · "
                f"risk {item['risk']} · {item['operation']} "
                f"(rollback after snapshot: {item['reversal_after_snapshot']})"
            )
            print(f"  {item['reason']}")
        print("Read-only preview. No changes were applied.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
