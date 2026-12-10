# Weryfikacja wydania — 10.12.2026

Wynik: **PASS**. Przegląd kodu instalatora i niezależny przegląd narzędzi wykonano przed wysłaniem prywatnego repo.

## Środowisko testowe

macOS 26.5.1, Apple Silicon arm64; Node 24.14.0; Python 3.11.15 z uv; FFmpeg/FFprobe 8.1.1. Czysta instalacja pobrała BMF 0.1.0 z lockfile i numpy 2.2.6. Test pracował w nowym katalogu, ze spacjami i polskimi znakami w nazwach.

## Sprawdzone

- 72/72 testy narzędzi recenzji, w tym nakładanie i cofanie łatki na oryginałach świeżego zestawu BMF.
- 26/26 testów instalatora i launcherów: izolacja środowiska, ochrona istniejących danych, odmowa nieznanych plików łatki, blokada konfiguracji sieciowej i aktywnego profilu, ścieżki ze spacjami, atomowy zapis oraz uszkodzony venv.
- Pełny test `tests/smoke.py`: instalacja w osobnej kopii repo, powtórzenie instalacji, `--check`, import syntetycznego MP4, podgląd HTTP z faktycznie załatanym JS, zapis i odczyt uwagi osoby, pobranie fragmentu MP4 HTTP206, raport uwag z kadrem, zamknięcie z odpowiedzią, kolejna wersja z historią EDL i odpowiedzią ✓ na nowej osi.
- Inicjalizacja głównej aplikacji bez okna, konta BMF i zewnętrznych usług. Testowe procesy serwera zakończone.
- Eksport obejmuje wyłącznie kod, testy, przypięte zależności i instrukcje. Bez filmów, marek, zleceń, kont, sekretów i pamięci rozmów.

Test czystej instalacji wykrył problem kopiowania binarnego Pythona uv do venv. Naprawa: środowisko zakładane z dowiązaniami; niesprawny własny venv zachowywany do diagnozy. Potwierdzono ponownym pełnym testem.

## Granice weryfikacji

Nie testowano jeszcze na drugim fizycznym Macu ani na Intel. Instalator przewiduje macOS arm64/x64 oraz Python 3.10–3.13, ale wynik powyżej dotyczy wskazanego środowiska. Pełny montaż natywnymi skillami BMF, Whisper i Remotion nie należą do lekkiej instalacji.

Ważne ustalenie integracyjne: główna aplikacja BMF serwuje wbudowany interfejs trymera. Naszą załataną wersję uruchamia `bin/recenzja podglad SLUG` przez Pythonowy `trim.py`. Potwierdzono rzeczywistą odpowiedź HTTP z kodem łatki, a nie samą obecność pliku na dysku.
