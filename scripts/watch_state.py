"""Private, crash-tolerant state for one Galaxy Watch optimization session."""

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path


DEFAULT_STATE_DIR = Path.home() / "Library" / "Application Support" / "cleanGalaxyWatch"


class StateError(Exception):
    pass


def now():
    return datetime.now(timezone.utc).isoformat()


def create_snapshot(directory, inventory):
    directory = Path(directory)
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = directory / "snapshot.json"
    data = {
        "schema": 1,
        "created_at": now(),
        "device": inventory["device"],
        "packages": {item["name"]: item["state"] for item in inventory["packages"]},
    }
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError as error:
        raise StateError(f"Snapshot de configuração já existe em {path}; não será sobrescrito.") from error
    with os.fdopen(descriptor, "w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)
        file.write("\n")
    save_journal(directory, [])
    return path


def load_snapshot(directory):
    path = Path(directory) / "snapshot.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise StateError(f"Snapshot de configuração ausente ou inválido em {path}.") from error
    if data.get("schema") != 1 or not isinstance(data.get("device"), dict) or not isinstance(data.get("packages"), dict):
        raise StateError(f"Snapshot de configuração inválido em {path}.")
    return data


def load_journal(directory):
    path = Path(directory) / "journal.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise StateError(f"Histórico ausente ou inválido em {path}.") from error
    if not isinstance(data, list):
        raise StateError(f"Histórico inválido em {path}.")
    return data


def save_journal(directory, entries):
    directory = Path(directory)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=directory, prefix=".journal-", delete=False
    ) as file:
        temporary = Path(file.name)
        json.dump(entries, file, ensure_ascii=False, indent=2)
        file.write("\n")
        file.flush()
        os.fsync(file.fileno())
    os.replace(temporary, directory / "journal.json")
