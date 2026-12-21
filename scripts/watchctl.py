#!/usr/bin/env python3
"""Read-only Galaxy Watch inventory through ADB."""

import argparse
import json
import re
import subprocess
import sys


WATCH4_MODELS = re.compile(r"SM-R(?:860|865|870|875|880|885|890|895)[A-Z]?")
PACKAGE_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)+")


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
        },
        "packages": [
            {"name": name, "state": "enabled" if name in enabled else "disabled"}
            for name in sorted(enabled | disabled)
        ],
    }


def main():
    parser = argparse.ArgumentParser(description="Inventário seguro do Galaxy Watch 4")
    commands = parser.add_subparsers(dest="command", required=True)
    inspect_parser = commands.add_parser("inspect", help="Ler identidade e pacotes sem alterar o relógio")
    inspect_parser.add_argument("--json", action="store_true", help="Emitir JSON para uso local")
    args = parser.parse_args()

    try:
        inventory = inspect()
    except InspectError as error:
        print(f"Erro: {error}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(inventory, ensure_ascii=False, indent=2))
    else:
        device = inventory["device"]
        print(f"Galaxy Watch 4: {device['model']} ({device['serial']})")
        print(f"Android {device['android_version']} · build {device['build']}")
        print(f"Pacotes: {len(inventory['packages'])}")
        for package in inventory["packages"]:
            print(f"  {package['state']:8} {package['name']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
