"""Wspólne funkcje obszaru `recenzja/`: folder studia BMF, biblioteka, projekty, edl i notatki na osi.

BMF Creator Studio (karta: `narzedzia/zewnetrzne/bmf-studio.md`) trzyma wszystko w zwykłych plikach:
- `<studio>/.studio/library/manifest.json`: id klipu → plik źródłowy (ścieżka względem `.studio/`), czas, fps, wymiary;
- `<studio>/.studio/library/proxies|transcripts|notes/<id>.*`: podgląd 720p, słowa w czasie, opis klipu;
- `<studio>/Projekty/<tytuł>/.studio/project.json` (`id` = slug), `edl.json` (lista klipów `id`/`in`/`out`),
  `notes.json` (notatki na osi czasu: `{"notes": [{id, kind, text, src, len, author, created, done, clip}]}`).

Notatka jest przypięta do klatki ŹRÓDŁA (`clip` + `src` w sekundach), więc przy jednym klipie na całą wersję
(tak wgrywa `do_studia.py`) `src` to po prostu czas w pliku wersji.

Narzędzia studia (`.studio/tools/*.py`) uruchamiamy jego własnym Pythonem (`.studio/.venv`), bez naszych
kluczy w środowisku (jak wrapper `~/Developer/narzedzia-zew/bin/bmf-studio`) i z `HF_HUB_OFFLINE=1`.
Samego studia (serwera, przeglądarki) te narzędzia nigdy nie uruchamiają.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import subprocess
import time
import unicodedata
from pathlib import Path

STUDIO_DOMYSLNE = Path.home() / 'Movies' / 'BMF Studio'

# rodzaje notatek: cztery studia + trzy z łatki trymera (`lataj_trymer.py`)
RODZAJE = {
    'fix': 'Do poprawy', 'cut': 'Usuń', 'replace': 'Wymień', 'transition': 'Przejście',
    'animation': 'Animacja', 'idea': 'Pomysł', 'note': 'Notatka',
}
KTO = {'person': 'Nikodem', 'ai': 'Claude'}

KLUCZE_DO_USUNIECIA = ('GEMINI_API_KEY', 'GOOGLE_API_KEY', 'EXA_API_KEY', 'HUNTER_API_KEY', 'OPENAI_API_KEY',
                       'ANTHROPIC_API_KEY', 'ELEVENLABS_API_KEY', 'OTEL_EXPORTER_OTLP_ENDPOINT')


class BladStudia(Exception):
    """Błąd, który narzędzie zgłasza z kodem 1 i czytelnym opisem."""


# ── zapis ────────────────────────────────────────────────────────────────────────────────────────

def wczytaj_json(p: Path, domyslnie=None):
    try:
        return json.loads(Path(p).read_text(encoding='utf-8'))
    except FileNotFoundError:
        return domyslnie
    except json.JSONDecodeError as e:
        raise BladStudia(f'uszkodzony JSON: {p} ({e})') from e


def zapisz_json(p: Path, dane) -> Path:
    """Zapis przez plik tymczasowy i zmianę nazwy (trymer czyta notatki w trakcie pracy)."""
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f'.{p.name}.tmp')
    tmp.write_text(json.dumps(dane, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    os.replace(tmp, p)
    return p


def zapisz_tekst(p: Path, tekst: str) -> Path:
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f'.{p.name}.tmp')
    tmp.write_text(tekst, encoding='utf-8')
    os.replace(tmp, p)
    return p


def slug_z(tekst: str) -> str:
    """„Film przykładowy” → „film-przykladowy”."""
    t = unicodedata.normalize('NFKD', tekst.replace('ł', 'l').replace('Ł', 'L'))
    t = ''.join(c for c in t if not unicodedata.combining(c)).lower()
    return re.sub(r'[^a-z0-9]+', '-', t).strip('-') or 'projekt'


def czas(s: float | None) -> str:
    """Sekundy → „1:05,4” (czas w filmie do raportów)."""
    if s is None:
        return '—'
    m, r = divmod(max(0.0, float(s)), 60)
    return f'{int(m)}:{r:04.1f}'.replace('.', ',')


def sekundy(s: float) -> str:
    """0.84 → „0,8 s”."""
    return f'{float(s):.1f} s'.replace('.', ',')


def teraz() -> str:
    return time.strftime('%Y-%m-%d %H:%M:%S')


# ── studio ───────────────────────────────────────────────────────────────────────────────────────

class Studio:
    def __init__(self, folder: str | Path | None = None):
        self.root = Path(folder or os.environ.get('STUDIO_BMF') or STUDIO_DOMYSLNE).expanduser()
        self.kit = self.root / '.studio'
        if not (self.kit / 'studio.json').exists():
            raise BladStudia(f'to nie jest folder studia BMF (brak .studio/studio.json): {self.root}')
        self.config = wczytaj_json(self.kit / 'studio.json', {})
        foldery = self.config.get('folders', {})
        self.nagrania = self.root / foldery.get('footage', 'Nagrania')
        self.projekty = self.root / foldery.get('projects', 'Projekty')
        self.biblioteka = self.kit / 'library'
        self.python = self.kit / '.venv' / 'bin' / 'python'
        self.narzedzia = self.kit / 'tools'

    # biblioteka
    def manifest(self) -> dict:
        return (wczytaj_json(self.biblioteka / 'manifest.json', {}) or {}).get('clips', {})

    def id_klipu(self, plik: Path) -> str | None:
        cel = Path(plik).resolve()
        for cid, m in self.manifest().items():
            if (self.kit / m.get('source', '')).resolve() == cel:
                return cid
        return None

    def plik_klipu(self, cid: str) -> Path | None:
        m = self.manifest().get(cid)
        return (self.kit / m['source']).resolve() if m and m.get('source') else None

    def proxy(self, cid: str) -> Path:
        return self.biblioteka / 'proxies' / f'{cid}.mp4'

    def transkrypt(self, cid: str) -> Path:
        return self.biblioteka / 'transcripts' / f'{cid}.json'

    def slowa_klipu(self, cid: str) -> list[tuple[float, float, str]]:
        d = wczytaj_json(self.transkrypt(cid), {}) or {}
        return [(float(w['start']), float(w['end']), str(w['w']).strip())
                for s in d.get('segments', []) for w in s.get('words', []) if str(w.get('w', '')).strip()]

    # projekty
    def lista_projektow(self) -> list['Projekt']:
        out = []
        for pj in sorted(self.projekty.glob('*/.studio/project.json')):
            d = wczytaj_json(pj, {}) or {}
            if d.get('id'):
                out.append(Projekt(self, pj.parent.parent, d))
        return out

    def projekt(self, slug: str) -> 'Projekt | None':
        return next((p for p in self.lista_projektow() if p.slug == slug), None)

    # narzędzia studia
    def srodowisko(self) -> dict:
        env = {k: v for k, v in os.environ.items() if k not in KLUCZE_DO_USUNIECIA}
        env['HF_HUB_OFFLINE'] = '1'
        env['PATH'] = f"{Path.home() / '.local' / 'bin'}:{env.get('PATH', '/usr/bin:/bin')}"
        return env

    def uruchom(self, narzedzie: str, *args: str, limit: int = 3600) -> subprocess.CompletedProcess:
        if not self.python.exists():
            raise BladStudia(f'brak Pythona studia: {self.python} (setup studia: .studio/setup.sh)')
        skrypt = self.narzedzia / narzedzie
        if not skrypt.exists():
            raise BladStudia(f'brak narzędzia studia: {skrypt}')
        with open(os.devnull, 'rb') as wejscie:
            r = subprocess.run([str(self.python), str(skrypt), *args], cwd=self.kit, env=self.srodowisko(),
                               stdin=wejscie, capture_output=True, text=True, timeout=limit)
        if r.returncode != 0:
            raise BladStudia(f'{narzedzie} zakończył się kodem {r.returncode}:\n{(r.stdout + r.stderr)[-1500:]}')
        return r


class Projekt:
    def __init__(self, studio: Studio, folder: Path, dane: dict):
        self.studio = studio
        self.folder = folder
        self.dane = dane
        self.slug = dane['id']
        self.tytul = dane.get('title', folder.name)
        self.tech = folder / '.studio'

    @property
    def edl_plik(self) -> Path:
        return self.tech / 'edl.json'

    def edl(self) -> dict:
        return wczytaj_json(self.edl_plik, {}) or {}

    def klipy(self) -> list[dict]:
        return [c for c in self.edl().get('clips', []) if 'id' in c]

    def aktualny_klip(self) -> str | None:
        """Wersja, którą pokazuje projekt: id klipu z edl (przy kilku różnych: najczęstszy)."""
        ids = [c['id'] for c in self.klipy()]
        return max(set(ids), key=ids.count) if ids else None

    def szkic(self) -> Path:
        return self.tech / 'work' / 'trim' / 'edl.draft.json'

    # znacznik huba: wersje wgrane przez do_studia.py
    def znacznik_plik(self) -> Path:
        return self.tech / 'recenzja.json'

    def znacznik(self) -> dict:
        return wczytaj_json(self.znacznik_plik(), {}) or {}

    def zapisz_znacznik(self, **pola) -> None:
        d = self.znacznik()
        d.update(pola)
        d.setdefault('opis', 'wersje wgrane z huba Video Edycja (narzedzia/recenzja/do_studia.py)')
        zapisz_json(self.znacznik_plik(), d)

    def wersje_huba(self) -> list[dict]:
        return self.znacznik().get('wersje', [])

    def dopisz_wersje(self, wpis: dict) -> None:
        """Wpis wersji (klucz: klip). Ponowne wgranie tej samej wersji zachowuje pola, których nie podano."""
        stare = {w.get('klip'): w for w in self.wersje_huba()}
        wpis = {**stare.get(wpis.get('klip'), {}), **{k: v for k, v in wpis.items() if v is not None}}
        self.zapisz_znacznik(wersje=[w for w in self.wersje_huba() if w.get('klip') != wpis.get('klip')] + [wpis])

    def wersja_klipu(self, klip: str | None) -> dict:
        return next((w for w in self.wersje_huba() if w.get('klip') == klip), {}) if klip else {}

    def ustaw_wersje(self, klip: str, **pola) -> None:
        wersje = self.wersje_huba()
        for w in wersje:
            if w.get('klip') == klip:
                w.update(pola)
                break
        else:
            raise BladStudia(f'projekt {self.slug}: klip {klip} nie był wgrany przez do_studia.py')
        self.zapisz_znacznik(wersje=wersje)

    def szkic_niezapisany(self) -> bool:
        """W trymerze są zmiany bez ⌘S: kopia robocza nowsza niż edl i z historią zmian."""
        sz = self.szkic()
        if not sz.exists() or not self.edl_plik.exists():
            return False
        d = wczytaj_json(sz, {}) or {}
        return sz.stat().st_mtime > self.edl_plik.stat().st_mtime and len(d.get('hist', [])) > 1

    # notatki
    def notatki_plik(self) -> Path:
        return self.tech / 'notes.json'

    def notatki(self) -> list[dict]:
        d = wczytaj_json(self.notatki_plik(), {}) or {}
        return d.get('notes', []) if isinstance(d, dict) else []

    def zapisz_notatki(self, notatki: list[dict]) -> None:
        zapisz_json(self.notatki_plik(), {'notes': notatki})

    def otwarte_uwagi(self, klip: str | None = None, z_odlozonymi: bool = False) -> list[dict]:
        """Otwarte uwagi Nikodema; odłożone (`uwagi.py odloz`, pomysły na później) tylko na życzenie."""
        return [n for n in self.notatki() if n.get('author') == 'person' and not n.get('done')
                and (klip is None or n.get('clip') == klip) and (z_odlozonymi or not n.get('odlozona'))]

    def nowa_notatka(self, tekst: str, src: float, dlugosc: float = 0.0, rodzaj: str = 'note',
                     klip: str | None = None, autor: str = 'ai', **pola) -> dict:
        if rodzaj not in RODZAJE:
            raise BladStudia(f'rodzaj notatki: jeden z {", ".join(RODZAJE)}')
        klip = klip or self.aktualny_klip()
        if not klip:
            raise BladStudia(f'projekt {self.slug} nie ma klipu w edl.json')
        return {'id': f'n-{secrets.token_hex(3)}', 'kind': rodzaj, 'text': tekst.strip(), 'src': round(float(src), 3),
                'len': round(max(0.0, float(dlugosc)), 3), 'author': autor, 'created': teraz(), 'done': False,
                'clip': klip, **pola}

    def dodaj_notatke(self, tekst: str, src: float, dlugosc: float = 0.0, rodzaj: str = 'note',
                      klip: str | None = None, autor: str = 'ai', **pola) -> dict:
        n = self.nowa_notatka(tekst, src, dlugosc, rodzaj, klip, autor, **pola)
        self.dopisz_notatki([n])
        return n

    def dopisz_notatki(self, nowe: list[dict], zmiany: dict[str, dict] | None = None) -> None:
        """Jeden zapis: nowe notatki i zmiany pól starych (id → pola). Świeży odczyt, żeby nie zgubić
        notatek dodanych w międzyczasie w trymerze."""
        notatki = self.notatki()
        for n in notatki:
            if zmiany and n.get('id') in zmiany:
                n.update(zmiany[n['id']])
        self.zapisz_notatki(notatki + list(nowe))


def klon_pliku(zrodlo: Path, cel: Path) -> None:
    """Kopia APFS (`cp -c`, bez zajmowania miejsca) przez plik tymczasowy; gdy się nie da, zwykła kopia."""
    cel.parent.mkdir(parents=True, exist_ok=True)
    tmp = cel.with_name(f'.{cel.name}.kopia-tmp')
    if tmp.exists():
        tmp.unlink()
    r = subprocess.run(['/bin/cp', '-c', str(zrodlo), str(tmp)], capture_output=True, text=True)
    if r.returncode != 0:
        shutil.copy2(zrodlo, tmp)
    if tmp.stat().st_size != zrodlo.stat().st_size:
        tmp.unlink()
        raise BladStudia(f'kopia ma inny rozmiar niż źródło: {zrodlo}')
    os.replace(tmp, cel)
