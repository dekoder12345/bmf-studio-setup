"""Przeniesienie uwag z poprzedniej wersji do nowej (wywołuje `do_studia.py` przy wgraniu vN+1).

1. **Odpowiedzi „✓”:** każda uwaga Nikodema zamknięta przez `uwagi.py zamknij` (pole `zamkniete`) dostaje
   w nowej wersji szarą notatkę Claude'a w tym samym miejscu filmu: „✓ Usuń: za długo → wycięte (fragment:
   było 4,0 s, jest 0,0 s)”. Nikodem sprawdza nową wersję, skacząc po notatkach (⌥← / ⌥→ w trymerze),
   zamiast oglądać całość od nowa. Uwag zamkniętych przez niego samego w trymerze nie przenosimy.
2. **Odłożone uwagi** (`uwagi.py odloz`, np. pomysły na później) i, przy `--mimo-uwag`, wszystkie otwarte
   przechodzą do nowej wersji jako jego uwagi z dopiskiem „↪ v06:” i zachowanym stanem odłożenia.
   Stara uwaga zostaje zamknięta z odpowiedzią „przeniesione do v07”.

Miejsce w nowej wersji liczy `_mapa.py` (słowa obu wersji + sygnatury klatek z podglądów).
Każda przeniesiona uwaga dostaje `przeniesiona` (id nowego klipu), więc drugie wgranie niczego nie dubluje.
"""
from __future__ import annotations

import re
from pathlib import Path

import _mapa
import _studio as S

PREFIKS = re.compile(r'^↪ [^:]{1,40}: ')


def _wersja(projekt: S.Projekt, studio: S.Studio, klip: str) -> str:
    w = projekt.wersja_klipu(klip).get('wersja')
    if w:
        return w
    p = studio.plik_klipu(klip)
    return p.stem if p else klip


def przenies_uwagi(studio: S.Studio, projekt: S.Projekt, stary: str, nowy: str, ffmpeg: str = 'ffmpeg') -> dict:
    notatki = [n for n in projekt.notatki() if n.get('clip') == stary and n.get('author') == 'person'
               and not n.get('przeniesiona')]
    odpowiedzi = [n for n in notatki if n.get('done') and n.get('zamkniete')]
    otwarte = [n for n in notatki if not n.get('done')]
    wynik = {'odpowiedzi': 0, 'przeniesione': 0, 'uwagi': [], 'mapa': {}}
    if not (odpowiedzi or otwarte):
        return wynik
    man = studio.manifest()
    dl_s = float(man.get(stary, {}).get('duration') or 0)
    dl_n = float(man.get(nowy, {}).get('duration') or 0)
    mapa, uw = _mapa.zbuduj(studio.slowa_klipu(stary), studio.slowa_klipu(nowy), studio.proxy(stary),
                            studio.proxy(nowy), dl_s, dl_n, ffmpeg)
    wynik['uwagi'] += uw
    wynik['mapa'] = mapa.zrodla
    w_stara, w_nowa = _wersja(projekt, studio, stary), _wersja(projekt, studio, nowy)

    def miejsce(n: dict) -> tuple[float, float, _mapa.Miejsce, _mapa.Miejsce]:
        t0, dl = float(n.get('src') or 0), float(n.get('len') or 0)
        m0 = mapa.przenies(t0)
        m1 = mapa.przenies(t0 + dl) if dl else m0
        nt = min(max(0.0, m0.t), max(0.0, dl_n - 0.05))
        nl = max(0.0, min(m1.t, dl_n) - nt) if dl else 0.0
        return nt, nl, m0, m1

    nowe, zmiany = [], {}
    for n in odpowiedzi:
        nt, nl, m0, m1 = miejsce(n)
        dl = float(n.get('len') or 0)
        rodzaj = S.RODZAJE.get(n.get('kind'), n.get('kind'))
        tekst = f'✓ {rodzaj}: {n.get("text", "").strip()} → {(n.get("odpowiedz") or "zrobione").strip()}'
        if dl and nl < 0.25:          # cały fragment wycięty: znacznik punktowy w miejscu cięcia
            nl = 0.0
            tekst += f' (fragment {S.sekundy(dl)} wycięty, tu jest cięcie)'
        elif dl and dl - nl > 0.3:
            tekst += f' (fragment: było {S.sekundy(dl)}, jest {S.sekundy(nl)})'
        elif not dl and m0.wycieto > 0.3:
            tekst += f' (tu wycięto {S.sekundy(m0.wycieto)})'
        if min(m0.dystans, m1.dystans) > 3.0:
            tekst += ' (miejsce przybliżone)'
        nowe.append(projekt.nowa_notatka(tekst, nt, nl, 'note', nowy, 'ai', odpowiedz_do=n['id'], z_wersji=w_stara))
        zmiany[n['id']] = {'przeniesiona': nowy}
    for n in otwarte:
        nt, nl, m0, m1 = miejsce(n)
        tekst = f'↪ {w_stara}: {PREFIKS.sub("", n.get("text", "").strip())}'
        if min(m0.dystans, m1.dystans) > 3.0:
            tekst += ' (miejsce przybliżone)'
        pola = {'przeniesiona_z': n['id'], 'z_wersji': w_stara}
        if n.get('odlozona'):
            pola.update(odlozona=n['odlozona'], **({'powod': n['powod']} if n.get('powod') else {}))
        nowa = projekt.nowa_notatka(tekst, nt, nl, n.get('kind', 'note'), nowy, 'person', **pola)
        nowa['created'] = n.get('created', nowa['created'])
        nowe.append(nowa)
        zmiany[n['id']] = {'done': True, 'zamkniete': S.teraz(), 'odpowiedz': f'przeniesione do {w_nowa}',
                           'przeniesiona': nowy}
    projekt.dopisz_notatki(nowe, zmiany)
    wynik['odpowiedzi'] = len(odpowiedzi)
    wynik['przeniesione'] = len(otwarte)
    return wynik
