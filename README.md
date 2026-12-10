# BMF Studio — instalacja na drugim Macu

Prywatna paczka do zainstalowania BMF Creator Studio 0.1.0 i naszych rozszerzeń do oglądania wersji filmów oraz zbierania uwag. Nie potrzebuje kopii całego huba Video Edycja.

## Instalacja przez Claude

Otwórz Claude Code w sklonowanym repozytorium i wklej:

> Przeczytaj CLAUDE.md i zainstaluj to studio na tym Macu. Sprawdź wymagania, uruchom ./install.sh, następnie ./install.sh --check i test syntetyczny opisany w README. Pracuj poza iCloudem. Nie importuj żadnych prywatnych danych z innych aplikacji ani projektów. Podaj folder studia i polecenie uruchomienia. Jeśli GitHub wymaga logowania, poproś mnie o zalogowanie w oficjalnej aplikacji lub gh auth login; nie proś o wklejenie tokenu do czatu.

Klonowanie prywatnego repo wymaga dostępu do konta GitHub:

```bash
mkdir -p ~/Developer
cd ~/Developer
gh repo clone dekoder12345/bmf-studio-setup
cd bmf-studio-setup
./install.sh
./install.sh --check
```

Wymagania: macOS, Node.js co najmniej 20 z npm, Python 3.10–3.13 z venv, FFmpeg i FFprobe. Instalator sprawdza wymagania przed instalacją. W razie braków podaje komunikat; nie używa sudo, nie zmienia globalnego Pythona ani nie instaluje Homebrew. Szczegóły brakujących programów ustal z Claude na danym Macu. Pliki zależności są przypięte, instalacja pobiera je z npm i PyPI.

Domyślne nowe studio: `~/Movies/BMF Studio Przenośne`. Własny folder:

```bash
./install.sh --studio "$HOME/Movies/Moje Studio"
```

Instalator nie otwiera okna ani przeglądarki. Uruchomienie na polecenie użytkownika:

```bash
./bin/studio
```

Wygenerowany folder studia zawiera też instrukcję dla kolejnej sesji Claude. Montaż przy użyciu natywnych skilli BMF prowadź w **folderze studia**, nie w repo instalacyjnym.

## Co dostajesz

- BMF Studio z lokalnym podglądem filmów i trymerem.
- Zaznaczanie fragmentu myszą albo I/O, N do uwagi; typy Usuń, Wymień, Przejście, Animacja, Pomysł, Do poprawy i Notatka.
- Odczyt uwag przez Claude jako listy z czasem i kadrami.
- Kolejne wersje w tym samym projekcie; odpowiedzi ✓ przy poprawkach oraz pomysły przeniesione na później. ⌥←/⌥→ przeskakuje po otwartych notatkach.
- Powiązanie uwag ze scenami, jeżeli przy imporcie podasz oś renderu przez `--sceny`.

## Pierwszy film i poprawki

```bash
# Plik jest kopiowany do lokalnej biblioteki, oryginał zostaje na miejscu.
./bin/recenzja do-studia "/sciezka/film_v01.mp4" --tytul "Mój film" --bez-transkrypcji
./bin/recenzja uwagi projekty
./bin/recenzja podglad SLUG
./bin/recenzja uwagi lista -o "/sciezka/poprawki/uwagi.md"
```

`SLUG` to identyfikator z listy projektów. `podglad` otwiera trymer z naszymi rozszerzeniami, na lokalnym losowym porcie. Zostaw terminal otwarty podczas oglądania; Ctrl+C kończy ten podgląd. Sam przycisk trymera wewnątrz głównej aplikacji BMF używa wbudowanego interfejsu i nie musi pokazywać naszej łatki.

W lekkiej instalacji podaj `--bez-transkrypcji` albo `--slowa /sciezka/film.slowa.json` z istniejącą transkrypcją. Nie są pobierane modele Whisper, nie ma wywołań Scribe ani płatnych API. Bez słów nadal działają komentarze i mapowanie na podstawie obrazu; dopasowanie czasu po dużych zmianach może być przybliżone.

Po zrobieniu poprawek:

```bash
./bin/recenzja uwagi zamknij SLUG ID_UWAGI="co poprawiono"
./bin/recenzja uwagi odloz SLUG ID_POMYSLU --powod "następna wersja"
./bin/recenzja do-studia "/sciezka/film_v02.mp4" --tytul "Mój film" --bez-transkrypcji
```

Najpierw odczytaj uwagi i popraw projekt renderu. Otwarte uwagi i niezapisany szkic trymera blokują zastąpienie wersji. [Pełny opis obiegu](narzedzia/recenzja/README.md).

## Zakres instalacji i danych

To lekki wariant do przeglądu i poprawek. Natywne narzędzia BMF do pełnej produkcji mogą potrzebować dodatkowo lokalnej transkrypcji i pakietów Remotion; nie uruchamiaj automatycznie całego `.studio/setup.sh`. Modele i ciężkie zależności dobiera się osobno do zlecenia. Studio nie odtwarza warstw oryginalnego projektu Remotion z gotowego MP4 — do ich poprawiania potrzebny jest projekt źródłowy.

Repo nie zawiera filmów, marek, zleceń, pamięci rozmów, konta BMF ani kluczy API. Materiały i projekty przenosi się osobno, z zachowaniem ścieżek i relinkiem. Samo sklonowanie repo nie przenosi Twoich obecnych montaży. Domyślne dane aplikacji są osobne od dotychczasowej instalacji BMF.

Nie włączamy dostępu z sieci, logowania BMF ani telemetrii. Launcher usuwa klucze dostawców i konfigurację OTEL ze środowiska procesu. Nie dodawaj `listen.json`. [Źródła i prawa](POCHODZENIE.md).

## Kontrola i aktualizacje

```bash
./install.sh --check
.venv/bin/python tests/test_recenzja.py
.venv/bin/python -m unittest discover -s tests -p 'test_installer.py'
.venv/bin/python tests/smoke.py
```

Test syntetyczny tworzy osobną kopię paczki w katalogu tymczasowym, ponownie instaluje przypięte zależności, tworzy sztuczny film i komentarz, sprawdza import oraz kolejną wersję. Nie korzysta z istniejących projektów ani danych aplikacji. Testy łatki w samodzielnym `test_recenzja.py` potrzebują `BMF_ORIGINALS` wskazującego kopie oryginałów z instalacji; smoke ustawia to sam.

Ponowna instalacja jest bezpieczna dla tej samej wersji i nie powinna usuwać filmów ani uwag. Łatka ma kontrolę sum oryginałów; przy nieznanej wersji zatrzyma się. BMF może nadpisać ją przy aktualizacji — sprawdzaj `./bin/recenzja lataj-trymer --sprawdz`. Aktualizację wersji BMF w repo poprzedza ponowny przegląd i testy, zamiast użycia `npx …@latest`.
