"""Record private reference-workout measurements and compare their results."""

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path


REQUIRED_MEASUREMENTS_PER_PHASE = 2
REFERENCE_DURATION_MINUTES = 30
DEVICE_IDENTITY_FIELDS = ("device_fingerprint", "model", "android_version", "build")
ESSENTIAL_CHECKS = (
    ("samsung_health", "Samsung Health workout recording"),
    ("heart_rate", "Heart rate recording"),
    ("gps", "GPS recording"),
    ("sync", "Phone sync"),
    ("notifications", "Notifications"),
    ("calls", "Calls"),
    ("updates", "Watch update availability"),
)


class MeasurementError(Exception):
    pass


def now():
    return datetime.now(timezone.utc).isoformat()


def report_path(state_dir, name):
    return Path(state_dir) / name


def ensure_private_directory(directory):
    directory = Path(directory)
    try:
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(directory, 0o700)
    except OSError as error:
        raise MeasurementError(f"Could not create private report directory: {error}") from error
    return directory


def load_measurements(directory):
    path = report_path(directory, "measurements.json")
    if not path.exists():
        return {"schema": 1, "measurements": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise MeasurementError(f"Measurement report is invalid at {path}: {error}") from error
    if (
        not isinstance(data, dict)
        or data.get("schema") != 1
        or not isinstance(data.get("measurements"), list)
        or any(not isinstance(item, dict) for item in data["measurements"])
    ):
        raise MeasurementError(f"Measurement report has an unsupported format at {path}.")
    return data


def save_json(directory, name, data):
    directory = ensure_private_directory(directory)
    destination = report_path(directory, name)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=directory, prefix=f".{name}-", delete=False
        ) as file:
            temporary = Path(file.name)
            os.chmod(temporary, 0o600)
            json.dump(data, file, ensure_ascii=False, indent=2)
            file.write("\n")
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, destination)
    except OSError as error:
        raise MeasurementError(f"Could not save private report at {destination}: {error}") from error
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return destination


def ask(prompt):
    try:
        return input(prompt).strip()
    except EOFError as error:
        raise MeasurementError("Input ended before the measurement was complete; nothing was saved.") from error


def ask_integer(prompt, minimum, maximum):
    value = ask(prompt)
    try:
        number = int(value)
    except ValueError as error:
        raise MeasurementError(f"Enter a whole number from {minimum} to {maximum}.") from error
    if not minimum <= number <= maximum:
        raise MeasurementError(f"Value must be from {minimum} to {maximum}.")
    return number


def ask_yes_no(prompt):
    value = ask(prompt).casefold()
    if value in {"yes", "y"}:
        return True
    if value in {"no", "n"}:
        return False
    raise MeasurementError("Answer each essential-function check with yes or no.")


