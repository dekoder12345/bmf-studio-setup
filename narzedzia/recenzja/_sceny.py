"""Sceny z projektu renderu i ujęcia z obrazu: co jest w filmie w miejscu uwagi Nikodema.

Po co: uwaga „Wymień” przy 0:31,2 mówi więcej, gdy obok stoi „scena S07 · ujęcie v5_3182 (media/IMG_3182)”.
Wtedy od razu wiadomo, który element osi renderu poprawić.

Źródła (zapisywane przy wersji w `.studio/recenzja.json`, bo plik osi w renderze zmienia się z wersjami):
- **oś renderu** (`--sceny` w `do_studia.py` / `uwagi.py sceny`): dowolny JSON z listami elementów
  na najwyższym poziomie. Element ma czas w klatkach (`from`+`dur`/`frames`/`to`, `start`+`end`, `f0`+`f1`;
  `fps` z góry pliku, także „24000/1001”) albo w sekundach (`t0`+`t1`, `od`+`do`, `start_s`+`end_s`).
  Tak wyglądają `edl/timeline.json` z szablonu, `film*.json` i `os-*.json`.
  Pomijamy listy napisów i słów (mowę i tak pokazuje transkrypt);
- **ujęcia:** cięcia obrazu wykryte filtrem `scene` ffmpeg w podglądzie studia (działa zawsze, bez renderu).
"""
from __future__ import annotations

import os
import re
import subprocess
import tempfile
from pathlib import Path

POMIJANE = {'captions', 'napisy', 'words', 'slowa', 'zdania', 'granice', 'markers', 'znaczniki'}
PRIORYTET = ('sceny', 'scenes', 'relacje', 'rozdzialy', 'shots', 'layers', 'warstwy', 'cards', 'karty',
             'overlays', 'nakladki', 'ekrany', 'aroll', 'stories')
POLA_ETYKIETY = ('nazwa', 'name', 'title', 'tytul', 'rozdzial', 'kind', 'typ', 'type', 'text', 'tekst',
                 'description', 'opis', 'src', 'plik', 'source_id', 'uklad')
PROG_SCENY = 0.3


def _fps(v) -> float | None:
    if isinstance(v, (int, float)) and v > 0:
        return float(v)
    if isinstance(v, str):
        m = re.match(r'^\s*(\d+(?:\.\d+)?)\s*(?:/\s*(\d+(?:\.\d+)?))?\s*$', v)
        if m:
            return float(m.group(1)) / float(m.group(2) or 1)
    return None


def _liczba(v) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _zakres(el: dict, fps: float | None) -> tuple[float, float] | None:
    """Element osi → (od, do) w sekundach albo None."""
    for a, b in (('t0', 't1'), ('od', 'do'), ('start_s', 'end_s')):
        x, y = _liczba(el.get(a)), _liczba(el.get(b))
        if x is not None and y is not None:
            return x, y
    if not fps:
        return None
    x = _liczba(el.get('from'))
    if x is not None:
        for k in ('dur', 'frames', 'durationInFrames'):
            d = _liczba(el.get(k))
            if d is not None:
                return x / fps, (x + d) / fps
        y = _liczba(el.get('to'))
        if y is not None:
            return x / fps, y / fps
    for a, b in (('start', 'end'), ('f0', 'f1')):
        x, y = _liczba(el.get(a)), _liczba(el.get(b))
        if x is not None and y is not None:
            return x / fps, y / fps
    return None


def _etykieta(el: dict, sciezka: str) -> str:
    czesci = []
    ident = el.get('id', el.get('n'))
    if ident is not None:
        czesci.append(str(ident) if sciezka not in ('relacje',) else f'relacja {ident}')
    for k in POLA_ETYKIETY:
        v = el.get(k)
        if isinstance(v, list) and v and all(isinstance(x, str) for x in v):
            v = ' / '.join(v)
        if isinstance(v, str) and v.strip() and v.strip() != str(ident):
            v = v.strip()
            if k in ('src', 'plik'):
                v = Path(v).name
            if any(Path(v).stem in c for c in czesci):   # „15-t3114 · t3114.mp4 · t3114” → „15-t3114”
                continue
            czesci.append(f'„{v[:60]}”' if k in ('text', 'tekst', 'title', 'tytul', 'nazwa', 'name', 'description', 'opis', 'rozdzial')
                          else v[:60])
            if len(czesci) >= 3:
                break
    return ' · '.join(czesci) or sciezka


