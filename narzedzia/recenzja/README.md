# Przegląd wersji w BMF Studio

Narzędzia dodają obieg uwag do BMF Creator Studio 0.1.0: import MP4, zaznaczone fragmenty na osi, odczyt uwag przez Claude'a, odpowiedzi przy nowej wersji i przenoszenie odłożonych pomysłów. Montaż warstw i animacji poprawia się w projekcie źródłowym; trymer pokazuje gotowy MP4.

## Uruchamianie

Najpierw wykonaj instalację opisaną w głównym [README](../../README.md). Podane niżej polecenia wykonuj z katalogu tego repo, Pythonem zainstalowanego środowiska zawierającego `numpy`. Narzędzia przyjmują `--studio "/ścieżka/do/studia"`; zamiast tej flagi można ustawić `STUDIO_BMF`. Domyślny katalog to `~/Movies/BMF Studio`.

Do samego przeglądu nie jest potrzebny Whisper ani Remotion. Importuj z `--bez-transkrypcji` lub podaj istniejący plik słów przez `--slowa`. Pominięcie obu flag uruchamia lokalny `transcribe.py` studia i wymaga osobnego środowiska z Whisperem i wcześniej pobranego modelu. Ta paczka nie dostarcza Scribe'a ani kluczy usług.

```sh
python narzedzia/recenzja/do_studia.py "/materiały/Film_v01.mp4" \
  --studio "/ścieżka/do/studia" --tytul "Film przykładowy" --bez-transkrypcji
python narzedzia/recenzja/uwagi.py --studio "/ścieżka/do/studia" projekty
python narzedzia/recenzja/uwagi.py --studio "/ścieżka/do/studia" \
  lista film-przykladowy -o poprawki/uwagi-v01.md --json poprawki/uwagi-v01.json
```

Import tworzy kopię APFS (albo zwykłą kopię) oryginału, podgląd 720p, wpis biblioteki i projekt. Niczego nie publikuje, nie wysyła mediów i nie otwiera aplikacji. Serwer studia uruchamia się osobno na polecenie użytkownika. Rozszerzony trymer otwieraj przez `./bin/recenzja podglad SLUG` z katalogu repo. Przycisk trymera wewnątrz głównej aplikacji BMF może używać wbudowanego interfejsu bez naszej łatki; samo `bin/studio` nie wybiera rozszerzonego trymera.

## Obieg poprawek

1. Jednemu filmowi odpowiada jeden projekt. Kolejne pliki `Film_v01.mp4`, `Film_v02.mp4` trafiają do tego samego tytułu lub `--slug`. Poprzednie wersje pozostają w panelu wersji trymera.
2. Użytkownik ogląda wersję i zapisuje uwagi przez ⌘S. `N` dodaje punkt; przeciągnięcie po pasku nad klipami albo `I`, `O`, `N` tworzy uwagę do fragmentu. Rodzaje: Do poprawy, Usuń, Wymień, Przejście, Animacja, Pomysł, Notatka.
3. Claude odczytuje `uwagi.py lista`. Przy każdej uwadze dostaje czas, tekst i kadry; jeśli dostarczono `--slowa`, również mowę. `--sceny OŚ.json` dodaje opisy elementów osi renderu. Bez słów nadal działa dopasowanie klatek między wersjami.
4. Po rzeczywistym poprawieniu źródłowego projektu Claude zamyka konkretną uwagę z odpowiedzią. Pomysły na później odkłada osobno:

```sh
python narzedzia/recenzja/uwagi.py --studio "/ścieżka/do/studia" \
  zamknij film-przykladowy n-abc123="skrócone o 2 sekundy"
python narzedzia/recenzja/uwagi.py --studio "/ścieżka/do/studia" \
  odloz film-przykladowy n-def456 --powod "do kolejnego odcinka"
```

5. Przy imporcie nowej wersji odpowiedzi `✓` trafiają do odpowiadających im miejsc filmu. Przy wyciętym fragmencie wskazują cięcie, a przy braku pewnego dopasowania mają oznaczenie przybliżenia. Odłożone uwagi pozostają otwarte w nowej wersji. ⌥← i ⌥→ pozwalają skakać po odpowiedziach.

Otwarte uwagi lub niezapisany szkic trymera blokują import kolejnej wersji. `zamknij --wszystkie --odpowiedz "…"` zamyka tylko uwagi z ostatniej przeczytanej listy. Nowe komentarze pozostają otwarte. `--mimo-uwag` jest jawnym obejściem blokady, do użycia po świadomej decyzji.

## Polecenia

| Plik / polecenie | Działanie |
|---|---|
| `do_studia.py PLIK --tytul "…"` | Import gotowej wersji; wymaga dodatkowo `--slowa S.json`, `--bez-transkrypcji` lub zainstalowanego Whispera |
| `do_studia.py … --sceny OŚ.json --flaga "12.4:1.5:Sprawdź przejście"` | Opisy źródeł i scen oraz własny znacznik Claude'a |
| `uwagi.py projekty` | Projekty, aktualne wersje, otwarte i odłożone uwagi, niezapisane zmiany |
| `uwagi.py lista [SLUG] -o PLIK.md [--json PLIK.json]` | Czytelna lista poprawek z kadrami i opcjonalnie słowami |
| `uwagi.py zamknij SLUG ID="odpowiedź"` | Zamknięcie przeczytanej uwagi i odpowiedź przy następnej wersji |
| `uwagi.py odloz SLUG ID --powod "…"` | Odłożenie pomysłu bez blokowania nowej wersji |
| `uwagi.py sceny SLUG OŚ.json` | Podpięcie osi źródłowego renderu do aktualnej wersji |
| `uwagi.py flaga SLUG --at 12 --len 2 "Sprawdź napis"` | Notatka Claude'a na osi |
| `sygnal.py --studio KATALOG` | Odczyt nowych uwag na stdout; niczego nie zmienia, nie otwiera aplikacji |
| `lataj_trymer.py --studio KATALOG --kopie KATALOG_KOPII --sprawdz` | Kontrola trzech plików trymera i backendu |
| `lataj_trymer.py … --zastosuj` / `--cofnij` | Łatka tylko znanych sum 0.1.0 / odtworzenie oryginałów |

Łatka zmienia trzy pliki studia: `trimmer/app.js`, `trimmer/app.css`, `tools/notes.py`. Dodaje zaznaczanie fragmentu i rodzaje uwag, polski interfejs, skoki ⌥←/→ oraz poprawkę wpisywania litery N. Przed zmianą zachowuje oryginały. Nie stosuj jej do innej wersji aplikacji. Aktualizacja upstream może nadpisać zmiany; po niej wykonaj `--sprawdz` i zatrzymaj pracę, gdy wersja jest nieznana.

`sygnal.py` jest opcjonalny. Instalator nie zmienia globalnych hooków Claude'a ani Codexa. Jeśli ręcznie dodajesz go do hooka, wskaż `--studio` i interpreter nowego Maca. Sygnalizuje uwagi, ale nie jest zgodą na ich automatyczne wykonanie.

## Testy

```sh
python tests/test_recenzja.py
```

Test używa wyłącznie nowego katalogu tymczasowego oraz syntetycznych filmów FFmpeg. Nie czyta domyślnego studia. Część dotycząca łatki wymaga jawnego wskazania oryginalnego, świeżo utworzonego `.studio` przez `BMF_ORIGINALS`; `BMF_TEST_KIT` może wskazywać katalog zawierający `tools/common.py`. Bez tego testy łatki są wyraźnie pominięte. Nie uruchamiaj testu przeciwko projektom produkcyjnym.
