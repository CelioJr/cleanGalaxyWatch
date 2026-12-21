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
        "com.samsung.health": "enabled",
        "com.example.music": "enabled",
        "com.example.unused": "disabled",
    }}
    if command[:1] == ["getprop"]:
        values = {{
            "ro.product.model": os.environ.get("FAKE_MODEL", "SM-R870"),
            "ro.build.version.release": "13",
            "ro.build.display.id": "R870XXU1",
        }}
        print(values.get(command[1], ""))
    elif command == ["settings", "get", "secure", "android_id"]:
        print(os.environ.get("FAKE_ANDROID_ID", "0123456789abcdef"))
    elif command == ["pm", "list", "packages", "--user", "0", "-e"]:
        print("\\n".join("package:" + name for name, value in state.items() if value == "enabled"))
    elif command == ["pm", "list", "packages", "--user", "0", "-d"]:
        print("\\n".join("package:" + name for name, value in state.items() if value == "disabled"))
    elif len(command) == 5 and command[:4] == ["pm", "disable-user", "--user", "0"]:
        state[command[4]] = "disabled"
        Path(state_path).write_text(json.dumps(state))
        if os.environ.get("FAKE_DISABLE_FAIL"):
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
            json.dumps({"com.samsung.health": "enabled", "com.example.music": "enabled"}),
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
                            "reason": "Não uso música no relógio",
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
        self.assertIn("ADB não encontrado", result.stderr)

    def test_multiple_devices_are_rejected_before_reading_properties(self):
        self.env["FAKE_DEVICES"] += "\nphone-1 device product:phone"

        result = self.run_inspect()

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("mais de um dispositivo", result.stderr)
        self.assertEqual(self.log.read_text(encoding="utf-8").splitlines(), ["devices -l"])

    def test_other_watch_model_is_rejected_before_listing_packages(self):
        self.env["FAKE_MODEL"] = "SM-R900"

        result = self.run_inspect()

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Modelo incompatível", result.stderr)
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
                            "reason": "App de música não utilizado",
                            "risk": "low",
                            "group": "media",
                        },
                        {
                            "package": "com.samsung.health",
                            "function": "health",
                            "reason": "Serviço essencial",
                            "risk": "high",
                            "group": "core",
                        },
                        {
                            "package": "com.example.unused",
                            "function": "music",
                            "reason": "Já desativado",
                            "risk": "low",
                            "group": "media",
                        },
                        {
                            "package": "com.example.absent",
                            "function": "music",
                            "reason": "Não instalado",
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
                        "reason": "App de música não utilizado",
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
                            "reason": "Serviço de treino",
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
        self.assertIn("função essencial", result.stderr)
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
                            "reason": "Classificação errada",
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
        self.assertIn("Não uso música no relógio", apply.stdout)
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
        self.assertIn("Restaurado", rollback.stdout)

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
        self.assertIn("Snapshot de configuração ausente", result.stderr)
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
        self.assertIn("execute rollback", apply.stderr)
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
        self.assertIn("Aprovação não corresponde", apply.stderr)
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
        self.assertIn("O relógio ou a build mudou", rollback.stderr)
        self.assertEqual(json.loads(watch_state.read_text())["com.example.music"], "disabled")

    def test_rollback_requires_confirmation_before_enabling_package(self):
        state_dir, watch_state = self.prepare_applied_change()

        refused = self.run_cli(
            "rollback", "--state-dir", str(state_dir), "--package", "com.example.music",
            answer="no\n",
        )

        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("Confirmação", refused.stderr)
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
