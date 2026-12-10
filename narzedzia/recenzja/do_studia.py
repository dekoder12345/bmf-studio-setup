"""Wgrywa gotową wersję filmu do studia BMF jako projekt do uwag Nikodema (bez otwierania studia).

Po co: Nikodem ogląda wersje w trymerze studia BMF i zostawia na osi czasu uwagi (N na wskaźniku albo
przeciągnięcie po pasku notatek: Do poprawy, Usuń, Wymień, Przejście, Animacja, Pomysł, Notatka). Potem
`uwagi.py lista` zamienia je na listę poprawek. Każda wersja do akceptu trafia do studia domyślnie, ale
STUDIA NIE OTWIERAMY: Nikodem otwiera je sam, gdy powie (zwykle po zmontowaniu całej partii).

Co robi:
1. klon APFS pliku do `<studio>/Nagrania/<tytuł projektu>/<plik>` (oryginał tylko czytany; ta sama nazwa
   z inną treścią = błąd, bo każda wersja ma mieć własną nazwę, np. `…_v06.mp4`);
2. `ingest.py` studia: wpis w bibliotece, podgląd 720p, dźwięk, kontaktówka (pomija niezmienione pliki);
3. słowa: z naszego `--slowa` (Scribe, `mowa/scribe.py`) albo lokalnym Whisperem studia
   (`transcribe.py`, offline), albo wcale (`--bez-transkrypcji`);
4. opis klipu w bibliotece i `catalog.py`;
5. projekt `Projekty/<tytuł>/` (`project.json`, `Pomysł.md` z listą wersji) i `edl.json` z jednym klipem
   na całą wersję. Poprzedni edl zostaje w `work/trim/edl-<data>.json` (panel wersji w trymerze);
6. przy kolejnej wersji: odpowiedzi „✓” w miejscach uwag zamkniętych przez `uwagi.py zamknij` i odłożone
   uwagi (`uwagi.py odloz`) przeniesione do nowej wersji; miejsca liczy mapa czasu (`_mapa.py`: słowa obu
   wersji i klatki podglądów), szczegóły w `_przeniesienie.py`;
7. sceny i ujęcia przy wersji (`.studio/recenzja.json`): oś renderu z `--sceny` (np. `edl/film-v6.json`)
   i cięcia obrazu z podglądu, żeby `uwagi.py lista` mówiła, który element filmu jest w miejscu uwagi;
8. opcjonalnie flagi `--flaga "czas:długość:tekst"`: notatki od Claude'a w miejscach poprawionych w tej
   wersji (szare „Notatka”, autor Claude), żeby Nikodem sprawdził je od razu.

Bezpiecznik: otwarte uwagi Nikodema do poprzedniej wersji albo niezapisane zmiany w trymerze (bez ⌘S) blokują
wgranie nowej (najpierw `uwagi.py lista`, poprawki, `uwagi.py zamknij` albo `uwagi.py odloz`), chyba że
`--mimo-uwag` (wtedy otwarte uwagi przechodzą do nowej wersji jak odłożone).

Wejście: plik MP4 wersji. Wyjście: projekt w studiu, podsumowanie na stdout, opcjonalnie raport JSON
(`--raport`, pola ok, uwagi, projekt, klip, plik, wersja). Kody: 0 OK, 1 błąd.

Przykład (z folderu produkcji):
  python "<repo>/narzedzia/recenzja/do_studia.py" \\
      /materialy/Film_v06.mp4 --tytul "Film przykładowy" \\
      --slowa analiza/Film_v06.slowa.json --opis "Relacja z wyjazdu, 60 s, 9:16" \\
      --sceny /projekt/edl/film-v6.json --flaga "12.4:1.5:Poprawione przejście"

Źródło: prośba Nikodema 9.12.2026 (przegląd wersji w studiu BMF zamiast listy uwag w czacie).
"""
from __future__ import annotations

import argparse
import filecmp
import json
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from wspolne import dane, media  # noqa: E402
import _przeniesienie  # noqa: E402
import _sceny  # noqa: E402
import _studio as S  # noqa: E402


