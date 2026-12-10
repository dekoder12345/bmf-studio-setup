"""Hook sesji huba: czy w studiu BMF są nowe uwagi Nikodema, których Claude jeszcze nie przeczytał.

Po co: Nikodem zapisuje uwagi w trymerze i może zapomnieć napisać „zapisałem uwagi”. Hook (start sesji
i każda jego wiadomość, `.claude/settings.local.json` i `.codex/hooks.json` huba) wypisuje jedną linię,
gdy w aktualnej wersji jakiegoś projektu są jego otwarte uwagi spoza ostatniej `uwagi.py lista`
(pole `odczytane` w `.studio/recenzja.json`). Odłożone i przeniesione z poprzedniej wersji nie liczą się
jako nowe. Gdy nic nie ma, milczy.

Tylko czyta pliki (bez ffmpeg, bez numpy, bez studia), działa na systemowym python3 3.9, zawsze kod 0.
Wyjście: tekst na stdout (kontekst dla Claude'a). Folder studia: `--studio`, `$STUDIO_BMF` albo
~/Movies/BMF Studio.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

HUB = Path(__file__).resolve().parents[2]


def _json(p: Path):
    try:
        return json.loads(p.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def nowe_uwagi(studio: Path) -> list[dict]:
    cfg = _json(studio / '.studio' / 'studio.json') or {}
    projekty = studio / (cfg.get('folders', {}) or {}).get('projects', 'Projekty')
    out = []
    for pj in sorted(projekty.glob('*/.studio/project.json')):
        tech = pj.parent
        dane = _json(pj) or {}
        edl = _json(tech / 'edl.json') or {}
        ids = [c.get('id') for c in edl.get('clips', []) if isinstance(c, dict) and c.get('id')]
        if not ids:
            continue
        klip = max(set(ids), key=ids.count)
        notatki = (_json(tech / 'notes.json') or {}).get('notes', [])
        odczyt = set(((_json(tech / 'recenzja.json') or {}).get('odczytane') or {}).get('ids', []))
        nowe = [n for n in notatki if isinstance(n, dict) and n.get('author') == 'person' and not n.get('done')
                and n.get('clip') == klip and not n.get('odlozona') and not n.get('przeniesiona_z')
                and n.get('id') not in odczyt]
        if nowe:
            ostatnia = max(str(n.get('created') or '') for n in nowe)
            out.append({'slug': dane.get('id', tech.parent.name), 'tytul': dane.get('title', tech.parent.name),
                        'ile': len(nowe), 'ostatnia': ostatnia})
    return out


def minuty_temu(stempel: str) -> str:
    try:
        t = time.mktime(time.strptime(stempel, '%Y-%m-%d %H:%M:%S'))
    except ValueError:
        return ''
    m = int(max(0, time.time() - t) // 60)
    return 'przed chwilą' if m < 1 else f'{m} min temu' if m < 120 else f'{m // 60} h temu'


def main() -> int:
    try:
        studio = Path(os.environ.get('STUDIO_BMF') or Path.home() / 'Movies' / 'BMF Studio')
        if len(sys.argv) > 2 and sys.argv[1] == '--studio':
            studio = Path(sys.argv[2]).expanduser()
        if not (studio / '.studio' / 'studio.json').exists():
            return 0
        lista = nowe_uwagi(studio)
        if not lista:
            return 0
        czesci = [f'„{x["tytul"]}” ({x["slug"]}): {x["ile"]}, ostatnia {x["ostatnia"][11:16]} '
                  f'({minuty_temu(x["ostatnia"])})' for x in lista]
        print('[Studio BMF] Nowe uwagi Nikodema, jeszcze nieprzeczytane: ' + '; '.join(czesci) + '. '
              'Jeśli w tej rozmowie nie napisał, że skończył, zapytaj go jednym zdaniem, czy może brać się do '
              'poprawek (studia nie otwieraj). Odczytaj uwagi.py lista w środowisku tego repo: '
              f'"{HUB / "narzedzia" / "recenzja" / "uwagi.py"}" lista <slug> -o <folder produkcji>/poprawki/uwagi-studio-vNN.md')
    except Exception:   # hook nigdy nie może przeszkodzić w rozmowie
        return 0
    return 0


if __name__ == '__main__':
    sys.exit(main())
