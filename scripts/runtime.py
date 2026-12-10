"""Wspólny lokalny kontekst przenośnego instalatora i launcherów (stdlib)."""
from __future__ import annotations

import json
import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.1.0"
CONFIG = ROOT / ".local" / "config.json"
DEFAULT_STUDIO = Path.home() / "Movies" / "BMF Studio Przenośne"
DEFAULT_DATA = Path.home() / "Library" / "Application Support" / "bmf-studio-setup"
APP = ROOT / "app" / "node_modules" / "@businessmodelfirst" / "studio"
VENV = ROOT / ".venv"


def clean_env() -> dict[str, str]:
    """Nie przekazuj kluczy dostawców, telemetrii ani wstrzykiwanego kodu."""
    env = dict(os.environ)
    for key in list(env):
        upper = key.upper()
        if (upper.startswith(("OTEL_", "ARC_")) or "API_KEY" in upper
                or upper.endswith(("_TOKEN", "_SECRET"))
                or upper in {"OPENAI_API_KEY", "ANTHROPIC_API_KEY", "NODE_OPTIONS",
                             "PYTHONPATH", "PYTHONHOME", "LD_PRELOAD", "DYLD_INSERT_LIBRARIES"}):
            env.pop(key, None)
    env["PATH"] = str(Path.home() / ".local" / "bin") + os.pathsep + env.get("PATH", "")
    env["HF_HUB_OFFLINE"] = "1"
    env["TRANSFORMERS_OFFLINE"] = "1"
    env["DO_NOT_TRACK"] = "1"
    env["PYTHONNOUSERSITE"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def command(name: str) -> str:
    result = shutil.which(name, path=clean_env()["PATH"])
    if not result:
        raise RuntimeError(f"Brak polecenia {name}. Przeczytaj README.md → Wymagania.")
    return result


def config() -> dict:
    if not CONFIG.exists():
        raise RuntimeError("Najpierw uruchom ./install.sh; brak lokalnej konfiguracji.")
    result = json.loads(CONFIG.read_text(encoding="utf-8"))
    if result.get("version") != VERSION:
        raise RuntimeError("Inna wersja instalacji; ponownie uruchom ./install.sh.")
    return result


def checked_app() -> Path:
    path = APP / "package.json"
    if not path.exists():
        raise RuntimeError("Brak lokalnej aplikacji; uruchom ./install.sh.")
    pkg = json.loads(path.read_text(encoding="utf-8"))
    if pkg.get("name") != "@businessmodelfirst/studio" or pkg.get("version") != VERSION:
        raise RuntimeError("Odmowa: pakiet BMF ma inną wersję niż sprawdzona 0.1.0.")
    return APP / "bin" / "studio.js"


def local_data(data: Path) -> None:
    # BMF domyślnie słucha wyłącznie na loopback. Opcjonalny listen.json może to
    # zmienić; przenośna instalacja nie korzysta z takiej konfiguracji.
    if (data / "listen.json").exists():
        raise RuntimeError("Folder danych zawiera listen.json. Ten zestaw wymaga domyślnego dostępu lokalnego; sprawdź konfigurację przed uruchomieniem.")


def require_patch(studio: Path) -> None:
    """Nie uruchamiaj review po cichej podmianie kity przez aktualizację BMF."""
    spec = importlib.util.spec_from_file_location("_bmf_review_patch", ROOT / "narzedzia" / "recenzja" / "lataj_trymer.py")
    if not spec or not spec.loader:
        raise RuntimeError("Brak własnego narzędzia kontroli łatki.")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    state = module.stan(studio / ".studio", studio / ".studio" / "bmf-backups" / VERSION)
    if not state or any(value != "załatany" for value in state.values()):
        raise RuntimeError("Łatka trymera nie jest aktualna. Ponów ./install.sh; przy nieznanej wersji zatrzymaj aktualizację.")


def launch_studio(args: list[str]) -> int:
    cfg = config()
    entry = checked_app()
    local_data(Path(cfg["data"]))
    # Instalacja trzyma dane w osobnej lokalnej przestrzeni. Dla świadomego wyboru
    # innej przestrzeni ponów instalator --data; nie omijaj jej flagą launchera.
    if any(arg == "--data" or arg.startswith("--data=") for arg in args):
        raise RuntimeError("Folder danych ustaw przez ./install.sh --data FOLDER, nie przez launcher.")
    proc = subprocess.run([command("node"), str(entry), "--data", cfg["data"], *args], env=clean_env())
    return proc.returncode


def review(args: list[str]) -> int:
    if not args or args[0] in {"-h", "--help"}:
        print("Użycie: bin/recenzja <do-studia|uwagi|sygnal|lataj-trymer|podglad> [argumenty]\n"
              "  do-studia MP4 --tytul TYTUŁ [--slowa PLIK | --bez-transkrypcji]\n"
              "  uwagi projekty | lista | zamknij | odloz | sceny | flaga …\n"
              "  sygnal               krótki kontekst uwag dla Claude'a\n"
              "  lataj-trymer --sprawdz | --zastosuj | --cofnij\n"
              "  podglad SLUG [--no-open] [--port N]     trymer z rozszerzonymi uwagami\n"
              "Pełna pomoc: bin/recenzja <polecenie> --help")
        return 0
    mapping = {"do-studia": "do_studia.py", "uwagi": "uwagi.py", "sygnal": "sygnal.py",
               "lataj-trymer": "lataj_trymer.py"}
    if args[0] not in {*mapping, "podglad"}:
        raise RuntimeError(f"Nieznane polecenie recenzji: {args[0]}")
    cfg = config()
    cmd, extra = args[0], args[1:]
    if any(arg == "--studio" or arg.startswith("--studio=") for arg in extra):
        raise RuntimeError("Studio ustaw przez ./install.sh --studio FOLDER, nie przez launcher.")
    if cmd == "do-studia" and not any(a in {"-h", "--help", "--slowa", "--bez-transkrypcji"}
                                      or a.startswith("--slowa=") for a in extra):
        print("Tryb podglądu: pomijam transkrypcję. Aby mieć słowa, podaj --slowa PLIK.", file=sys.stderr)
        extra.append("--bez-transkrypcji")
    env = clean_env()
    env["STUDIO_BMF"] = cfg["studio"]
    if cmd == "podglad":
        if not extra:
            raise RuntimeError("Podaj SLUG projektu: bin/recenzja podglad SLUG [--no-open].")
        if not any(a == "--port" or a.startswith("--port=") for a in extra):
            extra.extend(["--port", "0"])
        if not any(a in {"-h", "--help"} for a in extra):
            require_patch(Path(cfg["studio"]))
        return subprocess.run([str(VENV / "bin" / "python"), "tools/trim.py", *extra],
                              cwd=Path(cfg["studio"]) / ".studio", env=env).returncode
    if cmd == "lataj-trymer" and not any(a == "--kopie" or a.startswith("--kopie=") for a in extra):
        extra.extend(["--kopie", str(Path(cfg["studio"]) / ".studio" / "bmf-backups" / VERSION)])
    return subprocess.run([str(VENV / "bin" / "python"),
                           str(ROOT / "narzedzia" / "recenzja" / mapping[cmd]), *extra], env=env).returncode


def main() -> int:
    try:
        if len(sys.argv) < 2:
            raise RuntimeError("Użyj bin/studio albo bin/recenzja.")
        return launch_studio(sys.argv[2:]) if sys.argv[1] == "studio" else review(sys.argv[2:])
    except (RuntimeError, ValueError, OSError) as exc:
        print(f"BŁĄD: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
