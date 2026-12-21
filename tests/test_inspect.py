import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts" / "watchctl.py"


FAKE_ADB = """#!{python}
import json
import os
import sys
from pathlib import Path

args = sys.argv[1:]
with open(os.environ["FAKE_ADB_LOG"], "a", encoding="utf-8") as log:
    log.write(" ".join(args) + "\\n")

if args == ["devices", "-l"]:
    print(os.environ["FAKE_DEVICES"])
elif len(args) >= 5 and args[:3] == ["-s", os.environ.get("FAKE_SERIAL", "watch-1"), "shell"]:
    command = args[3:]
    state_path = os.environ.get("FAKE_STATE_PATH")
    state = json.loads(Path(state_path).read_text()) if state_path else {{
        "android": "enabled",
        "com.samsung.health": "enabled",
        "com.example.music": "enabled",
        "com.example.unused": "disabled",
    }}
    if command[:1] == ["getprop"]:
        values = {{
            "ro.product.model": os.environ.get("FAKE_MODEL", "SM-R870"),
            "ro.build.version.release": os.environ.get("FAKE_ANDROID_VERSION", "13"),
            "ro.build.display.id": os.environ.get("FAKE_BUILD", "R870XXU1"),
        }}
        print(values.get(command[1], ""))
    elif command == ["settings", "get", "secure", "android_id"]:
        print(os.environ.get("FAKE_ANDROID_ID", "0123456789abcdef"))
    elif command == ["pm", "list", "packages", "--user", "0", "-e"]:
        package = os.environ.get("FAKE_EXTERNAL_CHANGE_ON_ENABLED_CHECK")
        if package:
            counter_path = Path(os.environ["FAKE_EXTERNAL_CHECK_COUNTER"])
            count = int(counter_path.read_text()) if counter_path.exists() else 0
            count += 1
            counter_path.write_text(str(count))
            if count == int(os.environ.get("FAKE_EXTERNAL_CHANGE_AT_ENABLED_CHECK", "2")):
                state[package] = "disabled"
                Path(state_path).write_text(json.dumps(state))
        print("\\n".join("package:" + name for name, value in state.items() if value == "enabled"))
    elif command == ["pm", "list", "packages", "--user", "0", "-d"]:
        print("\\n".join("package:" + name for name, value in state.items() if value == "disabled"))
    elif len(command) == 5 and command[:4] == ["pm", "disable-user", "--user", "0"]:
        state[command[4]] = "disabled"
        Path(state_path).write_text(json.dumps(state))
        if os.environ.get("FAKE_DISABLE_FAIL") or os.environ.get("FAKE_DISABLE_FAIL_PACKAGE") == command[4]:
            print("connection lost", file=sys.stderr)
            sys.exit(1)
        print("new state: disabled-user")
    elif len(command) == 5 and command[:4] == ["pm", "enable", "--user", "0"]:
        state[command[4]] = "enabled"
        Path(state_path).write_text(json.dumps(state))
        if os.environ.get("FAKE_ENABLE_FAIL"):
            print("connection lost", file=sys.stderr)
            sys.exit(1)
        print("new state: enabled")
    else:
        sys.exit(2)
else:
    sys.exit(2)
"""


class InspectCliTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        temp = Path(self.temp.name)
        adb = temp / "adb"
        adb.write_text(FAKE_ADB.format(python=sys.executable), encoding="utf-8")
        adb.chmod(0o755)
        self.log = temp / "adb.log"
        self.env = os.environ.copy()
        self.env.update(
            {
                "PATH": f"{temp}:{self.env.get('PATH', '')}",
                "FAKE_ADB_LOG": str(self.log),
                "FAKE_DEVICES": "List of devices attached\nwatch-1 device product:watch model:SM-R870",
            }
        )

    def run_inspect(self):
        return subprocess.run(
            [sys.executable, str(CLI), "inspect", "--json"],
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
        )

    def prepare_change(self):
        temp = Path(self.temp.name)
        state_dir = temp / "private-state"
        watch_state = temp / "watch-state.json"
        watch_state.write_text(
            json.dumps({"android": "enabled", "com.samsung.health": "enabled", "com.example.music": "enabled"}),
            encoding="utf-8",
        )
        self.env["FAKE_STATE_PATH"] = str(watch_state)
        catalog = temp / "candidates.json"
        catalog.write_text(
            json.dumps(
                {
                    "candidates": [
                        {
                            "package": "com.example.music",
                            "function": "music",
                            "reason": "I do not use music on the watch",
                            "risk": "low",
                            "group": "media",
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        return state_dir, watch_state, catalog

    def run_cli(self, *arguments, answer=None):
        return subprocess.run(
            [sys.executable, str(CLI), *arguments],
            env=self.env,
            input=answer,
            capture_output=True,
            text=True,
            check=False,
        )

    def record_reference_measurement(
        self,
        state_dir,
        phase,
        battery_start,
        battery_end,
        responsiveness_score,
        conditions="indoor treadmill; heart rate on; GPS off; brightness 40%",
        essential_checks=None,
    ):
        essential_checks = essential_checks or [True] * 7
        answers = [
            "30",
            conditions,
            str(battery_start),
            str(battery_end),
            str(responsiveness_score),
            "Touch response was recorded during the workout.",
            *["yes" if passed else "no" for passed in essential_checks],
        ]
        return self.run_cli(
            "measure", "record", "--phase", phase, "--state-dir", str(state_dir),
            answer="\n".join(answers) + "\n",
        )

    def prepare_applied_change(self):
        state_dir, watch_state, catalog = self.prepare_change()
        snapshot = self.run_cli("snapshot", "--state-dir", str(state_dir))
        self.assertEqual(snapshot.returncode, 0, snapshot.stderr)
        applied = self.run_cli(
            "apply", "--state-dir", str(state_dir), "--catalog", str(catalog),
            "--dispensable", "music", "--package", "com.example.music",
            answer="com.example.music\n",
        )
        self.assertEqual(applied.returncode, 0, applied.stderr)
        return state_dir, watch_state

    def prepare_two_package_group(self):
        state_dir, watch_state, catalog = self.prepare_change()
        device_state = json.loads(watch_state.read_text(encoding="utf-8"))
        device_state["com.example.podcast"] = "enabled"
        device_state["com.example.audiobook"] = "enabled"
        watch_state.write_text(json.dumps(device_state), encoding="utf-8")
        catalog_data = json.loads(catalog.read_text(encoding="utf-8"))
        catalog_data["candidates"].append(
            {
                "package": "com.example.podcast",
                "function": "podcasts",
                "reason": "I do not use podcasts on the watch",
                "risk": "medium",
                "group": "media",
            }
        )
        catalog.write_text(json.dumps(catalog_data), encoding="utf-8")
        return state_dir, watch_state, catalog

    def test_user_can_inventory_watch_without_writing_to_it(self):
        result = self.run_inspect()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            json.loads(result.stdout),
            {
                "device": {
                    "serial": "watch-1",
                    "model": "SM-R870",
                    "android_version": "13",
                    "build": "R870XXU1",
                    "device_fingerprint": "9f9f5111f7b27a781f1f1ddde5ebc2dd2b796bfc7365c9c28b548e564176929f",
                },
                "packages": [
                    {"name": "android", "state": "enabled"},
                    {"name": "com.example.music", "state": "enabled"},
                    {"name": "com.example.unused", "state": "disabled"},
                    {"name": "com.samsung.health", "state": "enabled"},
                ],
            },
        )
        self.assertEqual(
            self.log.read_text(encoding="utf-8").splitlines(),
            [
                "devices -l",
                "-s watch-1 shell getprop ro.product.model",
                "-s watch-1 shell getprop ro.build.version.release",
                "-s watch-1 shell getprop ro.build.display.id",
                "-s watch-1 shell settings get secure android_id",
                "-s watch-1 shell pm list packages --user 0 -e",
                "-s watch-1 shell pm list packages --user 0 -d",
            ],
        )

    def test_missing_adb_has_an_actionable_error(self):
        empty_path = Path(self.temp.name) / "empty"
        empty_path.mkdir()
        self.env["PATH"] = str(empty_path)

        result = self.run_inspect()

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("ADB was not found", result.stderr)

    def test_multiple_devices_are_rejected_before_reading_properties(self):
        self.env["FAKE_DEVICES"] += "\nphone-1 device product:phone"

        result = self.run_inspect()

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("More than one ADB device", result.stderr)
        self.assertEqual(self.log.read_text(encoding="utf-8").splitlines(), ["devices -l"])

    def test_other_watch_model_is_rejected_before_listing_packages(self):
        self.env["FAKE_MODEL"] = "SM-R900"

        result = self.run_inspect()

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Incompatible model", result.stderr)
        self.assertNotIn("pm list packages", self.log.read_text(encoding="utf-8"))

    def test_plan_only_proposes_enabled_packages_for_selected_functions(self):
        catalog = Path(self.temp.name) / "candidates.json"
        catalog.write_text(
            json.dumps(
                {
                    "candidates": [
                        {
                            "package": "com.example.music",
                            "function": "music",
                            "reason": "Unused music app",
                            "risk": "low",
                            "group": "media",
                        },
                        {
                            "package": "com.samsung.health",
                            "function": "health",
                            "reason": "Essential service",
                            "risk": "high",
                            "group": "core",
                        },
                        {
                            "package": "com.example.unused",
                            "function": "music",
                            "reason": "Already disabled",
                            "risk": "low",
                            "group": "media",
                        },
                        {
                            "package": "com.example.absent",
                            "function": "music",
                            "reason": "Not installed",
                            "risk": "low",
                            "group": "media",
                        },
                    ]
                }
            ),
            encoding="utf-8",
        )

        result = subprocess.run(
            [
                sys.executable,
                str(CLI),
                "plan",
                "--catalog",
                str(catalog),
                "--dispensable",
                "music",
                "--json",
            ],
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            json.loads(result.stdout),
            {
                "device": {
                    "serial": "watch-1",
                    "model": "SM-R870",
                    "android_version": "13",
                    "build": "R870XXU1",
                    "device_fingerprint": "9f9f5111f7b27a781f1f1ddde5ebc2dd2b796bfc7365c9c28b548e564176929f",
                },
                "dispensable_functions": ["music"],
                "candidates": [
                    {
                        "package": "com.example.music",
                        "function": "music",
                        "reason": "Unused music app",
                        "risk": "low",
                        "group": "media",
                        "state": "enabled",
                        "operation": "disable-user",
                        "reversal_after_snapshot": "enable",
                    }
                ],
            },
        )
        self.assertNotIn("disable-user", self.log.read_text(encoding="utf-8"))

    def test_plan_refuses_to_mark_an_essential_function_as_dispensable(self):
        catalog = Path(self.temp.name) / "candidates.json"
        catalog.write_text(
            json.dumps(
                {
                    "candidates": [
                        {
                            "package": "com.samsung.health",
                            "function": "health",
                            "reason": "Workout service",
                            "risk": "high",
                            "group": "core",
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )

        result = subprocess.run(
            [sys.executable, str(CLI), "plan", "--catalog", str(catalog), "--dispensable", "health"],
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("essential function", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_plan_does_not_propose_vendor_package_mislabeled_as_music(self):
        catalog = Path(self.temp.name) / "candidates.json"
        catalog.write_text(
            json.dumps(
                {
                    "candidates": [
                        {
                            "package": "com.samsung.health",
                            "function": "music",
                            "reason": "Incorrect classification",
                            "risk": "low",
                            "group": "media",
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )

        result = subprocess.run(
            [sys.executable, str(CLI), "plan", "--catalog", str(catalog), "--dispensable", "music", "--json"],
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["candidates"], [])

    def test_android_system_package_is_never_proposed_or_applied_from_catalog(self):
        state_dir, watch_state, catalog = self.prepare_change()
        catalog.write_text(
            json.dumps(
                {
                    "candidates": [
                        {
                            "package": "android",
                            "function": "music",
                            "reason": "Misclassified system package",
                            "risk": "low",
                            "group": "media",
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        plan = self.run_cli(
            "plan", "--catalog", str(catalog), "--dispensable", "music", "--json",
        )

        self.assertEqual(plan.returncode, 0, plan.stderr)
        self.assertEqual(json.loads(plan.stdout)["candidates"], [])
        self.assertEqual(self.run_cli("snapshot", "--state-dir", str(state_dir)).returncode, 0)
        attempted = self.run_cli(
            "apply", "--state-dir", str(state_dir), "--catalog", str(catalog),
            "--dispensable", "music", "--package", "android", answer="android\n",
        )

        self.assertNotEqual(attempted.returncode, 0)
        self.assertEqual(json.loads(watch_state.read_text(encoding="utf-8"))["android"], "enabled")
        self.assertNotIn("disable-user --user 0 android", self.log.read_text(encoding="utf-8"))

    def test_reviewed_sm_r860_catalog_previews_only_its_four_exact_packages(self):
        catalog = ROOT / "examples" / "candidates.sm-r860-reviewed.json"
        watch_state = Path(self.temp.name) / "reviewed-watch-state.json"
        expected_packages = {
            "com.samsung.android.bixby.agent",
            "com.samsung.android.bixby.wakeup",
            "com.google.android.wearable.assistant",
            "com.samsung.android.samsungpay.gear",
        }
        watch_state.write_text(
            json.dumps({package: "enabled" for package in expected_packages} | {
                "com.samsung.android.systemui": "enabled",
                "com.google.android.gms": "enabled",
                "android": "enabled",
            }),
            encoding="utf-8",
        )
        self.env["FAKE_STATE_PATH"] = str(watch_state)
        self.env["FAKE_MODEL"] = "SM-R860"
        self.env["FAKE_BUILD"] = "BP2A.250325.020.R860XXS2JZG3"

        result = self.run_cli(
            "plan", "--catalog", str(catalog), "--dispensable", "bixby",
            "--dispensable", "google-assistant", "--dispensable", "payments", "--json",
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        candidates = json.loads(result.stdout)["candidates"]
        self.assertEqual({item["package"] for item in candidates}, expected_packages)
        self.assertTrue(all(item["risk"] == "high" for item in candidates))
        self.assertEqual(
            [item["group"] for item in candidates],
            ["01-bixby-wakeup", "02-bixby-agent", "03-google-assistant", "04-samsung-pay"],
        )
        self.assertNotIn("com.samsung.android.systemui", {item["package"] for item in candidates})
        self.assertNotIn("com.google.android.gms", {item["package"] for item in candidates})
        self.assertNotIn("disable-user", self.log.read_text(encoding="utf-8"))

        bixby_only = self.run_cli(
            "plan", "--catalog", str(catalog), "--dispensable", "bixby", "--json",
        )
        self.assertEqual(bixby_only.returncode, 0, bixby_only.stderr)
        self.assertEqual(
            {item["package"] for item in json.loads(bixby_only.stdout)["candidates"]},
            {"com.samsung.android.bixby.agent", "com.samsung.android.bixby.wakeup"},
        )

    def test_reviewed_catalog_rejects_a_different_model_or_build(self):
        catalog = ROOT / "examples" / "candidates.sm-r860-reviewed.json"
        self.env["FAKE_MODEL"] = "SM-R860"
        self.env["FAKE_BUILD"] = "R860XXS2JZG2"

        result = self.run_cli(
            "plan", "--catalog", str(catalog), "--dispensable", "bixby", "--json",
        )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Catalog is scoped to SM-R860 build BP2A.250325.020.R860XXS2JZG3", result.stderr)
        self.env["FAKE_BUILD"] = "BP2A.250325.020.R860XXS2JZG3"
        self.env["FAKE_MODEL"] = "SM-R870"
        model_mismatch = self.run_cli(
            "plan", "--catalog", str(catalog), "--dispensable", "bixby", "--json",
        )
        self.assertNotEqual(model_mismatch.returncode, 0)
        self.assertIn("Catalog is scoped to SM-R860", model_mismatch.stderr)

    def test_exact_system_candidate_remains_protected_without_reviewed_target_scope(self):
        catalog = Path(self.temp.name) / "unscoped-system-candidate.json"
        catalog.write_text(
            json.dumps(
                {
                    "candidates": [
                        {
                            "package": "com.samsung.android.bixby.agent",
                            "function": "bixby",
                            "reason": "Owner-reviewed voice assistant candidate",
                            "risk": "high",
                            "group": "bixby",
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        state = Path(self.temp.name) / "unscoped-watch-state.json"
        state.write_text(
            json.dumps({"com.samsung.android.bixby.agent": "enabled"}),
            encoding="utf-8",
        )
        self.env["FAKE_STATE_PATH"] = str(state)

        result = self.run_cli(
            "plan", "--catalog", str(catalog), "--dispensable", "bixby", "--json",
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["candidates"], [])

    def test_reference_workout_measurements_are_compared_and_saved_privately(self):
        state_dir, _, _ = self.prepare_change()
        records = [
            ("before", 91, 87, 2),
            ("before", 90, 86, 3),
            ("after", 91, 89, 4),
            ("after", 90, 88, 4),
        ]
        for phase, battery_start, battery_end, score in records:
            recorded = self.record_reference_measurement(
                state_dir, phase, battery_start, battery_end, score,
            )
            self.assertEqual(recorded.returncode, 0, recorded.stderr)

        compared = self.run_cli("measure", "compare", "--state-dir", str(state_dir), "--json")

        self.assertEqual(compared.returncode, 0, compared.stderr)
        report = json.loads(compared.stdout)
        self.assertEqual(report["status"], "complete")
        self.assertEqual(report["battery"]["before_average_drain_percent"], 4)
        self.assertEqual(report["battery"]["after_average_drain_percent"], 2)
        self.assertEqual(report["battery"]["gain_percentage_points"], 2)
        self.assertEqual(report["responsiveness"]["before_average_score"], 2.5)
        self.assertEqual(report["responsiveness"]["after_average_score"], 4)
        self.assertTrue(report["essential_functions_passed"])
        self.assertTrue(report["profile_validated"])
        human_report = self.run_cli("measure", "compare", "--state-dir", str(state_dir))
        self.assertEqual(human_report.returncode, 0, human_report.stderr)
        self.assertIn("gain 2 percentage points", human_report.stdout)
        self.assertIn("Profile status: validated", human_report.stdout)
        self.assertTrue((state_dir / "measurements.json").exists())
        self.assertTrue((state_dir / "comparison.json").exists())
        self.assertEqual(stat.S_IMODE(state_dir.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE((state_dir / "measurements.json").stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE((state_dir / "comparison.json").stat().st_mode), 0o600)

    def test_measurement_record_rejects_a_duration_other_than_thirty_minutes(self):
        state_dir, _, _ = self.prepare_change()

        recorded = self.run_cli(
            "measure", "record", "--phase", "before", "--state-dir", str(state_dir),
            answer="25\n",
        )

        self.assertNotEqual(recorded.returncode, 0)
        self.assertIn("exactly 30 minutes", recorded.stderr)
        self.assertFalse((state_dir / "measurements.json").exists())

    def test_comparison_reports_missing_samples_without_claiming_gain_or_loss(self):
        state_dir, _, _ = self.prepare_change()
        for battery_start, battery_end, score in ((91, 87, 2), (90, 86, 3)):
            recorded = self.record_reference_measurement(
                state_dir, "before", battery_start, battery_end, score,
            )
            self.assertEqual(recorded.returncode, 0, recorded.stderr)

        compared = self.run_cli("measure", "compare", "--state-dir", str(state_dir), "--json")

        self.assertEqual(compared.returncode, 0, compared.stderr)
        report = json.loads(compared.stdout)
        self.assertEqual(report["status"], "incomplete_data")
        self.assertEqual(report["missing_data"], {"before": 0, "after": 2})
        self.assertEqual(report["battery"]["result"], "missing_data")
        self.assertIsNone(report["battery"]["gain_percentage_points"])
        self.assertEqual(report["responsiveness"]["result"], "missing_data")
        self.assertIsNone(report["responsiveness"]["score_gain"])
        self.assertFalse(report["profile_validated"])
        self.assertEqual(report["profile_status"], "not_validated_missing_data")

    def test_incomplete_comparison_preserves_observed_gain_and_marks_missing_samples(self):
        state_dir, _, _ = self.prepare_change()
        for phase, battery_start, battery_end, score in (
            ("before", 91, 87, 2),
            ("before", 90, 86, 3),
            ("after", 91, 89, 4),
        ):
            recorded = self.record_reference_measurement(
                state_dir, phase, battery_start, battery_end, score,
            )
            self.assertEqual(recorded.returncode, 0, recorded.stderr)

        compared = self.run_cli("measure", "compare", "--state-dir", str(state_dir), "--json")

        self.assertEqual(compared.returncode, 0, compared.stderr)
        report = json.loads(compared.stdout)
        self.assertEqual(report["status"], "incomplete_data")
        self.assertEqual(report["missing_data"], {"before": 0, "after": 1})
        self.assertEqual(report["battery"]["result"], "gain")
        self.assertEqual(report["battery"]["gain_percentage_points"], 2)
        self.assertEqual(report["responsiveness"]["result"], "gain")
        self.assertEqual(report["responsiveness"]["score_gain"], 1.5)
        self.assertFalse(report["profile_validated"])
        self.assertEqual(report["profile_status"], "not_validated_missing_data")

    def test_comparison_rejects_measurements_with_different_workout_conditions(self):
        state_dir, _, _ = self.prepare_change()
        measurements = [
            ("before", 91, 87, 2, "indoor treadmill; heart rate on; GPS off; brightness 40%"),
            ("before", 90, 86, 3, "indoor treadmill; heart rate on; GPS off; brightness 40%"),
            ("after", 91, 89, 4, "outdoor run; heart rate and GPS on; brightness 60%"),
            ("after", 90, 88, 4, "outdoor run; heart rate and GPS on; brightness 60%"),
        ]
        for phase, battery_start, battery_end, score, conditions in measurements:
            recorded = self.record_reference_measurement(
                state_dir, phase, battery_start, battery_end, score, conditions=conditions,
            )
            self.assertEqual(recorded.returncode, 0, recorded.stderr)

        compared = self.run_cli("measure", "compare", "--state-dir", str(state_dir), "--json")

        self.assertNotEqual(compared.returncode, 0)
        self.assertIn("Measurements are incompatible", compared.stderr)
        self.assertIn("workout conditions differ", compared.stderr)
        self.assertFalse((state_dir / "comparison.json").exists())

    def test_comparison_rejects_measurements_from_different_watch_builds(self):
        state_dir, _, _ = self.prepare_change()
        state_dir = state_dir / "build-mismatch-case"
        for battery_start, battery_end, score in ((91, 87, 2), (90, 86, 3)):
            recorded = self.record_reference_measurement(
                state_dir, "before", battery_start, battery_end, score,
            )
            self.assertEqual(recorded.returncode, 0, recorded.stderr)
        self.env["FAKE_BUILD"] = "R870XXU2"
        for battery_start, battery_end, score in ((91, 89, 4), (90, 88, 4)):
            recorded = self.record_reference_measurement(
                state_dir, "after", battery_start, battery_end, score,
            )
            self.assertEqual(recorded.returncode, 0, recorded.stderr)

        compared = self.run_cli("measure", "compare", "--state-dir", str(state_dir), "--json")

        self.assertNotEqual(compared.returncode, 0)
        self.assertIn("Measurements are incompatible", compared.stderr)
        self.assertIn("watch model, version, build, or identity differ", compared.stderr)
        self.assertFalse((state_dir / "comparison.json").exists())

    def test_profile_is_not_validated_when_an_essential_function_fails_or_gain_is_absent(self):
        state_dir, _, _ = self.prepare_change()
        state_dir = state_dir / "failed-function-case"
        measurements = [
            ("before", 91, 87, 2, [True] * 7),
            ("before", 90, 86, 3, [True] * 7),
            ("after", 91, 89, 4, [True, False, True, True, True, True, True]),
            ("after", 90, 88, 4, [True] * 7),
        ]
        for phase, battery_start, battery_end, score, checks in measurements:
            recorded = self.record_reference_measurement(
                state_dir, phase, battery_start, battery_end, score, essential_checks=checks,
            )
            self.assertEqual(recorded.returncode, 0, recorded.stderr)
        failed_function_report = self.run_cli("measure", "compare", "--state-dir", str(state_dir), "--json")

        self.assertEqual(failed_function_report.returncode, 0, failed_function_report.stderr)
        failed_report = json.loads(failed_function_report.stdout)
        self.assertFalse(failed_report["profile_validated"])
        self.assertEqual(failed_report["profile_status"], "not_validated_essential_function_failed")
        self.assertIn("heart_rate", [failure["function"] for failure in failed_report["essential_function_failures"]])

        no_gain_state_dir, _, _ = self.prepare_change()
        no_gain_state_dir = no_gain_state_dir / "no-gain-case"
        unchanged = [
            ("before", 91, 87, 3),
            ("before", 90, 86, 3),
            ("after", 91, 87, 3),
            ("after", 90, 86, 3),
        ]
        for phase, battery_start, battery_end, score in unchanged:
            recorded = self.record_reference_measurement(
                no_gain_state_dir, phase, battery_start, battery_end, score,
            )
            self.assertEqual(recorded.returncode, 0, recorded.stderr)
        no_gain_report = self.run_cli("measure", "compare", "--state-dir", str(no_gain_state_dir), "--json")

        self.assertEqual(no_gain_report.returncode, 0, no_gain_report.stderr)
        no_gain = json.loads(no_gain_report.stdout)
        self.assertFalse(no_gain["profile_validated"])
        self.assertEqual(no_gain["profile_status"], "not_validated_no_measurable_gain")
        self.assertEqual(no_gain["battery"]["result"], "no_change")
        self.assertEqual(no_gain["responsiveness"]["result"], "no_change")

    def test_user_can_snapshot_apply_one_change_and_roll_it_back(self):
        state_dir, watch_state, catalog = self.prepare_change()

        snapshot = subprocess.run(
            [sys.executable, str(CLI), "snapshot", "--state-dir", str(state_dir)],
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(snapshot.returncode, 0, snapshot.stderr)
        self.assertTrue((state_dir / "snapshot.json").exists())
        self.assertEqual(stat.S_IMODE(state_dir.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE((state_dir / "snapshot.json").stat().st_mode), 0o600)

        apply = subprocess.run(
            [
                sys.executable,
                str(CLI),
                "apply",
                "--state-dir",
                str(state_dir),
                "--catalog",
                str(catalog),
                "--dispensable",
                "music",
                "--package",
                "com.example.music",
            ],
            env=self.env,
            input="com.example.music\n",
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(apply.returncode, 0, apply.stderr)
        self.assertIn("I do not use music on the watch", apply.stdout)
        self.assertEqual(json.loads(watch_state.read_text())["com.example.music"], "disabled")

        rollback = subprocess.run(
            [sys.executable, str(CLI), "rollback", "--state-dir", str(state_dir), "--package", "com.example.music"],
            env=self.env,
            input="com.example.music\n",
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(rollback.returncode, 0, rollback.stderr)
        self.assertEqual(json.loads(watch_state.read_text())["com.example.music"], "enabled")
        self.assertIn("Rolled back", rollback.stdout)

    def test_approved_group_disables_every_candidate_and_records_each_change(self):
        state_dir, watch_state, catalog = self.prepare_two_package_group()
        self.assertEqual(self.run_cli("snapshot", "--state-dir", str(state_dir)).returncode, 0)

        applied = self.run_cli(
            "apply", "--state-dir", str(state_dir), "--catalog", str(catalog),
            "--dispensable", "music", "--dispensable", "podcasts", "--group", "media",
            answer="media\n",
        )

        self.assertEqual(applied.returncode, 0, applied.stderr)
        self.assertIn("com.example.music", applied.stdout)
        self.assertIn("com.example.podcast", applied.stdout)
        current = json.loads(watch_state.read_text(encoding="utf-8"))
        self.assertEqual(current["com.example.music"], "disabled")
        self.assertEqual(current["com.example.podcast"], "disabled")
        journal = json.loads((state_dir / "journal.json").read_text(encoding="utf-8"))
        self.assertEqual([entry["package"] for entry in journal], ["com.example.music", "com.example.podcast"])
        self.assertTrue(all(entry["status"] == "applied" for entry in journal))

    def test_group_stops_after_partial_failure_and_keeps_the_attempt_history(self):
        state_dir, watch_state, catalog = self.prepare_two_package_group()
        device_state = json.loads(watch_state.read_text(encoding="utf-8"))
        device_state["com.example.video"] = "enabled"
        watch_state.write_text(json.dumps(device_state), encoding="utf-8")
        catalog_data = json.loads(catalog.read_text(encoding="utf-8"))
        catalog_data["candidates"].append(
            {
                "package": "com.example.video",
                "function": "video",
                "reason": "I do not use video on the watch",
                "risk": "low",
                "group": "media",
            }
        )
        catalog.write_text(json.dumps(catalog_data), encoding="utf-8")
        self.assertEqual(self.run_cli("snapshot", "--state-dir", str(state_dir)).returncode, 0)
        self.env["FAKE_DISABLE_FAIL_PACKAGE"] = "com.example.podcast"

        failed = self.run_cli(
            "apply", "--state-dir", str(state_dir), "--catalog", str(catalog),
            "--dispensable", "music", "--dispensable", "podcasts", "--dispensable", "video", "--group", "media",
            answer="media\n",
        )

        self.assertNotEqual(failed.returncode, 0)
        self.assertIn("Group stopped", failed.stderr)
        current = json.loads(watch_state.read_text(encoding="utf-8"))
        self.assertEqual(current["com.example.music"], "disabled")
        self.assertEqual(current["com.example.podcast"], "disabled")
        self.assertEqual(current["com.example.video"], "enabled")
        journal = json.loads((state_dir / "journal.json").read_text(encoding="utf-8"))
        self.assertEqual([entry["status"] for entry in journal], ["applied", "unconfirmed"])
        self.assertEqual(journal[-1]["package"], "com.example.podcast")
        self.assertIn("connection lost", journal[-1]["error"])

    def test_unconfirmed_group_failure_blocks_a_new_apply_until_rollback(self):
        state_dir, watch_state, catalog = self.prepare_two_package_group()
        device_state = json.loads(watch_state.read_text(encoding="utf-8"))
        device_state["com.example.other"] = "enabled"
        watch_state.write_text(json.dumps(device_state), encoding="utf-8")
        catalog_data = json.loads(catalog.read_text(encoding="utf-8"))
        catalog_data["candidates"].append(
            {
                "package": "com.example.other",
                "function": "other",
                "reason": "Not used",
                "risk": "low",
                "group": "peripherals",
            }
        )
        catalog.write_text(json.dumps(catalog_data), encoding="utf-8")
        self.assertEqual(self.run_cli("snapshot", "--state-dir", str(state_dir)).returncode, 0)
        self.env["FAKE_DISABLE_FAIL_PACKAGE"] = "com.example.podcast"
        failed = self.run_cli(
            "apply", "--state-dir", str(state_dir), "--catalog", str(catalog),
            "--dispensable", "music", "--dispensable", "podcasts", "--group", "media",
            answer="media\n",
        )
        self.assertNotEqual(failed.returncode, 0)
        self.env.pop("FAKE_DISABLE_FAIL_PACKAGE")
        before_log = self.log.read_text(encoding="utf-8")

        next_group = self.run_cli(
            "apply", "--state-dir", str(state_dir), "--catalog", str(catalog),
            "--dispensable", "other", "--group", "peripherals", answer="peripherals\n",
        )

        self.assertNotEqual(next_group.returncode, 0)
        self.assertIn("unconfirmed", next_group.stderr)
        self.assertEqual(json.loads(watch_state.read_text(encoding="utf-8"))["com.example.other"], "enabled")
        new_commands = self.log.read_text(encoding="utf-8")[len(before_log):]
        self.assertNotIn("disable-user --user 0 com.example.other", new_commands)

    def test_total_rollback_restores_every_recorded_package_in_reverse_order(self):
        state_dir, watch_state, catalog = self.prepare_two_package_group()
        self.assertEqual(self.run_cli("snapshot", "--state-dir", str(state_dir)).returncode, 0)
        applied = self.run_cli(
            "apply", "--state-dir", str(state_dir), "--catalog", str(catalog),
            "--dispensable", "music", "--dispensable", "podcasts", "--group", "media",
            answer="media\n",
        )
        self.assertEqual(applied.returncode, 0, applied.stderr)

        rollback = self.run_cli(
            "rollback", "--state-dir", str(state_dir), "--all",
            answer="ALL\ncom.example.podcast\ncom.example.music\n",
        )

        self.assertEqual(rollback.returncode, 0, rollback.stderr)
        current = json.loads(watch_state.read_text(encoding="utf-8"))
        self.assertEqual(current["com.example.music"], "enabled")
        self.assertEqual(current["com.example.podcast"], "enabled")
        self.assertEqual(current["com.samsung.health"], "enabled")
        journal = json.loads((state_dir / "journal.json").read_text(encoding="utf-8"))
        self.assertTrue(all(entry["status"] == "restored" for entry in journal))

    def test_apply_requests_confirmation_before_overwriting_an_external_change(self):
        state_dir, watch_state, catalog = self.prepare_change()
        self.assertEqual(self.run_cli("snapshot", "--state-dir", str(state_dir)).returncode, 0)
        first_apply = self.run_cli(
            "apply", "--state-dir", str(state_dir), "--catalog", str(catalog),
            "--dispensable", "music", "--package", "com.example.music",
            answer="com.example.music\n",
        )
        self.assertEqual(first_apply.returncode, 0, first_apply.stderr)
        device_state = json.loads(watch_state.read_text(encoding="utf-8"))
        device_state["com.example.music"] = "enabled"
        watch_state.write_text(json.dumps(device_state), encoding="utf-8")

        refused = self.run_cli(
            "apply", "--state-dir", str(state_dir), "--catalog", str(catalog),
            "--dispensable", "music", "--group", "media",
            answer="media\nno\n",
        )

        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("Conflict was not approved", refused.stderr)
        self.assertEqual(json.loads(watch_state.read_text(encoding="utf-8"))["com.example.music"], "enabled")
        journal = json.loads((state_dir / "journal.json").read_text(encoding="utf-8"))
        self.assertEqual(len(journal), 1)

        approved = self.run_cli(
            "apply", "--state-dir", str(state_dir), "--catalog", str(catalog),
            "--dispensable", "music", "--group", "media",
            answer="media\ncom.example.music\n",
        )

        self.assertEqual(approved.returncode, 0, approved.stderr)
        self.assertEqual(json.loads(watch_state.read_text(encoding="utf-8"))["com.example.music"], "disabled")
        journal = json.loads((state_dir / "journal.json").read_text(encoding="utf-8"))
        self.assertEqual([entry["status"] for entry in journal], ["applied", "applied"])
        self.assertTrue(journal[1]["overwrote_external_change"])

        rollback = self.run_cli(
            "rollback", "--state-dir", str(state_dir), "--all",
            answer="ALL\ncom.example.music\n",
        )

        self.assertEqual(rollback.returncode, 0, rollback.stderr)
        journal = json.loads((state_dir / "journal.json").read_text(encoding="utf-8"))
        self.assertTrue(all(entry["status"] == "restored" for entry in journal))
        self.assertEqual(json.loads(watch_state.read_text(encoding="utf-8"))["com.example.music"], "enabled")

    def test_apply_detects_an_external_change_after_preview_before_writing(self):
        state_dir, watch_state, catalog = self.prepare_change()
        self.assertEqual(self.run_cli("snapshot", "--state-dir", str(state_dir)).returncode, 0)
        self.env["FAKE_EXTERNAL_CHANGE_ON_ENABLED_CHECK"] = "com.example.music"
        self.env["FAKE_EXTERNAL_CHECK_COUNTER"] = str(Path(self.temp.name) / "enabled-list-count")

        applied = self.run_cli(
            "apply", "--state-dir", str(state_dir), "--catalog", str(catalog),
            "--dispensable", "music", "--group", "media", answer="media\n",
        )

        self.assertNotEqual(applied.returncode, 0)
        self.assertIn("changed after preview", applied.stderr)
        self.assertEqual(json.loads(watch_state.read_text(encoding="utf-8"))["com.example.music"], "disabled")
        self.assertNotIn("disable-user --user 0 com.example.music", self.log.read_text(encoding="utf-8"))
        journal = json.loads((state_dir / "journal.json").read_text(encoding="utf-8"))
        self.assertEqual(journal[-1]["status"], "external_conflict")

        rollback = self.run_cli(
            "rollback", "--state-dir", str(state_dir), "--package", "com.example.music",
        )

        self.assertNotEqual(rollback.returncode, 0)
        self.assertEqual(json.loads(watch_state.read_text(encoding="utf-8"))["com.example.music"], "disabled")

    def test_group_checks_every_external_conflict_before_writing_any_package(self):
        state_dir, watch_state, catalog = self.prepare_two_package_group()
        self.assertEqual(self.run_cli("snapshot", "--state-dir", str(state_dir)).returncode, 0)
        first_apply = self.run_cli(
            "apply", "--state-dir", str(state_dir), "--catalog", str(catalog),
            "--dispensable", "podcasts", "--group", "media", answer="media\n",
        )
        self.assertEqual(first_apply.returncode, 0, first_apply.stderr)
        device_state = json.loads(watch_state.read_text(encoding="utf-8"))
        device_state["com.example.podcast"] = "enabled"
        watch_state.write_text(json.dumps(device_state), encoding="utf-8")
        catalog_data = json.loads(catalog.read_text(encoding="utf-8"))
        catalog_data["candidates"].append(
            {
                "package": "com.example.audiobook",
                "function": "music",
                "reason": "Unused audiobooks",
                "risk": "low",
                "group": "media",
            }
        )
        catalog.write_text(json.dumps(catalog_data), encoding="utf-8")

        refused = self.run_cli(
            "apply", "--state-dir", str(state_dir), "--catalog", str(catalog),
            "--dispensable", "music", "--dispensable", "podcasts", "--group", "media",
            answer="media\nno\n",
        )

        self.assertNotEqual(refused.returncode, 0)
        current = json.loads(watch_state.read_text(encoding="utf-8"))
        self.assertEqual(current["com.example.audiobook"], "enabled")
        self.assertEqual(current["com.example.podcast"], "enabled")

    def test_system_update_invalidates_the_old_plan_and_allows_a_new_session(self):
        old_state_dir, watch_state, catalog = self.prepare_change()
        self.assertEqual(self.run_cli("snapshot", "--state-dir", str(old_state_dir)).returncode, 0)
        self.env["FAKE_BUILD"] = "R870XXU2"

        stale_apply = self.run_cli(
            "apply", "--state-dir", str(old_state_dir), "--catalog", str(catalog),
            "--dispensable", "music", "--group", "media", answer="media\n",
        )

        self.assertNotEqual(stale_apply.returncode, 0)
        self.assertIn("build changed", stale_apply.stderr)
        self.assertEqual(json.loads(watch_state.read_text(encoding="utf-8"))["com.example.music"], "enabled")
        self.assertEqual(json.loads((old_state_dir / "journal.json").read_text(encoding="utf-8")), [])

        new_plan = self.run_cli(
            "plan", "--catalog", str(catalog), "--dispensable", "music", "--json",
        )
        self.assertEqual(new_plan.returncode, 0, new_plan.stderr)
        self.assertEqual(json.loads(new_plan.stdout)["device"]["build"], "R870XXU2")
        new_state_dir = Path(self.temp.name) / "post-update-state"
        new_snapshot = self.run_cli("snapshot", "--state-dir", str(new_state_dir))
        self.assertEqual(new_snapshot.returncode, 0, new_snapshot.stderr)
        new_apply = self.run_cli(
            "apply", "--state-dir", str(new_state_dir), "--catalog", str(catalog),
            "--dispensable", "music", "--group", "media", answer="media\n",
        )

        self.assertEqual(new_apply.returncode, 0, new_apply.stderr)
        self.assertEqual(json.loads(watch_state.read_text(encoding="utf-8"))["com.example.music"], "disabled")

    def test_rollback_after_system_update_requires_confirmation_for_the_recorded_change(self):
        state_dir, watch_state = self.prepare_applied_change()
        self.env["FAKE_BUILD"] = "R870XXU2"

        refused = self.run_cli(
            "rollback", "--state-dir", str(state_dir), "--package", "com.example.music",
            answer="no\n",
        )

        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("Confirmation", refused.stderr)
        self.assertEqual(json.loads(watch_state.read_text(encoding="utf-8"))["com.example.music"], "disabled")

        approved = self.run_cli(
            "rollback", "--state-dir", str(state_dir), "--package", "com.example.music",
            answer="com.example.music\n",
        )

        self.assertEqual(approved.returncode, 0, approved.stderr)
        self.assertIn("build", approved.stdout)
        self.assertEqual(json.loads(watch_state.read_text(encoding="utf-8"))["com.example.music"], "enabled")

    def test_apply_without_snapshot_does_not_write_to_watch(self):
        state_dir, watch_state, catalog = self.prepare_change()

        result = subprocess.run(
            [sys.executable, str(CLI), "apply", "--state-dir", str(state_dir), "--catalog", str(catalog), "--dispensable", "music", "--package", "com.example.music"],
            env=self.env,
            input="com.example.music\n",
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Configuration snapshot is missing", result.stderr)
        self.assertEqual(json.loads(watch_state.read_text())["com.example.music"], "enabled")
        self.assertNotIn("disable-user --user", self.log.read_text(encoding="utf-8"))

    def test_ambiguous_adb_failure_can_be_rolled_back(self):
        state_dir, watch_state, catalog = self.prepare_change()
        snapshot = subprocess.run(
            [sys.executable, str(CLI), "snapshot", "--state-dir", str(state_dir)],
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(snapshot.returncode, 0, snapshot.stderr)
        self.env["FAKE_DISABLE_FAIL"] = "1"

        apply = subprocess.run(
            [sys.executable, str(CLI), "apply", "--state-dir", str(state_dir), "--catalog", str(catalog), "--dispensable", "music", "--package", "com.example.music"],
            env=self.env,
            input="com.example.music\n",
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(apply.returncode, 0)
        self.assertIn("run rollback", apply.stderr)
        self.assertEqual(json.loads(watch_state.read_text())["com.example.music"], "disabled")
        self.env.pop("FAKE_DISABLE_FAIL")

        rollback = subprocess.run(
            [sys.executable, str(CLI), "rollback", "--state-dir", str(state_dir), "--package", "com.example.music"],
            env=self.env,
            input="com.example.music\n",
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(rollback.returncode, 0, rollback.stderr)
        self.assertEqual(json.loads(watch_state.read_text())["com.example.music"], "enabled")

    def test_wrong_confirmation_does_not_disable_package(self):
        state_dir, watch_state, catalog = self.prepare_change()
        snapshot = subprocess.run(
            [sys.executable, str(CLI), "snapshot", "--state-dir", str(state_dir)],
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(snapshot.returncode, 0, snapshot.stderr)

        apply = subprocess.run(
            [sys.executable, str(CLI), "apply", "--state-dir", str(state_dir), "--catalog", str(catalog), "--dispensable", "music", "--package", "com.example.music"],
            env=self.env,
            input="no\n",
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertNotEqual(apply.returncode, 0)
        self.assertIn("Approval does not match", apply.stderr)
        self.assertEqual(json.loads(watch_state.read_text())["com.example.music"], "enabled")
        self.assertNotIn("disable-user --user", self.log.read_text(encoding="utf-8"))

    def test_failed_snapshot_can_be_retried_after_storage_is_repaired(self):
        state_dir, _, _ = self.prepare_change()
        state_dir.mkdir()
        (state_dir / "journal.json").mkdir()

        failed = subprocess.run(
            [sys.executable, str(CLI), "snapshot", "--state-dir", str(state_dir)],
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(failed.returncode, 0)
        (state_dir / "journal.json").rmdir()

        retried = subprocess.run(
            [sys.executable, str(CLI), "snapshot", "--state-dir", str(state_dir)],
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertEqual(retried.returncode, 0, retried.stderr)
        self.assertTrue((state_dir / "snapshot.json").exists())

    def test_rollback_accepts_same_watch_after_wifi_address_changes(self):
        state_dir, watch_state, catalog = self.prepare_change()
        snapshot = subprocess.run(
            [sys.executable, str(CLI), "snapshot", "--state-dir", str(state_dir)],
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(snapshot.returncode, 0, snapshot.stderr)
        apply = subprocess.run(
            [sys.executable, str(CLI), "apply", "--state-dir", str(state_dir), "--catalog", str(catalog), "--dispensable", "music", "--package", "com.example.music"],
            env=self.env,
            input="com.example.music\n",
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(apply.returncode, 0, apply.stderr)
        self.env["FAKE_SERIAL"] = "watch-2"
        self.env["FAKE_DEVICES"] = "List of devices attached\nwatch-2 device product:watch model:SM-R870"

        rollback = subprocess.run(
            [sys.executable, str(CLI), "rollback", "--state-dir", str(state_dir), "--package", "com.example.music"],
            env=self.env,
            input="com.example.music\n",
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertEqual(rollback.returncode, 0, rollback.stderr)
        self.assertEqual(json.loads(watch_state.read_text())["com.example.music"], "enabled")

    def test_rollback_rejects_a_different_watch_with_same_model_and_build(self):
        state_dir, watch_state = self.prepare_applied_change()
        self.env["FAKE_ANDROID_ID"] = "fedcba9876543210"

        rollback = self.run_cli(
            "rollback", "--state-dir", str(state_dir), "--package", "com.example.music",
            answer="com.example.music\n",
        )

        self.assertNotEqual(rollback.returncode, 0)
        self.assertIn("connected watch does not match", rollback.stderr)
        self.assertEqual(json.loads(watch_state.read_text())["com.example.music"], "disabled")

    def test_rollback_requires_confirmation_before_enabling_package(self):
        state_dir, watch_state = self.prepare_applied_change()

        refused = self.run_cli(
            "rollback", "--state-dir", str(state_dir), "--package", "com.example.music",
            answer="no\n",
        )

        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("Confirmation", refused.stderr)
        self.assertEqual(json.loads(watch_state.read_text())["com.example.music"], "disabled")

    def test_failed_rollback_is_recorded_and_can_be_retried(self):
        state_dir, watch_state = self.prepare_applied_change()
        self.env["FAKE_ENABLE_FAIL"] = "1"

        failed = self.run_cli(
            "rollback", "--state-dir", str(state_dir), "--package", "com.example.music",
            answer="com.example.music\n",
        )

        self.assertNotEqual(failed.returncode, 0)
        journal = json.loads((state_dir / "journal.json").read_text(encoding="utf-8"))
        self.assertEqual(journal[-1]["status"], "rollback_unconfirmed")
        self.assertIn("connection lost", journal[-1]["rollback_error"])
        self.env.pop("FAKE_ENABLE_FAIL")

        retried = self.run_cli(
            "rollback", "--state-dir", str(state_dir), "--package", "com.example.music"
        )
        self.assertEqual(retried.returncode, 0, retried.stderr)
        self.assertEqual(json.loads(watch_state.read_text())["com.example.music"], "enabled")


if __name__ == "__main__":
    unittest.main()
