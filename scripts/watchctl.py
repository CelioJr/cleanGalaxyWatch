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


WATCH4_MODELS = re.compile(r"SM-R(?:860|865|870|875|880|885|890|895)[A-Z]?")
PACKAGE_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)+")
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
    "com.android.",
    "com.google.",
    "com.samsung.",
    "com.sec.",
)


class InspectError(Exception):
    pass


def adb(*args):
    try:
        result = subprocess.run(
            ["adb", *args], capture_output=True, text=True, timeout=15, check=False
        )
    except FileNotFoundError as error:
        raise InspectError("ADB não encontrado. Instale Android SDK Platform Tools.") from error
    except subprocess.TimeoutExpired as error:
        raise InspectError("ADB não respondeu em 15 segundos.") from error
    if result.returncode:
        detail = result.stderr.strip() or result.stdout.strip()
        raise InspectError(f"Falha no ADB: {detail or 'comando sem resposta'}")
    return result.stdout.strip()


def connected_watch():
    lines = adb("devices", "-l").splitlines()
    devices = []
    for line in lines:
        if not line.strip() or line.startswith("List of devices attached"):
            continue
        fields = line.split()
        if len(fields) < 2:
            raise InspectError(f"Resposta de ADB devices inválida: {line}")
        devices.append((fields[0], fields[1]))
    if not devices:
        raise InspectError("Nenhum dispositivo ADB conectado. Conecte o relógio via Wi-Fi.")
    if len(devices) != 1:
        raise InspectError("Há mais de um dispositivo ADB. Desconecte os demais antes de inspecionar.")
    serial, state = devices[0]
    if state != "device":
        raise InspectError(f"Dispositivo ADB indisponível ({state}). Reconecte o relógio.")
    return serial


def property_value(serial, name):
    value = adb("-s", serial, "shell", "getprop", name)
    if not value:
        raise InspectError(f"O relógio não informou {name}.")
    return value


def packages(serial, flag):
    output = adb("-s", serial, "shell", "pm", "list", "packages", "--user", "0", flag)
    names = set()
    for line in output.splitlines():
        if not line.startswith("package:"):
            raise InspectError(f"Resposta inválida do gerenciador de pacotes: {line}")
        name = line.removeprefix("package:")
        if not PACKAGE_NAME.fullmatch(name):
            raise InspectError(f"Nome de pacote inválido: {name}")
        names.add(name)
    return names


