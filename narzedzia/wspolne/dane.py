"""Zapis i odczyt JSON oraz wspólne formaty danych zestawu.

Formaty (opis w KONWENCJE.md):
- slowa.json: {"zrodlo", "jezyk", "model", "slowa": [{"t0", "t1", "w", "p"}]}
- edl.json:   {"fps": "24000/1001", "obraz": [[a, b, "powód"]], "dzwiek": [[t0, t1, "id"]], ...}
- mapa.json:  [{"stara": s, "nowa": s | null}] — mapa czasu wersja -> wersja
"""
from __future__ import annotations

import json
from pathlib import Path


def wczytaj(sciezka: str | Path):
    return json.loads(Path(sciezka).read_text(encoding='utf-8'))


def zapisz(sciezka: str | Path, dane, wciecie: int = 1) -> Path:
    p = Path(sciezka)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(dane, ensure_ascii=False, indent=wciecie) + '\n', encoding='utf-8')
    return p


def slowa_z_mlx(wynik: dict, zrodlo: str = '', model: str = '', przesuniecie: float = 0.0) -> dict:
    """Wynik mlx_whisper.transcribe(word_timestamps=True) -> slowa.json."""
    slowa = []
    for seg in wynik.get('segments', []):
        for w in seg.get('words', []):
            tekst = w['word'].strip()
            if tekst:
                slowa.append({'t0': round(w['start'] + przesuniecie, 3), 't1': round(w['end'] + przesuniecie, 3),
                              'w': tekst, 'p': round(float(w.get('probability', 0.0)), 3)})
    return {'zrodlo': zrodlo, 'jezyk': wynik.get('language', ''), 'model': model,
            'tekst': wynik.get('text', '').strip(), 'slowa': slowa}


def slowa_lista(dane: dict) -> list[tuple[float, float, str]]:
    """slowa.json albo surowy wynik mlx -> lista (t0, t1, słowo)."""
    if 'slowa' in dane:
        return [(w['t0'], w['t1'], w['w']) for w in dane['slowa']]
    return [(w['start'], w['end'], w['word'].strip())
            for s in dane.get('segments', []) for w in s.get('words', []) if w['word'].strip()]