FFMPEG = str(Path.home() / '.local' / 'bin' / 'ffmpeg') if (Path.home() / '.local' / 'bin' / 'ffmpeg').exists() else 'ffmpeg'


def wersja_z_nazwy(nazwa: str) -> str:
    m = re.search(r'(?:^|[_\-\s.])(v\d{1,3})(?=[_\-\s.]|$)', Path(nazwa).stem, re.I)
    return m.group(1).lower() if m else f'wersja {time.strftime("%d.%m")}'


def format_obrazu(w: int, h: int) -> str:
    if not w or not h:
        return '16x9'
    r = w / h
    return min((('16x9', 16 / 9), ('9x16', 9 / 16), ('4x5', 4 / 5), ('1x1', 1.0)), key=lambda f: abs(f[1] - r))[0]


def srt_czas(s: float) -> str:
    ms = int(round(max(0.0, s) * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    sec, ms = divmod(ms, 1000)
    return f'{h:02d}:{m:02d}:{sec:02d},{ms:03d}'


def transkrypt_z_slow(slowa: list[tuple[float, float, str]], jezyk: str) -> dict:
    """Nasze słowa (Scribe) → format studia: segmenty do ~10 s, cięte na pauzach i końcach zdań."""
    segmenty, biezacy = [], []
    for t0, t1, w in slowa:
        if biezacy:
            poprz = biezacy[-1]
            pauza = t0 - poprz['end']
            dlugo = poprz['end'] - biezacy[0]['start']
            koniec_zdania = poprz['w'].endswith(('.', '?', '!', '…'))
            if pauza > 0.8 or dlugo > 10 or (koniec_zdania and dlugo > 2):
                segmenty.append(biezacy)
                biezacy = []
        biezacy.append({'w': w, 'start': round(float(t0), 3), 'end': round(float(t1), 3)})
    if biezacy:
        segmenty.append(biezacy)
    return {'language': jezyk, 'backend': 'scribe (hub Video Edycja)', 'speech': bool(segmenty),
            'segments': [{'start': s[0]['start'], 'end': s[-1]['end'], 'text': ' '.join(x['w'] for x in s), 'words': s}
                         for s in segmenty]}


def srt_z_transkryptu(t: dict) -> str:
    return ''.join(f"{i}\n{srt_czas(s['start'])} --> {srt_czas(s['end'])}\n{s['text']}\n\n"
                   for i, s in enumerate(t.get('segments', []), 1))


def parsuj_flage(tekst: str) -> tuple[float, float, str]:
    m = re.match(r'^\s*([\d.,]+)\s*:\s*([\d.,]*)\s*:\s*(.+)$', tekst, re.S)
    if not m:
        raise S.BladStudia(f'flaga ma postać "czas:długość:tekst", np. "12.4:1.5:Krótsze przejście" (jest: {tekst!r})')
    t = float(m.group(1).replace(',', '.'))
    dl = float(m.group(2).replace(',', '.')) if m.group(2) else 0.0
    return t, dl, m.group(3).strip()


def folder_tytulu(tytul: str) -> str:
    return re.sub(r'[/:\\]', '-', tytul).strip() or 'Projekt'


def main() -> int:
    ap = argparse.ArgumentParser(description='Wgrywa wersję filmu do studia BMF jako projekt do uwag (studio się nie otwiera).')
    ap.add_argument('plik', help='gotowa wersja (MP4)')
    ap.add_argument('--tytul', help='tytuł projektu w studiu (wymagany przy pierwszej wersji)')
    ap.add_argument('--slug', help='id projektu (domyślnie z tytułu)')
    ap.add_argument('--opis', default='', help='krótki opis do Pomysł.md (przy nowym projekcie)')
    ap.add_argument('--slowa', help='nasze słowa wersji (slowa.json, np. ze Scribe); bez tego lokalny Whisper studia')
    ap.add_argument('--bez-transkrypcji', action='store_true', help='nie rób słów (np. film bez mowy)')
    ap.add_argument('--jezyk', default='pl', help='język mowy dla Whispera studia (domyślnie pl)')
    ap.add_argument('--flaga', action='append', default=[], metavar='CZAS:DŁUGOŚĆ:TEKST',
                    help='notatka Claude\'a w tej wersji (sekundy w pliku), np. "12.4:1.5:Poprawione przejście"; można wiele')
    ap.add_argument('--sceny', help='oś renderu tej wersji (JSON z elementami w czasie, np. edl/film-v6.json, edl/timeline.json)')
    ap.add_argument('--bez-ujec', action='store_true', help='nie wykrywaj cięć obrazu w podglądzie')
    ap.add_argument('--bez-przeniesienia', action='store_true', help='nie przenoś odpowiedzi i odłożonych uwag z poprzedniej wersji')
    ap.add_argument('--mimo-uwag', action='store_true', help='wgraj, choć są otwarte uwagi albo niezapisane zmiany w trymerze')
    ap.add_argument('--studio', help=f'folder studia (domyślnie {S.STUDIO_DOMYSLNE} albo $STUDIO_BMF)')
    ap.add_argument('--raport', help='raport JSON')
    a = ap.parse_args()

    uwagi: list[str] = []
    raport = {'ok': False, 'uwagi': uwagi}
    try:
        studio = S.Studio(a.studio)
        plik = Path(a.plik).expanduser().resolve()
        if not plik.is_file():
            raise S.BladStudia(f'brak pliku: {plik}')
        sonda = media.sonda(plik)
        if not sonda.get('obraz'):
            raise S.BladStudia(f'plik nie ma obrazu: {plik}')
        flagi = [parsuj_flage(f) for f in a.flaga]
        sceny = None
        if a.sceny:
            try:
                sceny = _sceny.wczytaj_sceny(Path(a.sceny).expanduser())
            except (ValueError, json.JSONDecodeError, OSError) as e:
                raise S.BladStudia(f'--sceny: {e}') from e

        slug = a.slug or (S.slug_z(a.tytul) if a.tytul else None)
        if not slug:
            raise S.BladStudia('podaj --tytul (nowy projekt) albo --slug (istniejący)')
        projekt = studio.projekt(slug)
        if projekt is None and not a.tytul:
            raise S.BladStudia(f'nie ma projektu {slug}: przy pierwszej wersji podaj --tytul')
        tytul = projekt.tytul if projekt else a.tytul.strip()
        if projekt and a.tytul and a.tytul.strip() != projekt.tytul:
            uwagi.append(f'projekt {slug} ma już tytuł „{projekt.tytul}”; zostaje')

        # 1. plik w Nagraniach (najpierw kontrole, potem kopia)
        cel = studio.nagrania / folder_tytulu(tytul) / plik.name
        juz_jest = cel.exists()
        if juz_jest and (cel.stat().st_size != plik.stat().st_size or not filecmp.cmp(cel, plik, shallow=False)):
            raise S.BladStudia(f'w studiu jest już inny plik o tej nazwie: {cel}. Każda wersja potrzebuje własnej nazwy (…_vNN.mp4).')
        stary = None
        if projekt:  # bezpiecznik: otwarte uwagi do poprzedniej wersji (odłożone nie blokują)
            stary = projekt.aktualny_klip()
            stary_plik = studio.plik_klipu(stary) if stary else None
            otwarte = projekt.otwarte_uwagi(stary) if stary else []
            if otwarte and stary_plik != cel.resolve() and not a.mimo_uwag:
                raise S.BladStudia(f'projekt {slug}: {len(otwarte)} otwartych uwag Nikodema do {stary_plik.name if stary_plik else stary}. '
                                   'Najpierw uwagi.py lista, poprawki i uwagi.py zamknij (albo --mimo-uwag).')
            if projekt.szkic_niezapisany() and stary_plik != cel.resolve() and not a.mimo_uwag:
                raise S.BladStudia(f'projekt {slug}: w trymerze są niezapisane zmiany (bez ⌘S), nowa wersja by je odcięła. '
                                   'Najpierw Nikodem zapisuje albo odrzuca zmiany (albo --mimo-uwag).')
        if juz_jest:
            print(f'Plik jest już w studiu: {cel.relative_to(studio.root)}')
        else:
            S.klon_pliku(plik, cel)
            print(f'Skopiowano (klon APFS): {cel.relative_to(studio.root)}')

        # 2. biblioteka studia
        print('Ingest w studiu (podgląd 720p, dźwięk, kontaktówka)…', flush=True)
        studio.uruchom('ingest.py', str(cel), limit=3600)
        cid = studio.id_klipu(cel)
        if not cid:
            raise S.BladStudia(f'ingest nie dodał pliku do biblioteki: {cel}')
        meta = studio.manifest()[cid]
        if not studio.proxy(cid).exists():
            raise S.BladStudia(f'brak podglądu po ingest: {studio.proxy(cid)}')

        # 3. słowa
        tr = studio.transkrypt(cid)
        if a.slowa:
            slowa = dane.slowa_lista(dane.wczytaj(Path(a.slowa).expanduser()))
            if not slowa:
                uwagi.append(f'{a.slowa}: brak słów')
            t = transkrypt_z_slow(slowa, a.jezyk)
            S.zapisz_json(tr, t)
            S.zapisz_tekst(tr.with_suffix('.srt'), srt_z_transkryptu(t))
            print(f'Słowa z {Path(a.slowa).name}: {len(slowa)}')
        elif tr.exists():
            print('Słowa: już są w bibliotece')
        elif a.bez_transkrypcji:
            print('Słowa: pominięte (--bez-transkrypcji)')
        elif meta.get('audio'):
            print('Słowa: lokalny Whisper studia (offline)…', flush=True)
            studio.uruchom('transcribe.py', cid, '--language', a.jezyk, limit=3600)
        else:
            uwagi.append('plik bez dźwięku: bez słów')

        # 4. opis klipu i katalog
        opis_klipu = studio.biblioteka / 'notes' / f'{cid}.md'
        if not opis_klipu.exists():
            S.zapisz_tekst(opis_klipu, f'# {cid}\nsummary: {tytul}: {cel.name} (gotowy montaż do przeglądu)\n'
                                       f'use: przegląd wersji i uwagi w trymerze\ntags: przeglad, wersja, {slug}\n')
        try:
            studio.uruchom('catalog.py', limit=600)
        except Exception as e:  # katalog to tylko spis; projekt działa i bez niego
            uwagi.append(f'catalog.py: {str(e)[:200]}')

        # 5. projekt i edl
        wersja = wersja_z_nazwy(cel.name)
        if projekt is None:
            folder = studio.projekty / folder_tytulu(tytul)
            if (folder / '.studio' / 'project.json').exists():
                raise S.BladStudia(f'folder {folder.name} należy do innego projektu')
            S.zapisz_json(folder / '.studio' / 'project.json', {
                'id': slug, 'title': tytul, 'brand': studio.config.get('defaultBrand', 'Szhakal'),
                'created': time.strftime('%Y-%m-%d')})
            S.zapisz_tekst(folder / studio.config.get('project', {}).get('idea', 'Pomysł.md'),
                           f'# {tytul}\n\n{a.opis.strip() or "Film z huba „Video Edycja”."}\n\n'
                           'Wersje do przeglądu wgrywa hub „Video Edycja” (`narzedzia/recenzja/do_studia.py`). '
                           'Uwagi: N na wskaźniku albo przeciągnięcie po pasku notatek nad klipami; Shift+N to lista.\n\n'
                           '## Wersje\n\n')
            projekt = studio.projekt(slug)
            print(f'Nowy projekt: {folder.relative_to(studio.root)} (id {slug})')

        nowy_edl = {
            'title': tytul, 'format': format_obrazu(int(meta.get('width') or 0), int(meta.get('height') or 0)),
            'fps': int(round(float(meta.get('fps') or 30))) or 30, 'captions': 'none',
            'clips': [{'id': cid, 'in': 0, 'out': int(float(meta.get('duration') or sonda['czas']) * 1000) / 1000,
                       'role': wersja}],
        }
        stary_edl = projekt.edl()
        if stary_edl.get('clips') == nowy_edl['clips']:
            print(f'edl.json bez zmian ({wersja} już jest w projekcie)')
        else:
            if stary_edl:
                kopia = projekt.tech / 'work' / 'trim' / f'edl-{time.strftime("%Y%m%d-%H%M%S")}.json'
                n = 1
                while kopia.exists():
                    n += 1
                    kopia = kopia.with_name(f'edl-{time.strftime("%Y%m%d-%H%M%S")}-{n}.json')
                S.zapisz_json(kopia, stary_edl)
                print(f'Poprzedni edl: {kopia.relative_to(studio.root)}')
            S.zapisz_json(projekt.edl_plik, nowy_edl)
            pomysl = projekt.folder / studio.config.get('project', {}).get('idea', 'Pomysł.md')
            if pomysl.exists():
                S.zapisz_tekst(pomysl, pomysl.read_text(encoding='utf-8').rstrip('\n') +
                               f'\n- {wersja} · {time.strftime("%d.%m.%Y %H:%M")} · `{cel.name}`\n')
            print(f'edl.json → {wersja}: {cel.name} ({S.czas(nowy_edl["clips"][0]["out"])})')

        ujecia = None
        if not a.bez_ujec and not projekt.wersja_klipu(cid).get('ujecia'):
            try:
                ujecia = _sceny.ujecia(studio.proxy(cid), FFMPEG)
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as e:
                uwagi.append(f'ujęcia: {str(e)[:160]}')
        projekt.dopisz_wersje({'wersja': wersja, 'klip': cid, 'plik': cel.name, 'zrodlo': str(plik),
                               'dlugosc': nowy_edl['clips'][0]['out'], 'wgrane': S.teraz(),
                               'sceny': sceny, 'ujecia': ujecia})
        if sceny:
            print(f'Sceny z osi renderu: {", ".join(f"{k} {len(v)}" for k, v in sceny["sciezki"].items())}')
        if ujecia is not None:
            print(f'Ujęcia w podglądzie: {len(ujecia) + 1}')

        # 6. odpowiedzi i odłożone uwagi z poprzedniej wersji
        if stary and stary != cid and not a.bez_przeniesienia:
            p = _przeniesienie.przenies_uwagi(studio, projekt, stary, cid, FFMPEG)
            uwagi.extend(p['uwagi'])
            if p['odpowiedzi'] or p['przeniesione']:
                m = p['mapa']
                print(f'Z poprzedniej wersji: odpowiedzi ✓ {p["odpowiedzi"]}, przeniesione uwagi {p["przeniesione"]} '
                      f'(mapa czasu: {m.get("kotwice", 0)} punktów, słowa {m.get("slowa", 0)}, obraz {m.get("obraz", 0)})')
            raport['przeniesienie'] = {k: v for k, v in p.items() if k != 'uwagi'}

        # 7. flagi Claude'a
        istniejace = {(n.get('clip'), n.get('src'), n.get('text')) for n in projekt.notatki()}
        for t, dl, tekst in flagi:
            if t > nowy_edl['clips'][0]['out']:
                uwagi.append(f'flaga {t} s poza filmem: pominięta')
                continue
            if (cid, round(t, 3), tekst) in istniejace:
                continue
            projekt.dodaj_notatke(tekst, t, dl, 'note', cid, 'ai')
        if flagi:
            print(f'Flagi Claude\'a w tej wersji: {len(flagi)}')

        raport.update(ok=True, projekt=slug, tytul=tytul, klip=cid, plik=str(cel), wersja=wersja,
                      otwarte_uwagi=len(projekt.otwarte_uwagi(cid)))
        for u in uwagi:
            print(f'Uwaga: {u}')
        print(f'Gotowe: „{tytul}” ({wersja}) czeka w studiu. Studia nie otwieram.')
        kod = 0
    except (S.BladStudia, FileNotFoundError, json.JSONDecodeError, subprocess.TimeoutExpired, OSError) as e:
        uwagi.append(str(e))
        print(f'BŁĄD: {e}', file=sys.stderr)
        kod = 1
    if a.raport:
        dane.zapisz(a.raport, raport)
    return kod


if __name__ == '__main__':
    sys.exit(main())
