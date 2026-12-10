"""Czas: klatki, sekundy, próbki. Domyślnie 23,976 kl./s (24000/1001) i 48 kHz."""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

RATE = 48000


@dataclass(frozen=True)
class Fps:
    """Liczba klatek na sekundę jako ułamek, np. Fps.z('24000/1001')."""
    num: int
    den: int = 1

    @staticmethod
    def z(tekst: str | float | int | 'Fps') -> 'Fps':
        if isinstance(tekst, Fps):
            return tekst
        if isinstance(tekst, str) and '/' in tekst:
            a, b = tekst.split('/')
            return Fps(int(a), int(b))
        f = Fraction(str(tekst)).limit_denominator(1001)
        return Fps(f.numerator, f.denominator)

    @property
    def wartosc(self) -> float:
        return self.num / self.den

    @property
    def klatka_s(self) -> float:
        """Długość klatki w sekundach."""
        return self.den / self.num

    def s(self, klatka: float) -> float:
        """Klatka -> sekundy."""
        return klatka * self.den / self.num

    def kl(self, sekundy: float) -> int:
        """Sekundy -> najbliższa klatka."""
        return round(sekundy * self.num / self.den)

    def probki_na_klatke(self, rate: int = RATE) -> float:
        """Próbki na klatkę (24000/1001 przy 48 kHz = dokładnie 2002)."""
        return rate * self.den / self.num

    def __str__(self) -> str:
        return f'{self.num}/{self.den}' if self.den != 1 else str(self.num)


NTSC24 = Fps(24000, 1001)


def tc(sekundy: float) -> str:
    """Sekundy -> 'm:ss,ss' (polski zapis czasu do raportów)."""
    m, s = divmod(max(0.0, sekundy), 60)
    return f'{int(m)}:{s:05.2f}'.replace('.', ',')
