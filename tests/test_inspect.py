import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts" / "watchctl.py"


FAKE_ADB = """#!{python}
import os
import sys

args = sys.argv[1:]
with open(os.environ["FAKE_ADB_LOG"], "a", encoding="utf-8") as log:
    log.write(" ".join(args) + "\\n")

if args == ["devices", "-l"]:
    print(os.environ["FAKE_DEVICES"])
elif len(args) >= 5 and args[:3] == ["-s", "watch-1", "shell"]:
    command = args[3:]
    if command[:1] == ["getprop"]:
        values = {{
            "ro.product.model": os.environ.get("FAKE_MODEL", "SM-R870"),
            "ro.build.version.release": "13",
            "ro.build.display.id": "R870XXU1",
        }}
        print(values.get(command[1], ""))
    elif command == ["pm", "list", "packages", "--user", "0", "-e"]:
        print("package:com.samsung.health\\npackage:com.example.music")
    elif command == ["pm", "list", "packages", "--user", "0", "-d"]:
        print("package:com.example.unused")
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


if __name__ == "__main__":
    unittest.main()
