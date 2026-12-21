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
            or name in PROTECTED_PACKAGE_NAMES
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


def require_same_watch(expected, actual):
    identity_fields = ("device_fingerprint", "model")
    if any(expected.get(field) != actual.get(field) for field in identity_fields):
        raise InspectError("O relógio conectado não corresponde ao snapshot; rollback interrompido.")


def apply_candidates(args):
    preview = plan(args.catalog, set(args.dispensable))
    if args.group is not None:
        candidates = [item for item in preview["candidates"] if item["group"] == args.group]
        approval = args.group
        selection_description = f"grupo {args.group}"
    else:
        candidates = [item for item in preview["candidates"] if item["package"] == args.package]
        approval = args.package
        selection_description = f"pacote {args.package}"
    if not candidates:
        raise InspectError("Seleção não consta como candidata habilitada no plano atual.")
    snapshot = watch_state.load_snapshot(args.state_dir)
    require_same_device(snapshot["device"], preview["device"])
    for candidate in candidates:
        if snapshot["packages"].get(candidate["package"]) != "enabled":
            raise InspectError(
                f"O snapshot não registra {candidate['package']} como habilitado. "
                "Mudanças externas não podem entrar neste plano."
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
            f"Há uma operação não confirmada para {unresolved.get('package', 'pacote desconhecido')}. "
            "Verifique o relógio e execute rollback antes de outra aplicação."
        )

    print(f"Prévia para {preview['device']['model']} · build {preview['device']['build']}")
    print(f"Seleção: {selection_description}")
    for candidate in candidates:
        print(
            f"  {candidate['package']} · enabled · risco: {candidate['risk']} · "
            f"{candidate['operation']}"
        )
        print(f"    {candidate['reason']}")
    print("Operação: disable-user --user 0; restauração: enable --user 0")
    try:
        confirmation = input(f"Digite {approval} para aprovar: ")
    except EOFError as error:
        raise InspectError("Aprovação ausente; nenhuma mudança foi aplicada.") from error
    if confirmation != approval:
        raise InspectError("Aprovação não corresponde; nenhuma mudança foi aplicada.")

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
                    f"Há uma tentativa não confirmada para {name}; verifique o relógio e execute rollback."
                )
            active_entries[name] = previous

    approved_conflicts = set()
    for name, previous in active_entries.items():
        if previous.get("after_state", "disabled") == "enabled":
            raise InspectError(f"O histórico ativo de {name} não permite outra desativação segura.")
        print(
            f"Conflito: {name} estava desativado pelo CLI, mas agora está habilitado. "
            "Uma ação externa pode ter alterado o relógio."
        )
        try:
            conflict_confirmation = input(f"Digite {name} para desativar mesmo assim: ")
        except EOFError as error:
            raise InspectError("Confirmação ausente; nenhuma mudança foi aplicada.") from error
        if conflict_confirmation != name:
            raise InspectError("Conflito não aprovado; nenhuma mudança foi aplicada.")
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
            entry["error"] = f"Verificação antes da escrita falhou: {error}"
            watch_state.save_journal(args.state_dir, journal)
            raise InspectError(
                f"Grupo interrompido antes de escrever {name}; confirme o relógio e execute rollback. {error}"
            ) from error
        latest_states = {item["name"]: item["state"] for item in latest["packages"]}
        if latest_states.get(name) != "enabled":
            entry["status"] = "external_conflict"
            entry["expected_state"] = "enabled"
            entry["observed_state"] = latest_states.get(name, "missing")
            entry["detected_at"] = watch_state.now()
            watch_state.save_journal(args.state_dir, journal)
            raise InspectError(
                f"Conflito: o estado de {name} mudou após a prévia e a aprovação "
                f"({entry['observed_state']}); nenhuma escrita foi feita para esse pacote."
            )
        try:
            adb("-s", preview["device"]["serial"], "shell", "pm", "disable-user", "--user", "0", name)
            if name not in packages(preview["device"]["serial"], "-d"):
                raise InspectError("ADB não confirmou a desativação do pacote.")
        except InspectError as error:
            entry["status"] = "unconfirmed"
            entry["error"] = str(error)
            watch_state.save_journal(args.state_dir, journal)
            raise InspectError(
                f"Grupo interrompido após falha em {name}; a tentativa foi registrada. "
                f"Mudança não confirmada: {error}. Verifique o relógio e execute rollback."
            ) from error
        entry["status"] = "applied"
        entry["finished_at"] = watch_state.now()
        watch_state.save_journal(args.state_dir, journal)
        print(f"Desativado: {name}. O histórico local permite rollback.")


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
        raise InspectError("Nenhuma mudança ativa registrada para este pacote.")
    inventory = inspect()
    require_same_watch(snapshot["device"], inventory["device"])
    build_changed = any(
        snapshot["device"].get(field) != inventory["device"].get(field)
        for field in ("android_version", "build")
    )
    if snapshot["packages"].get(args.package) != "enabled":
        raise InspectError("O snapshot não permite restaurar este pacote com segurança.")
    states = {item["name"]: item["state"] for item in inventory["packages"]}
    current = states.get(args.package)
    if current not in {"enabled", "disabled"}:
        raise InspectError("Pacote não encontrado no relógio; restauração interrompida.")
    before_state = entry.get("before_state", "enabled")
    after_state = entry.get("after_state", "disabled")
    if current == after_state:
        print(f"Restauração: {args.package} está {current}; o CLI registrou {after_state}.")
        print(f"Estado-alvo antes da mudança: {before_state}.")
        if build_changed:
            print(
                f"A versão ou build mudou desde o snapshot: {snapshot['device'].get('build')} "
                f"→ {inventory['device'].get('build')}. Confirme a restauração desta operação registrada."
            )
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
            if before_state == "enabled":
                adb("-s", inventory["device"]["serial"], "shell", "pm", "enable", "--user", "0", args.package)
            elif before_state == "disabled":
                adb("-s", inventory["device"]["serial"], "shell", "pm", "disable-user", "--user", "0", args.package)
            else:
                raise InspectError("Estado original registrado desconhecido; rollback interrompido.")
            expected_flag = "-e" if before_state == "enabled" else "-d"
            if args.package not in packages(inventory["device"]["serial"], expected_flag):
                raise InspectError("ADB não confirmou a restauração do pacote.")
        except InspectError as error:
            entry["status"] = "rollback_unconfirmed"
            entry["rollback_error"] = str(error)
            watch_state.save_journal(args.state_dir, journal)
            raise InspectError(f"Restauração não confirmada: {error}. Reconecte e tente rollback novamente.") from error
        entry.pop("rollback_error", None)
        entry["rollback_result"] = before_state
    elif current == before_state:
        print(
            f"Conflito resolvido sem escrita: {args.package} foi alterado fora do CLI e já está "
            f"no estado-alvo {before_state}."
        )
        entry["rollback_result"] = f"já {before_state}; nenhuma escrita"
    else:
        raise InspectError("Estado do pacote divergiu do histórico; rollback interrompido.")
    entry["status"] = "restored"
    entry["restored_at"] = watch_state.now()
    watch_state.save_journal(args.state_dir, journal)
    print(f"Restaurado: {args.package}.")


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
        raise InspectError("Nenhuma mudança ativa registrada para rollback total.")
    print(f"Prévia do rollback total: {len(operations)} operação(ões) registrada(s), em ordem inversa.")
    for name in operations:
        print(f"  {name}")
    try:
        confirmation = input("Digite ALL para restaurar as mudanças registradas: ")
    except EOFError as error:
        raise InspectError("Confirmação ausente; nenhuma restauração foi aplicada.") from error
    if confirmation != "ALL":
        raise InspectError("Aprovação do rollback total não corresponde; nenhuma restauração foi aplicada.")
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
        raise InspectError("Rollback total incompleto; reconecte ADB e tente novamente. " + "; ".join(failures))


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
    apply_selection = apply_parser.add_mutually_exclusive_group(required=True)
    apply_selection.add_argument("--group", help="Aplicar todos os candidatos aprovados de um grupo")
    apply_selection.add_argument("--package", help="Aplicar somente um candidato aprovado")
    apply_parser.add_argument("--state-dir", type=Path, default=watch_state.DEFAULT_STATE_DIR)
    rollback_parser = commands.add_parser("rollback", help="Restaurar mudanças registradas")
    rollback_selection = rollback_parser.add_mutually_exclusive_group(required=True)
    rollback_selection.add_argument("--package", help="Restaurar uma mudança registrada para este pacote")
    rollback_selection.add_argument("--all", action="store_true", help="Reverter todas as mudanças registradas")
    rollback_parser.add_argument("--state-dir", type=Path, default=watch_state.DEFAULT_STATE_DIR)
    args = parser.parse_args()

    try:
        if args.command == "snapshot":
            path = watch_state.create_snapshot(args.state_dir, inspect())
            print(f"Snapshot de configuração salvo em {path}.")
            return 0
        if args.command == "apply":
            apply_candidates(args)
            return 0
        if args.command == "rollback":
            rollback_all(args) if args.all else rollback_one(args)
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
