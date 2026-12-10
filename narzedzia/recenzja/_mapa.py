"""Mapa czasu między dwiema wersjami filmu: gdzie moment z vN jest w vN+1 (i czy przetrwał).

Po co: odpowiedzi Claude'a („✓ … → wycięte 4 s”) i odłożone uwagi Nikodema mają w nowej wersji trafić
w to samo miejsce filmu, choć po poprawkach czasy się przesunęły (wycięty fragment, wstawka, inna kolejność
na końcu). Ręczna mapa nie wchodzi w grę, więc zestawiamy dwa niezależne źródła punktów wspólnych (kotwic):

1. **słowa:** transkrypty obu wersji (biblioteka studia), dopasowane `difflib` na znormalizowanych słowach;
   bloki co najmniej 2 słów (albo jedno słowo od 6 liter), żeby „i”, „w” nie dawały fałszywych par;
2. **obraz:** sygnatury klatek z podglądów (4 kl./s, 32×18 w skali szarości, wyzerowana średnia i
   znormalizowana długość, więc zmiana jasności czy gradingu nie psuje dopasowania). Dla każdej starej
   klatki najlepsza nowa; para przechodzi, gdy podobieństwo ≥ 0,97 i wyraźnie wygrywa z najlepszą klatką
   spoza najbliższego otoczenia (stopklatki i plansze są niejednoznaczne, więc odpadają). Klatki płaskie
   (czerń, biel) pomijamy.

Kotwice z obu źródeł łączymy i zostawiamy najdłuższy ciąg rosnący w obu czasach (montaż nie zmienia
kolejności, a pojedyncze fałszywe pary wypadają). Czas między kotwicami liczymy liniowo; gdy stary odcinek
jest dłuższy niż nowy, coś z niego wycięto (`wycieto` w sekundach), gdy krótszy, coś wstawiono.

Wejście: listy słów (start, koniec, słowo) i ścieżki podglądów; wyjście: obiekt `Mapa` z `przenies(t)`.
Bez numpy działa tylko część słowna (obraz pomija z uwagą).
"""
from __future__ import annotations

import bisect
import difflib
import os
import re
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

FPS_SYGNATUR = 4
SZER, WYS = 32, 18
PROG_PODOBIENSTWA = 0.97
PRZEWAGA = 0.004          # najlepsza para musi wygrać z najlepszą spoza otoczenia ±OTOCZENIE klatek
OTOCZENIE = 3
TOLERANCJA = 0.15         # s: tyle różnicy długości odcinków to jeszcze szum (czasy słów, siatka klatek)


def _norm(w: str) -> str:
    return re.sub(r'[^\w]', '', w.lower())


def kotwice_slow(stare: list[tuple[float, float, str]], nowe: list[tuple[float, float, str]]) -> list[tuple[float, float]]:
    a = [_norm(w) for _, _, w in stare]
    b = [_norm(w) for _, _, w in nowe]
    if not a or not b:
        return []
    out = []
    for blk in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks():
        if blk.size == 0:
            continue
        if blk.size == 1 and len(a[blk.a]) < 6:
            continue
        for k in range(blk.size):
            i, j = blk.a + k, blk.b + k
            out.append((stare[i][0], nowe[j][0]))
            out.append((stare[i][1], nowe[j][1]))
    return out


def sygnatury(proxy: Path, ffmpeg: str = 'ffmpeg'):
    """Klatki podglądu → macierz (N, 576) znormalizowanych sygnatur i maska klatek z treścią."""
    import numpy as np
    with tempfile.TemporaryDirectory(prefix='mapa-') as tmp:
        raw = Path(tmp) / 'kl.raw'
        with open(os.devnull, 'rb') as wej:   # dane tylko przez pliki (zawieszenia ffmpeg na potokach, 14.11)
            subprocess.run([ffmpeg, '-nostdin', '-loglevel', 'error', '-i', str(proxy), '-an', '-vf',
                            f'fps={FPS_SYGNATUR},scale={SZER}:{WYS}:flags=area,format=gray',
                            '-f', 'rawvideo', '-y', str(raw)], stdin=wej, check=True, capture_output=True, timeout=900)
        d = np.frombuffer(raw.read_bytes(), dtype=np.uint8)
    n = d.size // (SZER * WYS)
    x = d[: n * SZER * WYS].reshape(n, SZER * WYS).astype(np.float32)
    x -= x.mean(axis=1, keepdims=True)
    norma = np.linalg.norm(x, axis=1, keepdims=True)
    tresc = norma[:, 0] > 2.0 * (SZER * WYS) ** 0.5   # odchylenie > 2 poziomów szarości: nie płaska klatka
    x /= np.maximum(norma, 1e-6)
    return x, tresc