def inspect():
    serial = connected_watch()
    model = property_value(serial, "ro.product.model")
    if not WATCH4_MODELS.fullmatch(model):
        raise InspectError(f"Modelo incompatível: {model}. Esta versão atende ao Galaxy Watch 4.")
    android_version = property_value(serial, "ro.build.version.release")
    build = property_value(serial, "ro.build.display.id")
    android_id = adb("-s", serial, "shell", "settings", "get", "secure", "android_id")
    if not re.fullmatch(r"[0-9a-fA-F]{1,16}", android_id):
        raise InspectError("O relógio não informou um identificador estável; nenhuma mudança é permitida.")
    fingerprint = hashlib.sha256(android_id.casefold().encode("ascii")).hexdigest()
    enabled = packages(serial, "-e")
    disabled = packages(serial, "-d")
    overlap = enabled & disabled
    if overlap:
        raise InspectError(f"Estados de pacotes inconsistentes: {', '.join(sorted(overlap))}")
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
        raise InspectError(f"Não é possível marcar função essencial como dispensável: {', '.join(sorted(protected))}")
    inventory = inspect()
    try:
        catalog = json.loads(Path(catalog_path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise InspectError(f"Catálogo inválido ou inacessível: {error}") from error
    if not isinstance(catalog, dict) or not isinstance(catalog.get("candidates"), list):
        raise InspectError("Catálogo inválido: esperado objeto com lista 'candidates'.")

    states = {item["name"]: item["state"] for item in inventory["packages"]}
    candidates = []
    seen = set()
    for item in catalog["candidates"]:
        if not isinstance(item, dict) or any(
            not isinstance(item.get(key), str) or not item[key].strip()
            for key in ("package", "function", "reason", "risk", "group")
        ):
            raise InspectError("Catálogo inválido: candidato incompleto.")
        name = item["package"]
        if not PACKAGE_NAME.fullmatch(name) or item["risk"] not in {"low", "medium", "high"}:
            raise InspectError(f"Catálogo inválido: pacote ou risco desconhecido em {name}.")
        if name in seen:
            raise InspectError(f"Catálogo inválido: pacote duplicado {name}.")
        seen.add(name)
        if (
            item["function"] not in dispensable
            or states.get(name) != "enabled"
            or name.startswith(PROTECTED_PACKAGE_PREFIXES)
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
        raise InspectError("O relógio ou a build mudou desde o snapshot. Faça um novo inventário.")


def apply_one(args):
    preview = plan(args.catalog, set(args.dispensable))
    candidate = next(
        (item for item in preview["candidates"] if item["package"] == args.package), None
    )
    if candidate is None:
        raise InspectError("Pacote não consta como candidato habilitado no plano atual.")
    snapshot = watch_state.load_snapshot(args.state_dir)
    require_same_device(snapshot["device"], preview["device"])
    if snapshot["packages"].get(args.package) != "enabled":
        raise InspectError("O snapshot não registra este pacote como habilitado.")
    journal = watch_state.load_journal(args.state_dir)
    if any(entry.get("status") != "restored" for entry in journal):
        raise InspectError("Já há uma mudança ativa. Restaure-a antes de aplicar outra nesta versão.")

    print(f"Prévia para {preview['device']['model']} · build {preview['device']['build']}")
    print(f"Pacote: {args.package} · estado atual: enabled · risco: {candidate['risk']}")
    print(f"Motivo: {candidate['reason']}")
    print("Operação: disable-user --user 0; restauração: enable --user 0")
    try:
        confirmation = input(f"Digite {args.package} para aprovar: ")
    except EOFError as error:
        raise InspectError("Aprovação ausente; nenhuma mudança foi aplicada.") from error
    if confirmation != args.package:
        raise InspectError("Aprovação não corresponde ao pacote; nenhuma mudança foi aplicada.")

    entry = {"package": args.package, "status": "pending", "started_at": watch_state.now()}
    journal.append(entry)
    watch_state.save_journal(args.state_dir, journal)
    try:
        adb("-s", preview["device"]["serial"], "shell", "pm", "disable-user", "--user", "0", args.package)
        if args.package not in packages(preview["device"]["serial"], "-d"):
            raise InspectError("ADB não confirmou a desativação do pacote.")
    except InspectError as error:
        entry["status"] = "unconfirmed"
        entry["error"] = str(error)
        watch_state.save_journal(args.state_dir, journal)
        raise InspectError(f"Mudança não confirmada: {error}. Verifique o relógio e execute rollback.") from error
    entry["status"] = "applied"
    entry["finished_at"] = watch_state.now()
    watch_state.save_journal(args.state_dir, journal)
    print(f"Desativado: {args.package}. O histórico local permite rollback.")


def rollback_one(args):
    snapshot = watch_state.load_snapshot(args.state_dir)
    journal = watch_state.load_journal(args.state_dir)
    entry = next(
        (item for item in reversed(journal) if item.get("package") == args.package and item.get("status") != "restored"),
        None,
    )
    if entry is None:
        raise InspectError("Nenhuma mudança ativa registrada para este pacote.")
    inventory = inspect()
    require_same_device(snapshot["device"], inventory["device"])
    if snapshot["packages"].get(args.package) != "enabled":
        raise InspectError("O snapshot não permite restaurar este pacote com segurança.")
    states = {item["name"]: item["state"] for item in inventory["packages"]}
    if states.get(args.package) == "disabled":
        print(f"Restauração: {args.package} está desativado; o snapshot registra enabled.")
        print("Se você o desativou manualmente após a aplicação, confirme antes de sobrescrever essa mudança.")
        try:
            confirmation = input(f"Digite {args.package} para restaurar: ")
        except EOFError as error:
            raise InspectError("Confirmação ausente; nenhuma restauração foi aplicada.") from error
        if confirmation != args.package:
            raise InspectError("Confirmação não corresponde ao pacote; nenhuma restauração foi aplicada.")
        entry["status"] = "rollback_pending"
        entry["rollback_started_at"] = watch_state.now()
        watch_state.save_journal(args.state_dir, journal)
        try:
            adb("-s", inventory["device"]["serial"], "shell", "pm", "enable", "--user", "0", args.package)
            if args.package not in packages(inventory["device"]["serial"], "-e"):
                raise InspectError("ADB não confirmou a restauração do pacote.")
        except InspectError as error:
            entry["status"] = "rollback_unconfirmed"
            entry["rollback_error"] = str(error)
            watch_state.save_journal(args.state_dir, journal)
            raise InspectError(f"Restauração não confirmada: {error}. Reconecte e tente rollback novamente.") from error
        entry.pop("rollback_error", None)
        entry["rollback_result"] = "enabled"
    elif states.get(args.package) == "enabled":
        entry["rollback_result"] = "já habilitado; nenhuma escrita"
    elif states.get(args.package) != "enabled":
        raise InspectError("Pacote não encontrado no relógio; restauração interrompida.")
    entry["status"] = "restored"
    entry["restored_at"] = watch_state.now()
    watch_state.save_journal(args.state_dir, journal)
    print(f"Restaurado: {args.package}.")


def main():
    parser = argparse.ArgumentParser(description="Inventário seguro do Galaxy Watch 4")
    commands = parser.add_subparsers(dest="command", required=True)
    inspect_parser = commands.add_parser("inspect", help="Ler identidade e pacotes sem alterar o relógio")
    inspect_parser.add_argument("--json", action="store_true", help="Emitir JSON para uso local")
    plan_parser = commands.add_parser("plan", help="Mostrar candidatos sem alterar o relógio")
    plan_parser.add_argument("--catalog", required=True, help="Catálogo local revisado em JSON")
    plan_parser.add_argument(
        "--dispensable", action="append", required=True, help="Função que você não usa; repetível"
    )
    plan_parser.add_argument("--json", action="store_true", help="Emitir JSON para uso local")
    snapshot_parser = commands.add_parser("snapshot", help="Guardar estado antes da primeira mudança")
    snapshot_parser.add_argument(
        "--state-dir", type=Path, default=watch_state.DEFAULT_STATE_DIR, help="Diretório privado no Mac"
    )
    apply_parser = commands.add_parser("apply", help="Desativar um candidato aprovado")
    apply_parser.add_argument("--catalog", required=True, help="Catálogo local revisado em JSON")
    apply_parser.add_argument("--dispensable", action="append", required=True)
    apply_parser.add_argument("--package", required=True)
    apply_parser.add_argument("--state-dir", type=Path, default=watch_state.DEFAULT_STATE_DIR)
    rollback_parser = commands.add_parser("rollback", help="Restaurar uma mudança registrada")
    rollback_parser.add_argument("--package", required=True)
    rollback_parser.add_argument("--state-dir", type=Path, default=watch_state.DEFAULT_STATE_DIR)
    args = parser.parse_args()

    try:
        if args.command == "snapshot":
            path = watch_state.create_snapshot(args.state_dir, inspect())
            print(f"Snapshot de configuração salvo em {path}.")
            return 0
        if args.command == "apply":
            apply_one(args)
            return 0
        if args.command == "rollback":
            rollback_one(args)
            return 0
        result = inspect() if args.command == "inspect" else plan(args.catalog, set(args.dispensable))
    except (InspectError, watch_state.StateError) as error:
        print(f"Erro: {error}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif args.command == "inspect":
        device = result["device"]
        print(f"Galaxy Watch 4: {device['model']} ({device['serial']})")
        print(f"Android {device['android_version']} · build {device['build']}")
        print(f"Pacotes: {len(result['packages'])}")
        for package in result["packages"]:
            print(f"  {package['state']:8} {package['name']}")
    else:
        device = result["device"]
        print(f"Plano para {device['model']} ({device['serial']}) · build {device['build']}")
        print(f"Funções dispensáveis: {', '.join(result['dispensable_functions'])}")
        if not result["candidates"]:
            print("Nenhum candidato habilitado encontrado no catálogo.")
        for item in result["candidates"]:
            print(
                f"[{item['group']}] {item['package']} · {item['state']} · "
                f"risco {item['risk']} · {item['operation']} "
                f"(restauração após snapshot: {item['reversal_after_snapshot']})"
            )
            print(f"  {item['reason']}")
        print("Prévia somente leitura. Nenhuma mudança foi aplicada.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
