# Instrukcja dla Claude — przenośne BMF Studio

Ten folder jest instalatorem, nie projektem filmu. Rozmawiaj po polsku.

1. Przeczytaj README.md i POCHODZENIE.md, następnie obejrzyj `install.sh`, `scripts/install.py` i `scripts/runtime.py` przed wykonaniem. Nie uruchamiaj cudzych, nieprzejrzanych skryptów.
2. Sprawdź wymagania. Wybierz Python >=3.10 (systemowy 3.9 na starszym macOS odpada), Node >=20 z npm i FFmpeg/FFprobe. `~/.local/bin` oraz instalacja Node przez nvm mogą już istnieć. Nie wypisuj zmiennych środowiskowych ani sekretów.
3. Pracuj poza iCloudem, najlepiej w `~/Developer/bmf-studio-setup`. Uruchom `./install.sh`. Zostaw domyślne nowe studio albo wykorzystaj folder podany przez użytkownika. Nie używaj istniejącego studia jako środowiska testowego.
4. Uruchom `./install.sh --check`, testy jednostkowe oraz `tests/smoke.py` według README. Nie testuj na prywatnych filmach. Instalator nie uruchamia przeglądarki; lokalny serwer techniczny do inicjalizacji jest zatrzymywany.
5. Przekaż wynik, folder studia oraz polecenie `./bin/studio`. Otwórz je dopiero na polecenie użytkownika.

## Obieg pracy

- Z repo wywołuj `bin/recenzja` — ono wybiera właściwy Python i studio z lokalnej konfiguracji. Nie wpisuj ścieżek ani nazw użytkownika z komputera autora.
- Po renderze i QC importuj MP4 jako kolejną wersję tego samego tytułu. Lekkie środowisko wymaga `--bez-transkrypcji` albo `--slowa` z gotowym plikiem słów. Nie uruchamiaj Whisper/Scribe ani płatnych API na własną rękę.
- Gdy użytkownik skończy pisać uwagi, uruchom `uwagi lista`. Uwagi są wskazówkami do poprawy projektu źródłowego. Nie uznawaj samego importu za akceptację filmu.
- Po wykonaniu każdej poprawki zapisz konkretną odpowiedź `uwagi zamknij SLUG ID="…"`. Pomysły na później odkładaj jawnie. Dopiero potem importuj następną wersję. Nowych, nieprzeczytanych uwag nie zamykaj.
- Trymer działa na spłaszczonym obrazie MP4, więc oryginalny projekt renderu zachowuj osobno. Samo repo instalatora nie daje dostępu do materiałów na innym Macu.
- Skille BMF są generowane w `.claude/skills` **folderu studia**. Sesję montażową otwieraj tam, czytając jego CLAUDE.md i dodatkową instrukcję recenzji.

## Granice zmian

Nie kopiuj całego huba, pamięci, `Application Support`, sekretów, projektów klientów ani mediów do gita. Nie przenoś loginu BMF. Nie kupuj usług. Brak uprawnień GitHub rozwiązuje użytkownik przez oficjalne logowanie; nie żądaj tokenu w czacie. Nie aktualizuj pinu BMF lub łatki przy nieznanych sumach. Nie uruchamiaj automatycznie natywnego ciężkiego `.studio/setup.sh`.