def record_measurement(directory, phase, device):
    data = load_measurements(directory)
    existing = [item for item in data["measurements"] if item.get("phase") == phase]
    if len(existing) >= REQUIRED_MEASUREMENTS_PER_PHASE:
        raise MeasurementError(f"Two {phase} measurements are already recorded.")
    if phase not in {"before", "after"}:
        raise MeasurementError("Measurement phase must be before or after.")
    if any(not device.get(field) for field in DEVICE_IDENTITY_FIELDS):
        raise MeasurementError("The watch did not report a complete identity for this measurement.")

    print("Record one 30-minute Samsung Health reference workout.")
    print("Keep the activity and workout settings consistent across all four measurements.")
    duration = ask_integer("Workout duration in minutes: ", 1, 180)
    if duration != REFERENCE_DURATION_MINUTES:
        raise MeasurementError("Reference-workout measurements must last exactly 30 minutes.")
    conditions = ask("Workout conditions (activity, location, GPS, heart rate, and display settings): ")
    if not conditions:
        raise MeasurementError("Workout conditions are required.")
    battery_start = ask_integer("Battery at workout start (0-100%): ", 0, 100)
    battery_end = ask_integer("Battery at workout end (0-100%): ", 0, 100)
    if battery_end > battery_start:
        raise MeasurementError("Ending battery cannot be higher than starting battery for this workout.")
    responsiveness_score = ask_integer("Responsiveness score (1 = very sluggish, 5 = very responsive): ", 1, 5)
    responsiveness_notes = ask("Observed responsiveness notes: ")
    if not responsiveness_notes:
        raise MeasurementError("Observed responsiveness notes are required.")

    essential_checks = {
        key: ask_yes_no(f"Did {label} work during this measurement? [yes/no]: ")
        for key, label in ESSENTIAL_CHECKS
    }
    measurement = {
        "id": f"{phase}-{len(existing) + 1}",
        "phase": phase,
        "recorded_at": now(),
        "duration_minutes": duration,
        "conditions": conditions,
        "battery_start_percent": battery_start,
        "battery_end_percent": battery_end,
        "battery_drain_percent": battery_start - battery_end,
        "responsiveness_score": responsiveness_score,
        "observed_responsiveness": responsiveness_notes,
        "essential_checks": essential_checks,
        "device": {field: device[field] for field in DEVICE_IDENTITY_FIELDS},
    }
    data["measurements"].append(measurement)
    path = save_json(directory, "measurements.json", data)
    print(f"Recorded {phase} measurement {len(existing) + 1} of 2. Private data saved to {path}.")
    return measurement


def normalized_conditions(value):
    return " ".join(value.casefold().split())


def average(items, key):
    if not items:
        return None
    return sum(item[key] for item in items) / len(items)


def measured_change(before_value, after_value, lower_is_better=False):
    if before_value is None or after_value is None:
        return None, "missing_data"
    change = before_value - after_value if lower_is_better else after_value - before_value
    result = "gain" if change > 0 else "loss" if change < 0 else "no_change"
    return round(change, 2), result


def display_number(value):
    return f"{value:g}"