def kotwice_obrazu(stary_proxy: Path, nowy_proxy: Path, ffmpeg: str = 'ffmpeg') -> list[tuple[float, float]]:
    import numpy as np
    A, ta = sygnatury(stary_proxy, ffmpeg)
    B, tb = sygnatury(nowy_proxy, ffmpeg)
    if not len(A) or not len(B):
        return []
    out = []
    krok = 512
    for i0 in range(0, len(A), krok):
        S = A[i0:i0 + krok] @ B.T
        S[:, ~tb] = -1.0
        for k in range(S.shape[0]):
            i = i0 + k
            if not ta[i]:
                continue
            wiersz = S[k]
            j = int(wiersz.argmax())
            s1 = float(wiersz[j])
            if s1 < PROG_PODOBIENSTWA:
                continue
            lo, hi = max(0, j - OTOCZENIE), min(len(wiersz), j + OTOCZENIE + 1)
            reszta = np.concatenate([wiersz[:lo], wiersz[hi:]])
            s2 = float(reszta.max()) if reszta.size else -1.0
            if s1 - s2 < PRZEWAGA:
                continue
            out.append((i / FPS_SYGNATUR, j / FPS_SYGNATUR))
    return out


def najdluzszy_rosnacy(pary: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Najdłuższy ciąg ściśle rosnący w obu czasach (pary posortowane po starym czasie)."""
    # przy równym starym czasie malejąco po nowym: ściśle rosnący ciąg weźmie najwyżej jedną z takich par
    pary = sorted(set((round(a, 3), round(b, 3)) for a, b in pary), key=lambda p: (p[0], -p[1]))
    ogony: list[float] = []
    idx: list[int] = []
    poprz = [-1] * len(pary)
    for k, (a, b) in enumerate(pary):
        p = bisect.bisect_left(ogony, b)
        if p == len(ogony):
            ogony.append(b)
            idx.append(k)
        else:
            ogony[p] = b
            idx[p] = k
        poprz[k] = idx[p - 1] if p > 0 else -1
    if not idx:
        return []
    out, k = [], idx[-1]
    while k >= 0:
        out.append(pary[k])
        k = poprz[k]
    return out[::-1]


@dataclass
class Miejsce:
    t: float                 # czas w nowej wersji
    pewne: bool              # kotwice blisko i odcinek bez zmiany długości
    wycieto: float = 0.0     # ile wycięto w odcinku między kotwicami (s)
    wstawiono: float = 0.0   # ile wstawiono (s)
    dystans: float = 0.0     # s do najbliższej kotwicy (w starej wersji); > 3 s = miejsce przybliżone


@dataclass
class Mapa:
    kotwice: list[tuple[float, float]]
    dl_stara: float
    dl_nowa: float
    zrodla: dict = field(default_factory=dict)

    def przenies(self, t: float) -> Miejsce:
        k = self.kotwice
        if not k:
            if abs(self.dl_stara - self.dl_nowa) < 0.05:
                return Miejsce(min(t, self.dl_nowa), False, dystans=float('inf'))
            return Miejsce(t * self.dl_nowa / max(self.dl_stara, 1e-6), False, dystans=float('inf'))
        stare = [a for a, _ in k]
        i = bisect.bisect_right(stare, t)
        lewa = k[i - 1] if i > 0 else None
        prawa = k[i] if i < len(k) else None
        dystans = min(abs(t - x[0]) for x in (lewa, prawa) if x)
        if lewa and prawa:
            da, db = prawa[0] - lewa[0], prawa[1] - lewa[1]
            if da <= 1e-6:
                return Miejsce(lewa[1], True, dystans=dystans)
            nt = lewa[1] + (t - lewa[0]) * db / da
            roznica = da - db
            return Miejsce(nt, da <= 6.0 and abs(roznica) <= TOLERANCJA,
                           wycieto=roznica if roznica > TOLERANCJA else 0.0,
                           wstawiono=-roznica if -roznica > TOLERANCJA else 0.0, dystans=dystans)
        if lewa:   # za ostatnią kotwicą: przesunięcie jak w ostatniej kotwicy
            nt = lewa[1] + (t - lewa[0])
            return Miejsce(min(max(nt, 0.0), self.dl_nowa), dystans <= 3.0, dystans=dystans)
        nt = prawa[1] - (prawa[0] - t)
        return Miejsce(min(max(nt, 0.0), self.dl_nowa), dystans <= 3.0, dystans=dystans)


def zbuduj(slowa_stare, slowa_nowe, proxy_stare: Path | None, proxy_nowe: Path | None,
           dl_stara: float, dl_nowa: float, ffmpeg: str = 'ffmpeg') -> tuple[Mapa, list[str]]:
    uwagi: list[str] = []
    ks = kotwice_slow(slowa_stare or [], slowa_nowe or [])
    ko: list[tuple[float, float]] = []
    if proxy_stare and proxy_nowe and Path(proxy_stare).exists() and Path(proxy_nowe).exists():
        try:
            ko = kotwice_obrazu(Path(proxy_stare), Path(proxy_nowe), ffmpeg)
        except ImportError:
            uwagi.append('mapa czasu: brak numpy, tylko słowa')
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as e:
            uwagi.append(f'mapa czasu: obraz pominięty ({str(e)[:120]})')
    else:
        uwagi.append('mapa czasu: brak podglądu jednej z wersji, tylko słowa')
    kotwice = najdluzszy_rosnacy(ks + ko)
    if not kotwice:
        uwagi.append('mapa czasu: brak wspólnych punktów, miejsca przybliżone (proporcja długości)')
    return Mapa(kotwice, dl_stara, dl_nowa, {'slowa': len(ks), 'obraz': len(ko), 'kotwice': len(kotwice)}), uwagi
