"""Wspólne funkcje zestawu narzędzi montażu (ffmpeg, dźwięk, głośność, czas, JSON).

Użycie w narzędziu leżącym w podfolderze `narzedzia/<obszar>/`:

    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from wspolne import media, czas, dane
"""
