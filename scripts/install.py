#!/usr/bin/env python3
"""Instalacja przypiętego BMF 0.1.0 i własnego zestawu recenzji na macOS.

Nie uruchamia setup.sh BMF: do oglądania, importu MP4 i uwag nie potrzeba
Whispera, torch ani zależności animacji. Inicjalizacja HTTP działa wyłącznie
na loopback z osobnym folderem danych i jest zamykana przed wyjściem.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import venv
from pathlib import Path

from runtime import (APP, CONFIG, DEFAULT_DATA, DEFAULT_STUDIO, ROOT, VERSION,
                     VENV, checked_app, clean_env, command, local_data, require_patch)

MARKER = "bmf-studio-setup.json"
BLOCK_BEGIN = "<!-- bmf-studio-setup:begin -->"
BLOCK_END = "<!-- bmf-studio-setup:end -->"
TOOLS = ("tools/ingest.py", "tools/catalog.py", "tools/notes.py", "trimmer/app.js",
         "trimmer/app.css", "studio.json")


def run(args: list[str], *, cwd: Path | None = None) -> None:
    result = subprocess.run(args, cwd=cwd or ROOT, env=clean_env())
    if result.returncode:
        raise RuntimeError(f"Polecenie zakończyło się kodem {result.returncode}: {Path(args[0]).name}")


def read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.chmod(temp, 0o600)
    temp.replace(path)


def cloud_path(path: Path) -> bool:
    actual = path.expanduser().resolve()
    home = Path.home().resolve()
    for base in (home / "Desktop", home / "Documents", home / "Library" / "Mobile Documents",
                 home / "Library" / "CloudStorage"):
        try:
            actual.relative_to(base.resolve())
            return True
        except ValueError:
            pass
    return any(part.endswith(".icloud") for part in actual.parts)


def prerequisites() -> dict[str, str]:
    if platform.system() != "Darwin" or platform.machine() not in {"arm64", "x86_64"}:
        raise RuntimeError("Ten instalator obsługuje macOS Apple Silicon i Intel.")
    if not (3, 10) <= sys.version_info[:2] < (3, 14):
        raise RuntimeError("Potrzebny Python 3.10–3.13 (zalecany 3.11 lub 3.13).")
    paths = {name: command(name) for name in ("node", "npm", "ffmpeg", "ffprobe")}
    node = subprocess.check_output([paths["node"], "-p", "JSON.stringify({version:process.versions.node,platform:process.platform,arch:process.arch})"],
                                   env=clean_env(), text=True)
    info = json.loads(node)
    if int(info["version"].split(".")[0]) < 20:
        raise RuntimeError("Potrzebny Node.js >=20; zainstaluj aktualne LTS z nodejs.org.")
    if info["platform"] != "darwin" or info["arch"] not in {"arm64", "x64"}:
        raise RuntimeError("Node musi mieć build macOS arm64 albo x64.")
    paths["arch"] = info["arch"]
    return paths


def validate_target(studio: Path, data: Path) -> None:
    if cloud_path(ROOT) or cloud_path(studio) or cloud_path(data):
        raise RuntimeError("Repo, studio i dane umieść poza Pulpitem, Dokumentami i folderami chmurowymi. Zalecane: ~/Developer i ~/Movies.")
    real_data = Path.home() / "Library" / "Application Support" / "com.businessmodelfirst.creatorstudio"
    real_studio = Path.home() / "Movies" / "BMF Studio"
    if data == real_data.resolve() or studio == real_studio.resolve():
        raise RuntimeError("Odmowa użycia domyślnej przestrzeni istniejącej aplikacji BMF. Wybierz osobny nowy folder.")
    if studio == data or studio in data.parents or data in studio.parents:
        raise RuntimeError("Studio i dane serwera muszą być osobnymi folderami, nie wewnątrz siebie.")
    for directory in (studio, data):
        if directory == ROOT or directory in ROOT.parents or ROOT in directory.parents:
            raise RuntimeError("Studio i dane nie mogą być wewnątrz repo ani zawierać repo.")
        if directory.is_symlink():
            raise RuntimeError(f"Folder docelowy nie może być dowiązaniem: {directory}")
        if directory.exists() and not directory.is_dir():
            raise RuntimeError(f"To nie folder: {directory}")
    if studio.exists() and any(studio.iterdir()) and not (studio / ".studio" / MARKER).is_file():
        raise RuntimeError("Wybrany folder studia zawiera pliki i nie należy do tego instalatora. Wybierz nowy pusty folder; istniejące studio pozostaje nietknięte.")
    if data.exists() and any(data.iterdir()) and not (data / MARKER).is_file():
        raise RuntimeError("Wybrany folder danych jest już używany bez markera instalatora. Wybierz nowy pusty --data.")
    for marker in (studio / ".studio" / MARKER, data / MARKER):
        if marker.exists():
            obj = read(marker)
            if obj.get("version") != VERSION or obj.get("studio") != str(studio) or obj.get("data") != str(data):
                raise RuntimeError("Marker instalacji wskazuje inną wersję lub parę studio/dane. Wybierz nowe foldery.")
    local_data(data)


def api(port: int, endpoint: str, payload: dict, token: str | None = None) -> dict:
    headers = {"Content-Type": "application/json"}
    if token:
        headers.update({"Authorization": f"Bearer {token}", "X-Arc-Scope": "app"})
    request = urllib.request.Request(f"http://127.0.0.1:{port}/{endpoint}",
                                     data=json.dumps(payload).encode("utf-8"), headers=headers)
    # Nie używaj proxy ze środowiska nawet dla localhost.
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=20) as response:
        return json.load(response)


def require_stopped(data: Path) -> None:
    """Nie wymieniaj plików npm ani kity pod działającym procesem aplikacji."""
    if (data / "port.json").is_file():
        try:
            old_port = int(read(data / "port.json")["actualPort"])
            with socket.create_connection(("127.0.0.1", old_port), timeout=1):
                raise RuntimeError("Folder danych ma działający serwer. Zamknij jego terminal przed ponowną instalacją.")
        except (OSError, ValueError, KeyError):
            pass


def bootstrap(studio: Path, data: Path, node: str) -> None:
    require_stopped(data)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    # --port wymusza własny proces zamiast dołączenia do innej instancji.
    # URL z ticketem parowania nie trafia do logu instalatora.
    proc = subprocess.Popen([node, str(checked_app()), "--no-open", "--data", str(data), "--port", str(port)],
                            env=clean_env(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            start_new_session=True)
    try:
        token = None
        deadline = time.monotonic() + 40
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                raise RuntimeError("Serwer BMF nie uruchomił się; sprawdź wersję pakietu i zgodność architektury.")
            try:
                state = read(data / "port.json")
                actual = int(state["actualPort"])
                secret = (data / "local-secret").read_text(encoding="utf-8").strip()
                token = api(actual, "route/pair", {"k": secret})["token"]
                port = actual
                break
            except (OSError, ValueError, KeyError, urllib.error.URLError):
                time.sleep(0.15)
        if not token:
            raise RuntimeError("Minął czas oczekiwania na lokalny serwer BMF (40 s).")
        result = api(port, "command/openStudioFolder", {"folder": str(studio), "create": True, "language": "pl"}, token)
        if not result.get("ok"):
            raise RuntimeError("BMF odmówiło utworzenia folderu studia.")
        api(port, "command/studioState", {}, token)
        missing = [name for name in TOOLS if not (studio / ".studio" / name).is_file()]
        if missing or not (studio / "CLAUDE.md").is_file():
            raise RuntimeError(f"Niekompletny kit studia po inicjalizacji: {', '.join(missing)}")
    finally:
        # Własna grupa procesu, nigdy killall/pkill innych studiów.
        if proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait(timeout=5)


def setup_venv() -> None:
    python = VENV / "bin" / "python"
    valid = python.exists() and subprocess.run(
        [str(python), "-c", "import sys, pip; assert (3,10) <= sys.version_info[:2] < (3,14)"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=clean_env()).returncode == 0
    if not valid:
        if VENV.is_symlink():
            raise RuntimeError("Repo .venv jest obcym dowiązaniem; nie podmieniam środowiska. Wybierz czysty klon.")
        if VENV.exists():
            # Częściowy venv (np. po przerwaniu ensurepip) zachowujemy jako kopię.
            # Na macOS Python dostarczony przez uv wymaga dowiązania binarki,
            # inaczej jej @rpath nie odnajduje libpython w skopiowanym katalogu.
            backup = ROOT / ".local" / f"venv-niesprawny-{time.time_ns()}"
            backup.parent.mkdir(parents=True, exist_ok=True)
            VENV.rename(backup)
        print("Zakładam lokalne środowisko Python (tylko numpy).", flush=True)
        venv.EnvBuilder(with_pip=True, symlinks=True).create(VENV)
    run([str(VENV / "bin" / "python"), "-m", "pip", "--disable-pip-version-check", "install",
         "--only-binary=:all:", "-r", str(ROOT / "requirements.txt")])


def link_venv(studio: Path) -> None:
    link = studio / ".studio" / ".venv"
    if link.is_symlink():
        if link.resolve() != VENV.resolve():
            raise RuntimeError("Studio wskazuje inne środowisko Python. Nie podmieniam go; wybierz nowe studio.")
    elif link.exists():
        # Nigdy nie usuwaj istniejącego środowiska lub danych użytkownika.
        run([str(link / "bin" / "python"), "-c", "import numpy"])
    else:
        link.symlink_to(VENV, target_is_directory=True)


def instructions(studio: Path) -> None:
    source = ROOT / "templates" / "RECENZJA.md"
    if not source.is_file():
        raise RuntimeError("Brak templates/RECENZJA.md w repo instalatora.")
    text = source.read_text(encoding="utf-8").replace("__REPO__", str(ROOT)).replace("__STUDIO__", str(studio))
    target = studio / "CLAUDE.md"
    current = target.read_text(encoding="utf-8")
    if BLOCK_BEGIN in current:
        if BLOCK_END not in current:
            raise RuntimeError("Niekompletny blok instrukcji w CLAUDE.md; nie nadpisuję pliku.")
        before, tail = current.split(BLOCK_BEGIN, 1)
        _, after = tail.split(BLOCK_END, 1)
        current = before.rstrip() + "\n" + after.lstrip("\n")
    target.write_text(current.rstrip() + "\n\n" + BLOCK_BEGIN + "\n" + text.rstrip()
                      + "\n" + BLOCK_END + "\n", encoding="utf-8")
    (studio / ".studio" / "RECENZJA.md").write_text(text, encoding="utf-8")


def check(studio: Path, data: Path, paths: dict[str, str]) -> None:
    checked_app()
    platform_pkg = ROOT / "app" / "node_modules" / "@businessmodelfirst" / f"studio-darwin-{paths['arch']}"
    if read(platform_pkg / "package.json").get("version") != VERSION:
        raise RuntimeError("Brak zgodnego pakietu platformowego BMF.")
    missing = [name for name in TOOLS if not (studio / ".studio" / name).is_file()]
    if missing:
        raise RuntimeError("Braki w studiu: " + ", ".join(missing))
    run([str(VENV / "bin" / "python"), "-c", "import numpy; assert numpy.__version__ == '2.2.6'"])
    run([str(studio / ".studio" / ".venv" / "bin" / "python"), "-c", "import numpy"])
    run([str(VENV / "bin" / "python"), str(ROOT / "narzedzia" / "recenzja" / "lataj_trymer.py"),
         "--studio", str(studio), "--kopie", str(studio / ".studio" / "bmf-backups" / VERSION), "--sprawdz"])
    require_patch(studio)
    cfg = read(CONFIG)
    if cfg.get("studio") != str(studio) or cfg.get("data") != str(data) or cfg.get("version") != VERSION:
        raise RuntimeError("Lokalna konfiguracja nie odpowiada sprawdzanym folderom.")
    print(f"OK: BMF {VERSION}, {paths['arch']}; Python/numpy, ffmpeg/ffprobe, studio i łatka sprawdzone.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Przenośne BMF Studio 0.1.0 + recenzja. Bez otwierania przeglądarki.")
    parser.add_argument("--studio", type=Path, help=f"nowy osobny folder studia (domyślnie {DEFAULT_STUDIO})")
    parser.add_argument("--data", type=Path, help=f"osobny folder danych serwera (domyślnie {DEFAULT_DATA})")
    parser.add_argument("--check", action="store_true", help="tylko kontrola instalacji; bez pobierania i uruchamiania serwera")
    args = parser.parse_args(argv)
    try:
        saved = read(CONFIG) if CONFIG.is_file() else {}
        studio = (args.studio or Path(saved.get("studio", DEFAULT_STUDIO))).expanduser().resolve()
        data = (args.data or Path(saved.get("data", DEFAULT_DATA))).expanduser().resolve()
        paths = prerequisites()
        validate_target(studio, data)
        if args.check:
            check(studio, data, paths)
            return 0
        require_stopped(data)
        # Nie uruchamiamy kodu lifecycle pakietów npm.
        print("Instaluję przypięty pakiet BMF 0.1.0 z lockfile (npm ci --ignore-scripts).", flush=True)
        run([paths["npm"], "ci", "--ignore-scripts", "--no-audit", "--no-fund", "--include=optional"], cwd=ROOT / "app")
        checked_app()
        setup_venv()
        studio.mkdir(parents=True, exist_ok=True)
        data.mkdir(parents=True, exist_ok=True)
        marker = {"schema": 1, "version": VERSION, "studio": str(studio), "data": str(data)}
        write(data / MARKER, marker)
        if not all((studio / ".studio" / name).is_file() for name in TOOLS):
            print("Inicjalizuję nowe studio lokalnie (bez przeglądarki i bez konta BMF).", flush=True)
            # Marker pozostałby z częściowym kitem tylko w wybranym własnym studiu.
            write(studio / ".studio" / MARKER, marker)
            bootstrap(studio, data, paths["node"])
        link_venv(studio)
        print("Nakładam sprawdzoną łatkę trymera i instrukcje recenzji.", flush=True)
        run([str(VENV / "bin" / "python"), str(ROOT / "narzedzia" / "recenzja" / "lataj_trymer.py"),
             "--studio", str(studio), "--kopie", str(studio / ".studio" / "bmf-backups" / VERSION), "--zastosuj"])
        instructions(studio)
        write(studio / ".studio" / MARKER, marker)
        write(CONFIG, {**marker, "mode": "review"})
        check(studio, data, paths)
        print(f"Gotowe. Studio: {studio}\nUruchom na żądanie: {ROOT / 'bin' / 'studio'}\nPomoc recenzji: {ROOT / 'bin' / 'recenzja'} --help")
        return 0
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, urllib.error.URLError) as exc:
        print(f"BŁĄD: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Przerwano instalację; własny proces inicjalizacji został zamknięty.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