def compare_measurements(directory):
    data = load_measurements(directory)
    measurements = data["measurements"]
    if any(item.get("phase") not in {"before", "after"} for item in measurements):
        raise MeasurementError("Measurement report contains an invalid phase.")
    before = [item for item in measurements if item.get("phase") == "before"]
    after = [item for item in measurements if item.get("phase") == "after"]
    for item in measurements:
        if (
            not isinstance(item.get("battery_drain_percent"), int)
            or not 0 <= item["battery_drain_percent"] <= 100
            or not isinstance(item.get("responsiveness_score"), int)
            or not 1 <= item["responsiveness_score"] <= 5
            or not isinstance(item.get("essential_checks"), dict)
            or not isinstance(item.get("conditions"), str)
            or not item["conditions"].strip()
            or not isinstance(item.get("duration_minutes"), int)
            or not isinstance(item.get("device"), dict)
            or not isinstance(item.get("id"), str)
            or not isinstance(item.get("observed_responsiveness"), str)
            or not item["observed_responsiveness"].strip()
        ):
            raise MeasurementError("Measurement report contains an incomplete or invalid record.")
        checks = item["essential_checks"]
        identity = item["device"]
        if (
            any(not isinstance(checks.get(key), bool) for key, _ in ESSENTIAL_CHECKS)
            or any(not isinstance(identity.get(field), str) or not identity[field] for field in DEVICE_IDENTITY_FIELDS)
        ):
            raise MeasurementError("Measurement report contains incomplete essential checks or watch identity.")
    if len(before) > REQUIRED_MEASUREMENTS_PER_PHASE or len(after) > REQUIRED_MEASUREMENTS_PER_PHASE:
        raise MeasurementError("Measurement report contains more than two samples for a phase.")
    all_measurements = before + after
    if any(item.get("duration_minutes") != REFERENCE_DURATION_MINUTES for item in all_measurements):
        raise MeasurementError("Measurements are incompatible: all workouts must last 30 minutes.")
    conditions = [normalized_conditions(item["conditions"]) for item in all_measurements]
    if conditions and any(value != conditions[0] for value in conditions[1:]):
        raise MeasurementError("Measurements are incompatible: workout conditions differ.")
    identities = [tuple(item["device"][field] for field in DEVICE_IDENTITY_FIELDS) for item in all_measurements]
    if identities and any(value != identities[0] for value in identities[1:]):
        raise MeasurementError("Measurements are incompatible: watch model, version, build, or identity differ.")
    if len(before) != REQUIRED_MEASUREMENTS_PER_PHASE or len(after) != REQUIRED_MEASUREMENTS_PER_PHASE:
        before_battery = average(before, "battery_drain_percent")
        after_battery = average(after, "battery_drain_percent")
        battery_gain, battery_result = measured_change(before_battery, after_battery, lower_is_better=True)
        before_responsiveness = average(before, "responsiveness_score")
        after_responsiveness = average(after, "responsiveness_score")
        responsiveness_gain, responsiveness_result = measured_change(
            before_responsiveness, after_responsiveness
        )
        missing_data = {
            "before": max(0, REQUIRED_MEASUREMENTS_PER_PHASE - len(before)),
            "after": max(0, REQUIRED_MEASUREMENTS_PER_PHASE - len(after)),
        }
        known_failures = [
            {"measurement_id": item.get("id", "unknown"), "function": key, "label": label}
            for item in before + after
            for key, label in ESSENTIAL_CHECKS
            if item.get("essential_checks", {}).get(key) is False
        ]
        report = {
            "schema": 1,
            "generated_at": now(),
            "status": "incomplete_data",
            "sample_counts": {"before": len(before), "after": len(after)},
            "missing_data": missing_data,
            "battery": {
                "result": battery_result,
                "before_average_drain_percent": (
                    round(before_battery, 2) if before_battery is not None else None
                ),
                "after_average_drain_percent": (
                    round(after_battery, 2) if after_battery is not None else None
                ),
                "gain_percentage_points": battery_gain,
            },
            "responsiveness": {
                "result": responsiveness_result,
                "before_average_score": (
                    round(before_responsiveness, 2) if before_responsiveness is not None else None
                ),
                "after_average_score": (
                    round(after_responsiveness, 2) if after_responsiveness is not None else None
                ),
                "score_gain": responsiveness_gain,
            },
            "essential_functions_passed": False if known_failures else None,
            "essential_function_failures": known_failures,
            "profile_validated": False,
            "profile_status": "not_validated_missing_data",
        }
        save_json(directory, "comparison.json", report)
        return report, report_path(directory, "comparison.json")

    before_battery = sum(item["battery_drain_percent"] for item in before) / 2
    after_battery = sum(item["battery_drain_percent"] for item in after) / 2
    battery_gain = before_battery - after_battery
    before_responsiveness = sum(item["responsiveness_score"] for item in before) / 2
    after_responsiveness = sum(item["responsiveness_score"] for item in after) / 2
    responsiveness_gain = after_responsiveness - before_responsiveness
    failures = [
        {"measurement_id": item["id"], "function": key, "label": label}
        for item in all_measurements
        for key, label in ESSENTIAL_CHECKS
        if item.get("essential_checks", {}).get(key) is not True
    ]
    essential_functions_passed = not failures
    has_gain = battery_gain > 0 or responsiveness_gain > 0
    has_loss = battery_gain < 0 or responsiveness_gain < 0
    profile_validated = essential_functions_passed and has_gain and not has_loss
    if not essential_functions_passed:
        profile_status = "not_validated_essential_function_failed"
    elif not has_gain:
        profile_status = "not_validated_no_measurable_gain"
    elif has_loss:
        profile_status = "not_validated_mixed_results"
    else:
        profile_status = "validated"

    report = {
        "schema": 1,
        "generated_at": now(),
        "status": "complete",
        "sample_counts": {"before": len(before), "after": len(after)},
        "conditions": all_measurements[0]["conditions"],
        "device": all_measurements[0]["device"],
        "battery": {
            "before_average_drain_percent": round(before_battery, 2),
            "after_average_drain_percent": round(after_battery, 2),
            "gain_percentage_points": round(battery_gain, 2),
            "result": "gain" if battery_gain > 0 else "loss" if battery_gain < 0 else "no_change",
        },
        "responsiveness": {
            "before_average_score": round(before_responsiveness, 2),
            "after_average_score": round(after_responsiveness, 2),
            "score_gain": round(responsiveness_gain, 2),
            "result": "gain" if responsiveness_gain > 0 else "loss" if responsiveness_gain < 0 else "no_change",
            "before_observations": [item["observed_responsiveness"] for item in before],
            "after_observations": [item["observed_responsiveness"] for item in after],
        },
        "essential_functions_passed": essential_functions_passed,
        "essential_function_failures": failures,
        "profile_validated": profile_validated,
        "profile_status": profile_status,
    }
    path = save_json(directory, "comparison.json", report)
    return report, path


