"""Uwagi Nikodema ze studia BMF → lista poprawek; zamykanie uwag i flagi Claude'a na osi czasu.

Nikodem zostawia uwagi w trymerze studia (N na wskaźniku, przeciągnięcie po pasku notatek, rodzaje
Do poprawy / Usuń / Wymień / Przejście / Animacja / Pomysł / Notatka). Uwaga jest przypięta do klatki
wersji, którą wgrał `do_studia.py`, więc jej czas to czas w pliku tej wersji.

Polecenia:
  projekty                 spis projektów: aktualna wersja, otwarte uwagi, flagi Claude'a, niezapisane zmiany
  lista [SLUG …]           otwarte uwagi (domyślnie ze wszystkich projektów, które je mają): rodzaj, czas od–do
                           w wersji, tekst, mowa w tym miejscu (słowa z biblioteki studia), co jest w filmie
                           (sceny z osi renderu i numer ujęcia), kadr z podglądu (z -o albo --kadry) i zmiany
                           zrobione ręcznie w trymerze (wycięte fragmenty, kolejność, wyciszenia, głośność,
                           szybkość). --wszystkie: także zamknięte i notatki Claude'a
  zamknij SLUG ID[=ODPOWIEDŹ]… | --wszystkie [--odpowiedz TEKST]
                           oznacza uwagi jako zrobione (w trymerze przekreślone). Odpowiedź (własna przy każdej
                           uwadze po „=”, wspólna w --odpowiedz) wraca w następnej wersji jako „✓ … → odpowiedź”
                           w tym samym miejscu filmu (`do_studia.py`). --wszystkie: uwagi z ostatniej listy,
                           bez odłożonych
  odloz SLUG ID… [--powod TEKST] [--cofnij]
                           uwaga na później (np. pomysł, którego nie robimy w tej wersji): nie blokuje nowej
                           wersji i przechodzi do niej w to samo miejsce filmu
  sceny SLUG [PLIK]        sceny z osi renderu (PLIK) i ujęcia z podglądu dla aktualnej wersji
  flaga SLUG --at S [--len S] [--rodzaj note] TEKST
                           notatka Claude'a w aktualnej wersji (np. „tu poprawione przejście”)

Wejście: folder studia (domyślnie ~/Movies/BMF Studio, `--studio`). Wyjście: Markdown na stdout albo do
`-o`, JSON (`--json`, pola ok, uwagi, projekty[].notatki, projekty[].zmiany_trymera). Kody: 0 OK, 1 błąd.
Studia ani trymera nie uruchamia.

Przykład:
  python "<repo>/narzedzia/recenzja/uwagi.py" lista -o poprawki/uwagi-studio-v06.md
  python "<repo>/narzedzia/recenzja/uwagi.py" zamknij film-przykladowy \\
      n-a1b2c3="wycięte 4 s" n-d4e5f6="przejście 1 s wcześniej" --wszystkie --odpowiedz "poprawione w v07"

Źródło: prośba Nikodema 9.12.2026 (uwagi do wersji w studiu BMF).
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from wspolne import dane, media  # noqa: E402
import _sceny  # noqa: E402
import _studio as S  # noqa: E402

PROG_SZCZELINY = 0.08   # s: krótsze „wycięcia” na końcach to zaokrąglenie do siatki klatek, nie zmiana


def mowa(slowa: list[tuple[float, float, str]], t0: float, t1: float, maks: int = 45) -> str:
    w = [s for a, b, s in slowa if b > t0 and a < t1]
    return ' '.join(w[:maks]) + (' …' if len(w) > maks else '')


def kadr(proxy: Path, t: float, cel: Path) -> Path | None:
    if not proxy.exists():
        return None
    cel.parent.mkdir(parents=True, exist_ok=True)
    try:
        media.ffmpeg(['-loglevel', 'error', '-ss', f'{max(0.0, t):.3f}', '-i', str(proxy), '-frames:v', '1',
                      '-q:v', '3', '-y', str(cel)], capture_output=True, timeout=60)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return None
    return cel if cel.exists() else None


def zmiany_trymera(projekt: S.Projekt, cid: str | None, dlugosc: float) -> list[str]:
    """Co Nikodem zmienił w samym trymerze względem całej wersji (jeden klip 0…koniec)."""
    edl = projekt.edl()
    elementy = edl.get('clips', [])
    if not cid or not elementy:
        return []
    out = []
    kawalki = [(float(c['in']), float(c['out']), c) for c in elementy if c.get('id') == cid]
    inne = [c for c in elementy if c.get('id') != cid]
    if inne and not any(w.get('klip') == cid for w in projekt.wersje_huba()):
        return []  # zwykły montaż studia z wielu źródeł (nie wersja z huba): nie ma z czym porównać
    if inne:
        out.append(f'w montażu są też inne elementy ({len(inne)}): ' +
                   ', '.join(str(c.get('id') or c.get('file') or c.get('still') or c.get('label', '?')) for c in inne[:5]))
    zachowane = sorted((a, b) for a, b, _ in kawalki)
    poz = 0.0
    for a, b in zachowane + [(dlugosc, dlugosc)]:
        if a - poz > PROG_SZCZELINY:
            out.append(f'wycięte w trymerze: {S.czas(poz)}–{S.czas(a)} ({S.sekundy(a - poz)})')
        poz = max(poz, b)
    starty = [a for a, _, _ in kawalki]
    if starty != sorted(starty):
        out.append('zmieniona kolejność fragmentów: ' + ' → '.join(f'{S.czas(a)}–{S.czas(b)}' for a, b, _ in kawalki))
    for a, b, c in kawalki:
        gdzie = f'{S.czas(a)}–{S.czas(b)}'
        if c.get('mute'):
            out.append(f'wyciszony dźwięk: {gdzie}')
        if c.get('gain_db'):
            out.append(f'głośność {float(c["gain_db"]):+.0f} dB: {gdzie}')
        if float(c.get('speed', 1) or 1) != 1:
            out.append(f'szybkość {float(c["speed"]):g}×: {gdzie}')
        for k, nazwa in (('fade_in', 'wejście dźwięku'), ('fade_out', 'wyjście dźwięku')):
            if c.get(k):
                out.append(f'{nazwa} {c[k]} s: {gdzie}')
    return out


def szkic_niezapisany(projekt: S.Projekt) -> bool:
    return projekt.szkic_niezapisany()


def opis_projektu(studio: S.Studio, projekt: S.Projekt, wszystkie: bool, kadry: Path | None) -> dict:
    cid = projekt.aktualny_klip()
    plik = studio.plik_klipu(cid) if cid else None
    manifest = studio.manifest()
    dlugosc = float(manifest.get(cid, {}).get('duration') or 0) if cid else 0.0
    slowa_cache: dict[str, list] = {}
    notatki = []
    for n in projekt.notatki():
        if not wszystkie and (n.get('author') != 'person' or n.get('done')):
            continue
        klip = n.get('clip')
        if klip not in slowa_cache:
            slowa_cache[klip] = studio.slowa_klipu(klip) if klip else []
        t0 = float(n.get('src', 0))
        dl = float(n.get('len') or 0)
        t1 = t0 + dl
        okno = (t0, t1) if dl >= 0.3 else (t0 - 1.5, t0 + 1.0)  # N wciska się zwykle chwilę po momencie
        wpis = {
            'id': n.get('id'), 'rodzaj': S.RODZAJE.get(n.get('kind'), n.get('kind')), 'kind': n.get('kind'),
            'tekst': n.get('text', ''), 'od': round(t0, 3), 'do': round(t1, 3) if dl else None, 'dlugosc': round(dl, 3),
            'autor': S.KTO.get(n.get('author'), n.get('author')), 'zrobione': bool(n.get('done')),
            'utworzona': n.get('created'), 'odpowiedz': n.get('odpowiedz'),
            'wersja': (studio.plik_klipu(klip).name if klip and studio.plik_klipu(klip) else n.get('file') or '?'),
            'aktualna_wersja': klip == cid, 'mowa': mowa(slowa_cache[klip], *okno), 'kadry': [],
            'odlozona': n.get('odlozona'), 'powod': n.get('powod'), 'z_wersji': n.get('z_wersji'),
            'w_filmie': [],
        }
        w = projekt.wersja_klipu(klip)
        if w.get('sceny') or w.get('ujecia') is not None:
            wpis['w_filmie'] = _sceny.opis_miejsca(w.get('sceny'), w.get('ujecia'),
                                                   float(manifest.get(klip, {}).get('duration') or w.get('dlugosc') or 0),
                                                   t0, t1 if dl else None)
        if kadry and klip:
            k = kadr(studio.proxy(klip), t0, kadry / f'{projekt.slug}-{n.get("id")}.jpg')
            if k:
                wpis['kadry'].append(str(k))
            if dl >= 1.0:
                k2 = kadr(studio.proxy(klip), t1 - 0.05, kadry / f'{projekt.slug}-{n.get("id")}-koniec.jpg')
                if k2:
                    wpis['kadry'].append(str(k2))
        notatki.append(wpis)
    notatki.sort(key=lambda w: (not w['aktualna_wersja'], w['autor'] != 'Nikodem', bool(w['odlozona']), w['od']))
    return {'slug': projekt.slug, 'tytul': projekt.tytul, 'folder': str(projekt.folder),
            'wersja': plik.name if plik else None, 'plik': str(plik) if plik else None, 'klip': cid,
            'dlugosc': round(dlugosc, 3), 'notatki': notatki, 'zmiany_trymera': zmiany_trymera(projekt, cid, dlugosc),
            'niezapisany_szkic': szkic_niezapisany(projekt)}


def markdown(projekty: list[dict], wszystkie: bool) -> str:
    linie = [f'# Uwagi ze studia BMF ({time.strftime("%d.%m.%Y %H:%M")})', '']
    if not any(p['notatki'] or p['zmiany_trymera'] for p in projekty):
        linie.append('Brak otwartych uwag.' if not wszystkie else 'Brak notatek.')
    for p in projekty:
        if not (p['notatki'] or p['zmiany_trymera'] or p['niezapisany_szkic']):
            continue
        linie += [f'## {p["tytul"]}', '', f'Wersja: `{p["wersja"]}` ({S.czas(p["dlugosc"])}), projekt `{p["slug"]}`', '']
        if p['niezapisany_szkic']:
            linie += ['> Uwaga: w trymerze są niezapisane zmiany (kopia robocza nowsza niż edl). Uwagi są zapisane, cięcia nie.', '']
        for i, n in enumerate(p['notatki'], 1):
            kiedy = f'{S.czas(n["od"])}–{S.czas(n["do"])} ({S.sekundy(n["dlugosc"])})' if n['do'] is not None else S.czas(n['od'])
            stan = ' ✓ zrobione' if n['zrobione'] else ''
            if n['odlozona'] and not n['zrobione']:
                stan = ' · odłożona' + (f' ({n["powod"]})' if n.get('powod') else '')
            inna = '' if n['aktualna_wersja'] else f' · starsza wersja `{n["wersja"]}`'
            autor = '' if n['autor'] == 'Nikodem' else f' · od: {n["autor"]}'
            linie.append(f'{i}. **{n["rodzaj"]}** {kiedy}{inna}{autor}{stan}: „{n["tekst"]}”')
            if n['mowa']:
                linie.append(f'   - mowa: „{n["mowa"]}”')
            for x in n.get('w_filmie', []):
                linie.append(f'   - w filmie: {x}')
            for k in n['kadry']:
                linie.append(f'   - kadr: `{k}`')
            if n.get('odpowiedz'):
                linie.append(f'   - odpowiedź: {n["odpowiedz"]}')
            linie.append(f'   - id: `{n["id"]}`')
        if p['zmiany_trymera']:
            linie += ['', 'Zmiany zrobione w trymerze:'] + [f'- {z}' for z in p['zmiany_trymera']]
        linie.append('')
    return '\n'.join(linie).rstrip() + '\n'


def cmd_projekty(studio: S.Studio, a) -> int:
    lista = studio.lista_projektow()
    if not lista:
        print('Brak projektów w studiu.')
    for p in lista:
        cid = p.aktualny_klip()
        plik = studio.plik_klipu(cid) if cid else None
        notatki = [n for n in p.notatki() if n.get('clip') == cid]
        otw = sum(1 for n in notatki if n.get('author') == 'person' and not n.get('done') and not n.get('odlozona'))
        odl = sum(1 for n in notatki if n.get('author') == 'person' and not n.get('done') and n.get('odlozona'))
        flagi = sum(1 for n in notatki if n.get('author') == 'ai' and not n.get('done'))
        szkic = ' · niezapisane zmiany w trymerze' if szkic_niezapisany(p) else ''
        print(f'{p.slug:40s} {plik.name if plik else "—":45s} otwarte uwagi: {otw:2d} · odłożone: {odl} · '
              f'notatki Claude\'a: {flagi}{szkic}')
    return 0


def cmd_lista(studio: S.Studio, a) -> int:
    if a.slug:
        projekty = []
        for s in a.slug:
            p = studio.projekt(s)
            if not p:
                raise S.BladStudia(f'nie ma projektu {s} (uwagi.py projekty)')
            projekty.append(p)
    else:
        projekty = studio.lista_projektow()
    if a.bez_kadrow:
        kadry = None
    elif a.kadry:
        kadry = Path(a.kadry).expanduser()
    elif a.o:
        kadry = Path(a.o).expanduser().parent / f'{Path(a.o).stem}-kadry'
    else:
        kadry = None
    opisy = [opis_projektu(studio, p, a.wszystkie, kadry) for p in projekty]
    for p, o in zip(projekty, opisy):  # co Claude przeczytał: tylko te uwagi zamknie potem `zamknij --wszystkie`
        ids = [n['id'] for n in o['notatki'] if n['autor'] == 'Nikodem' and not n['zrobione']]
        if ids or p.znacznik_plik().exists():
            p.zapisz_znacznik(odczytane={'czas': S.teraz(), 'ids': ids})
    if not a.slug:  # bez wskazania: tylko projekty, w których jest coś do zrobienia
        opisy = [o for o in opisy if o['notatki'] or o['zmiany_trymera'] or o['niezapisany_szkic']]
    md = markdown(opisy, a.wszystkie)
    if a.o:
        S.zapisz_tekst(Path(a.o).expanduser(), md)
        n = sum(len(p['notatki']) for p in opisy)
        z = sum(len(p['zmiany_trymera']) for p in opisy)
        print(f'Uwag: {n} (projekty: {sum(1 for p in opisy if p["notatki"])}), zmian w trymerze: {z} → {a.o}')
    else:
        print(md, end='')
    if a.json:
        dane.zapisz(a.json, {'ok': True, 'uwagi': [], 'projekty': opisy})
    return 0


def cmd_zamknij(studio: S.Studio, a) -> int:
    p = studio.projekt(a.slug)
    if not p:
        raise S.BladStudia(f'nie ma projektu {a.slug}')
    notatki = p.notatki()
    odpowiedzi = {}
    ids = []
    for x in a.ids:   # „n-a1b2c3=wycięte 4 s”: własna odpowiedź przy tej uwadze
        ident, _, odp = x.partition('=')
        ids.append(ident.strip())
        if odp.strip():
            odpowiedzi[ident.strip()] = odp.strip()
    brak = set(ids) - {n['id'] for n in notatki}
    if brak:
        raise S.BladStudia(f'nie ma notatek: {", ".join(sorted(brak))}')
    if a.wszystkie:
        otwarte = {n['id'] for n in notatki if n.get('author') == 'person' and not n.get('done') and not n.get('odlozona')}
        odczyt = p.znacznik().get('odczytane')
        if not odczyt:
            raise S.BladStudia(f'{p.slug}: najpierw uwagi.py lista (zamykam tylko uwagi, które Claude przeczytał)')
        cele = otwarte & set(odczyt.get('ids', []))
        nowsze = otwarte - cele - set(ids)
        if nowsze:
            print(f'Zostawiam otwarte {len(nowsze)} uwag dodanych po liście z {odczyt.get("czas")}: '
                  f'{", ".join(sorted(nowsze))} (uwagi.py lista pokaże je od nowa)')
        cele |= set(ids)
    else:
        cele = set(ids)
    if not cele:
        print('Nic do zamknięcia.')
        return 0
    for n in notatki:
        if n['id'] in cele:
            n['done'] = True
            n['zamkniete'] = S.teraz()
            n.pop('odlozona', None)
            if odpowiedzi.get(n['id']) or a.odpowiedz:
                n['odpowiedz'] = odpowiedzi.get(n['id']) or a.odpowiedz
    p.zapisz_notatki(notatki)
    print(f'Zamknięte w {p.slug}: {len(cele)}')
    return 0


def cmd_odloz(studio: S.Studio, a) -> int:
    p = studio.projekt(a.slug)
    if not p:
        raise S.BladStudia(f'nie ma projektu {a.slug}')
    notatki = p.notatki()
    brak = set(a.ids) - {n['id'] for n in notatki}
    if brak:
        raise S.BladStudia(f'nie ma notatek: {", ".join(sorted(brak))}')
    for n in notatki:
        if n['id'] in a.ids:
            if a.cofnij:
                n.pop('odlozona', None)
                n.pop('powod', None)
            else:
                n['odlozona'] = S.teraz()
                if a.powod:
                    n['powod'] = a.powod
    p.zapisz_notatki(notatki)
    print(f'{"Przywrócone" if a.cofnij else "Odłożone (przejdą do następnej wersji)"} w {p.slug}: {len(a.ids)}')
    return 0


def cmd_sceny(studio: S.Studio, a) -> int:
    p = studio.projekt(a.slug)
    if not p:
        raise S.BladStudia(f'nie ma projektu {a.slug}')
    cid = p.aktualny_klip()
    if not cid or not p.wersja_klipu(cid):
        raise S.BladStudia(f'{p.slug}: aktualna wersja nie była wgrana przez do_studia.py')
    pola = {}
    if a.plik:
        try:
            pola['sceny'] = _sceny.wczytaj_sceny(Path(a.plik).expanduser())
        except (ValueError, OSError) as e:
            raise S.BladStudia(str(e)) from e
        print(f'Sceny: {", ".join(f"{k} {len(v)}" for k, v in pola["sceny"]["sciezki"].items())}')
    if a.plik is None or not p.wersja_klipu(cid).get('ujecia'):
        ff = Path.home() / '.local' / 'bin' / 'ffmpeg'
        try:
            pola['ujecia'] = _sceny.ujecia(studio.proxy(cid), str(ff) if ff.exists() else 'ffmpeg')
            print(f'Ujęcia w podglądzie: {len(pola["ujecia"]) + 1}')
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as e:
            print(f'Uwaga: ujęcia pominięte ({str(e)[:160]})')
    if pola:
        p.ustaw_wersje(cid, **pola)
    return 0


def cmd_flaga(studio: S.Studio, a) -> int:
    p = studio.projekt(a.slug)
    if not p:
        raise S.BladStudia(f'nie ma projektu {a.slug}')
    n = p.dodaj_notatke(a.tekst, a.at, a.len, a.rodzaj, None, 'ai')
    print(f'Flaga {n["id"]} w {p.slug}: {S.czas(a.at)} „{a.tekst}”')
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description='Uwagi Nikodema ze studia BMF: lista poprawek, zamykanie, flagi Claude\'a.')
    ap.add_argument('--studio', help=f'folder studia (domyślnie {S.STUDIO_DOMYSLNE} albo $STUDIO_BMF)')
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('projekty', help='spis projektów i liczba otwartych uwag')
    ls = sub.add_parser('lista', help='otwarte uwagi jako lista poprawek')
    ls.add_argument('slug', nargs='*', help='projekty (domyślnie wszystkie z otwartymi uwagami)')
    ls.add_argument('--wszystkie', action='store_true', help='także zamknięte uwagi i flagi Claude\'a')
    ls.add_argument('-o', help='zapis Markdown (kadry obok, w folderze <nazwa>-kadry)')
    ls.add_argument('--json', help='zapis JSON')
    ls.add_argument('--kadry', help='folder na kadry (domyślnie obok -o)')
    ls.add_argument('--bez-kadrow', action='store_true', help='bez kadrów')
    z = sub.add_parser('zamknij', help='oznacz uwagi jako zrobione')
    z.add_argument('slug')
    z.add_argument('ids', nargs='*', help='id notatek (n-…), z własną odpowiedzią: n-…="wycięte 4 s"')
    z.add_argument('--wszystkie', action='store_true', help='otwarte uwagi Nikodema z ostatniej listy (nowsze i odłożone zostają)')
    z.add_argument('--odpowiedz', help='wspólna krótka odpowiedź (wraca w następnej wersji jako „✓ … → odpowiedź”)')
    o = sub.add_parser('odloz', help='uwaga na później: nie blokuje nowej wersji i przechodzi do niej')
    o.add_argument('slug')
    o.add_argument('ids', nargs='+', help='id notatek (n-…)')
    o.add_argument('--powod', help='krótko dlaczego (widać w liście)')
    o.add_argument('--cofnij', action='store_true', help='zdejmij odłożenie')
    sc = sub.add_parser('sceny', help='sceny z osi renderu i ujęcia dla aktualnej wersji')
    sc.add_argument('slug')
    sc.add_argument('plik', nargs='?', help='oś renderu (JSON), np. /projekt/edl/film-v6.json')
    f = sub.add_parser('flaga', help='notatka Claude\'a w aktualnej wersji')
    f.add_argument('slug')
    f.add_argument('tekst')
    f.add_argument('--at', type=float, required=True, help='sekundy w pliku aktualnej wersji')
    f.add_argument('--len', type=float, default=0.0, help='długość fragmentu (s)')
    f.add_argument('--rodzaj', default='note', choices=list(S.RODZAJE), help='rodzaj (domyślnie note)')
    a = ap.parse_args()
    if a.cmd == 'zamknij' and not a.ids and not a.wszystkie:
        ap.error('podaj id notatek albo --wszystkie')
    try:
        studio = S.Studio(a.studio)
        return {'projekty': cmd_projekty, 'lista': cmd_lista, 'zamknij': cmd_zamknij, 'odloz': cmd_odloz,
                'sceny': cmd_sceny, 'flaga': cmd_flaga}[a.cmd](studio, a)
    except S.BladStudia as e:
        print(f'BŁĄD: {e}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
