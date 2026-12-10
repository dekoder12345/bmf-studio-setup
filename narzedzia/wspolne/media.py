"""ffmpeg/ffprobe: uruchamianie, sondowanie plików, dźwięk do numpy, zapis WAV, pomiar głośności.

Zawsze pełne ścieżki do ffmpeg, bo gołe `ffmpeg` działa tylko z odpowiednim PATH. Kolejność: zmienne środowiska
FFMPEG i FFPROBE, potem ~/.local/bin (główny Mac), potem pierwszy ffmpeg/ffprobe z PATH (np. Homebrew).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np



def _program(nazwa: str) -> str:
    """Pełna ścieżka do ffmpeg/ffprobe: zmienna środowiska, ~/.local/bin, PATH; inaczej sama nazwa."""
    z_env = os.environ.get(nazwa.upper())
    if z_env:
        return z_env
    lokalny = Path.home() / '.local/bin' / nazwa
    if os.access(lokalny, os.X_OK):
        return str(lokalny)
    return shutil.which(nazwa) or nazwa


FFMPEG = _program('ffmpeg')
FFPROBE = _program('ffprobe')
RATE = 48000


def ffmpeg(args: list[str], **kw) -> subprocess.CompletedProcess:
    """ffmpeg bez stdin (pętle w bashu nie zjadają wejścia) i bez banera; check=True domyślnie."""
    kw.setdefault('check', True)
    return subprocess.run([FFMPEG, '-nostdin', '-hide_banner', *args], **kw)


def sonda(sciezka: str | Path) -> dict:
    """ffprobe -> uproszczony opis: czas, obraz (w, h, fps, klatki, kolor, obrót), dźwięk (rate, kanały)."""
    out = subprocess.run([FFPROBE, '-v', 'error', '-print_format', 'json', '-show_format', '-show_streams',
                          str(sciezka)], capture_output=True, text=True, check=True).stdout
    d = json.loads(out)
    wynik: dict = {'plik': str(sciezka), 'czas': float(d.get('format', {}).get('duration', 0) or 0),
                   'obraz': None, 'dzwiek': None}
    for s in d.get('streams', []):
        if s.get('codec_type') == 'video' and wynik['obraz'] is None and s.get('disposition', {}).get('attached_pic', 0) == 0:
            obrot = 0
            for sd in s.get('side_data_list', []) or []:
                if 'rotation' in sd:
                    obrot = int(float(sd['rotation']))
            wynik['obraz'] = {
                'kodek': s.get('codec_name'), 'w': s.get('width'), 'h': s.get('height'),
                'fps': s.get('r_frame_rate'), 'fps_sredni': s.get('avg_frame_rate'),
                'klatki': int(s['nb_frames']) if str(s.get('nb_frames', '')).isdigit() else None,
                'pix_fmt': s.get('pix_fmt'), 'zakres': s.get('color_range'), 'macierz': s.get('color_space'),
                'prymarne': s.get('color_primaries'), 'transfer': s.get('color_transfer'),
                'profil': s.get('profile'), 'poziom': s.get('level'), 'obrot': obrot,
                'bity': s.get('bits_per_raw_sample'),
            }
        if s.get('codec_type') == 'audio' and wynik['dzwiek'] is None:
            wynik['dzwiek'] = {'kodek': s.get('codec_name'), 'rate': int(s.get('sample_rate', 0) or 0),
                               'kanaly': s.get('channels'), 'czas': float(s.get('duration', 0) or 0)}
    return wynik


def dzwiek(sciezka: str | Path, rate: int = RATE, kanaly: int = 2, od: float | None = None,
           dlugosc: float | None = None, filtr: str | None = None) -> np.ndarray:
    """Dekoduje pierwszą ścieżkę dźwięku do float32 [próbki, kanały] (mono: [próbki])."""
    args = ['-v', 'error']
    if od is not None:
        args += ['-ss', f'{od:.6f}']
    if dlugosc is not None:
        args += ['-t', f'{dlugosc:.6f}']
    args += ['-i', str(sciezka), '-map', '0:a:0', '-ac', str(kanaly), '-ar', str(rate)]
    if filtr:
        args += ['-af', filtr]
    raw = ffmpeg(args + ['-f', 'f32le', '-'], capture_output=True).stdout
    x = np.frombuffer(raw, '<f4').copy()
    return x if kanaly == 1 else x.reshape(-1, kanaly)


def zapisz_wav(sciezka: str | Path, dane: np.ndarray, rate: int = RATE, bity: int = 24) -> Path:
    """Zapis float32 (mono albo [n, k]) do WAV PCM 16/24 bit."""
    p = Path(sciezka)
    p.parent.mkdir(parents=True, exist_ok=True)
    kanaly = 1 if dane.ndim == 1 else dane.shape[1]
    kodek = {16: 'pcm_s16le', 24: 'pcm_s24le', 32: 'pcm_f32le'}[bity]
    ffmpeg(['-loglevel', 'error', '-y', '-f', 'f32le', '-ar', str(rate), '-ac', str(kanaly), '-i', '-',
            '-c:a', kodek, str(p)], input=np.ascontiguousarray(dane, dtype='<f4').tobytes())
    return p


def glosnosc(sciezka: str | Path, filtr_przed: str | None = None) -> dict:
    """EBU R128: zintegrowana głośność (LUFS), true peak (dBTP) i LRA. Parsuje sekcję Summary."""
    af = 'ebur128=peak=true'
    if filtr_przed:
        af = f'{filtr_przed},{af}'
    log = ffmpeg(['-nostats', '-i', str(sciezka), '-vn', '-af', af, '-f', 'null', '-'],
                 capture_output=True, text=True).stderr
    s = log.rsplit('Summary:', 1)[-1]
    def liczba(wzor):
        m = re.search(wzor, s)
        return float(m[1]) if m and m[1] not in ('-inf', 'inf') else float('-inf')
    return {'lufs': liczba(r'I:\s+(-?[\d.]+|-?inf) LUFS'), 'tp': liczba(r'Peak:\s+(-?[\d.]+|-?inf) dBFS'),
            'lra': liczba(r'LRA:\s+(-?[\d.]+) LU')}


def db(x: float) -> float:
    return 20 * np.log10(max(abs(x), 1e-12))


def rms_db(x: np.ndarray) -> float:
    return float(10 * np.log10(np.mean(np.square(x, dtype=np.float64)) + 1e-20))