def format_report(report):
    if report["status"] == "incomplete_data":
        missing = report["missing_data"]
        lines = [
            "Reference-workout comparison",
            f"Missing data: {missing['before']} before and {missing['after']} after measurement(s).",
        ]
        for label, metric, before_key, after_key, change_key, unit in (
            (
                "Battery drain", report["battery"], "before_average_drain_percent",
                "after_average_drain_percent", "gain_percentage_points", "percentage points",
            ),
            (
                "Responsiveness", report["responsiveness"], "before_average_score",
                "after_average_score", "score_gain", "points",
            ),
        ):
            if metric["result"] == "missing_data":
                lines.append(f"{label} change: missing data for one or both phases.")
                continue
            change = metric[change_key]
            change_text = (
                "no change"
                if metric["result"] == "no_change"
                else f"{metric['result']} {display_number(abs(change))} {unit}"
            )
            lines.append(
                f"Observed {label.lower()}: {display_number(metric[before_key])} before, "
                f"{display_number(metric[after_key])} after; "
                f"{change_text} (incomplete sample)."
            )
        lines.append("Profile status: not validated (missing data).")
        return "\n".join(lines)
    battery = report["battery"]
    responsiveness = report["responsiveness"]
    battery_change = battery["gain_percentage_points"]
    battery_result = battery["result"].replace("no_change", "no change")
    battery_change_text = (
        "no change"
        if battery_result == "no change"
        else f"{battery_result} {display_number(abs(battery_change))} percentage points"
    )
    responsiveness_change = responsiveness["score_gain"]
    responsiveness_result = responsiveness["result"].replace("no_change", "no change")
    responsiveness_change_text = (
        "no change"
        if responsiveness_result == "no change"
        else f"score {responsiveness_result} {display_number(abs(responsiveness_change))} points"
    )
    profile_status = {
        "validated": "validated",
        "not_validated_essential_function_failed": "not validated (an essential function failed)",
        "not_validated_no_measurable_gain": "not validated (no measurable gain)",
        "not_validated_mixed_results": "not validated (measured results include a loss)",
    }[report["profile_status"]]
    lines = [
        "Reference-workout comparison",
        f"Samples: {report['sample_counts']['before']} before, {report['sample_counts']['after']} after",
        f"Battery drain: {display_number(battery['before_average_drain_percent'])}% before, "
        f"{display_number(battery['after_average_drain_percent'])}% after; {battery_change_text}.",
        f"Responsiveness: {display_number(responsiveness['before_average_score'])}/5 before, "
        f"{display_number(responsiveness['after_average_score'])}/5 after; {responsiveness_change_text}.",
        f"Essential functions passed: {'yes' if report['essential_functions_passed'] else 'no'}.",
        f"Profile status: {profile_status}.",
    ]
    if report["essential_function_failures"]:
        lines.append("Failed checks: " + ", ".join(item["label"] for item in report["essential_function_failures"]))
    return "\n".join(lines)