def wczytaj_sceny(plik: Path) -> dict:
    import json
    d = json.loads(Path(plik).read_text(encoding='utf-8'))
    if isinstance(d, list):
        d = {'sceny': d}
    if not isinstance(d, dict):
        raise ValueError('oś renderu: oczekiwany obiekt JSON z listami elementów')
    fps = _fps(d.get('fps'))
    sciezki: dict[str, list] = {}
    for nazwa, lista in d.items():
        if nazwa.lower() in POMIJANE or not isinstance(lista, list):
            continue
        el = []
        for x in lista:
            if not isinstance(x, dict):
                continue
            z = _zakres(x, fps)
            if z and z[1] > z[0]:
                el.append([round(z[0], 3), round(z[1], 3), _etykieta(x, nazwa)])
        if el:
            sciezki[nazwa] = sorted(el)
    if not sciezki:
        raise ValueError(f'oś renderu {Path(plik).name}: nie znalazłem list elementów z czasem '
                         '(from+dur / start+end w klatkach przy fps albo t0+t1 w sekundach)')
    kolej = sorted(sciezki, key=lambda n: (PRIORYTET.index(n.lower()) if n.lower() in PRIORYTET else 99, n))
    return {'zrodlo': str(Path(plik).resolve()), 'fps': fps, 'sciezki': {n: sciezki[n] for n in kolej}}


def ujecia(proxy: Path, ffmpeg: str = 'ffmpeg', prog: float = PROG_SCENY) -> list[float]:
    """Czasy cięć obrazu w podglądzie (filtr scene ffmpeg, obraz zmniejszony do 320 px)."""
    with tempfile.TemporaryDirectory(prefix='ujecia-') as tmp:
        wynik = Path(tmp) / 'sceny.txt'
        with open(os.devnull, 'rb') as wej:
            subprocess.run([ffmpeg, '-nostdin', '-loglevel', 'error', '-i', str(proxy), '-an', '-vf',
                            f"scale=320:-2,select='gt(scene,{prog})',metadata=print:file={wynik.name}",
                            '-f', 'null', '-'], cwd=tmp, stdin=wej, check=True, capture_output=True, timeout=1800)
        tekst = wynik.read_text(encoding='utf-8', errors='replace') if wynik.exists() else ''
    return sorted({round(float(m), 3) for m in re.findall(r'pts_time:([\d.]+)', tekst)})


def opis_miejsca(sceny: dict | None, ciecia: list[float] | None, dlugosc: float, t0: float, t1: float | None,
                 maks_na_sciezke: int = 3, maks_sciezek: int = 4) -> list[str]:
    """Co jest w filmie w miejscu uwagi: elementy osi renderu i numer ujęcia."""
    t1 = t0 if t1 is None else t1
    out = []
    granice_scen: set[tuple[float, float]] = set()
    if sceny:
        for nazwa, el in list(sceny.get('sciezki', {}).items()):
            traf = [e for e in el if e[0] <= t1 and e[1] > t0] if t1 > t0 else [e for e in el if e[0] <= t0 < e[1]]
            if not traf:
                continue
            granice_scen.update((round(e[0], 1), round(e[1], 1)) for e in traf)
            opis = '; '.join(f'{e[2]} ({_czas(e[0])}–{_czas(e[1])})' for e in traf[:maks_na_sciezke])
            if len(traf) > maks_na_sciezke:
                opis += f'; … +{len(traf) - maks_na_sciezke}'
            out.append(f'{nazwa}: {opis}')
            if len(out) >= maks_sciezek:
                break
    if ciecia is not None and dlugosc > 0:
        granice = [0.0] + [c for c in ciecia if 0 < c < dlugosc] + [dlugosc]
        def nr(t):
            for i in range(len(granice) - 1):
                if granice[i] <= t < granice[i + 1]:
                    return i
            return len(granice) - 2
        a, b = nr(t0), nr(max(t0, t1 - 0.01))
        wszystkie = len(granice) - 1
        od, do = granice[a], granice[b + 1]
        if any(abs(x - od) <= 0.25 and abs(y - do) <= 0.25 for x, y in granice_scen) or (
                a != b and any(abs(x - od) <= 0.25 for x, _ in granice_scen) and any(abs(y - do) <= 0.25 for _, y in granice_scen)):
            return out   # ujęcia z obrazu pokrywają się z elementami osi renderu: bez powtórki
        if a == b:
            out.append(f'ujęcie {a + 1}/{wszystkie} ({_czas(granice[a])}–{_czas(granice[a + 1])})')
        else:
            out.append(f'ujęcia {a + 1}–{b + 1}/{wszystkie} ({_czas(granice[a])}–{_czas(granice[b + 1])})')
    return out


def _czas(s: float) -> str:
    m, r = divmod(max(0.0, float(s)), 60)
    return f'{int(m)}:{r:04.1f}'.replace('.', ',')
