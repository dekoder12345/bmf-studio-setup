# Recenzja wersji — rozszerzenie lokalne

Repo narzędzi: `__REPO__`
Folder tego studia: `__STUDIO__`

Rozmawiaj po polsku. Jest to lekka instalacja do oglądania i poprawiania gotowych wersji. Nie uruchamiaj automatycznie całego `.studio/setup.sh`: lokalny Whisper i produkcja Remotion nie należą do minimalnej instalacji. Wykorzystaj gotowe słowa albo import bez transkrypcji. Płatnych usług nie włączaj bez zgody.

## Polecenia

Wywołuj narzędzia po pełnej ścieżce z repo, niezależnie od bieżącego katalogu:

```bash
"__REPO__/bin/recenzja" do-studia "/sciezka/film_v01.mp4" --tytul "Mój film" --bez-transkrypcji
"__REPO__/bin/recenzja" uwagi projekty
"__REPO__/bin/recenzja" podglad SLUG
"__REPO__/bin/recenzja" uwagi lista SLUG -o "/sciezka/poprawki/uwagi.md"
"__REPO__/bin/recenzja" uwagi zamknij SLUG ID="co poprawiono"
"__REPO__/bin/recenzja" uwagi odloz SLUG ID --powod "do następnej wersji"
```

`podglad` uruchamia lokalny trymer z naszą łatką i otwiera go na polecenie użytkownika. Sam przycisk trymera wewnątrz BMF może używać wbudowanego interfejsu bez tych rozszerzeń. Nie podmieniaj binarki BMF. `bin/studio` uruchamia główną aplikację, bez automatycznego importu.

## Obieg

Po QC importuj każdą kolejną wersję z tym samym tytułem projektu. Nie otwieraj studia po każdym pliku; użytkownik decyduje, kiedy ogląda. W trymerze I/O zaznacza fragment, N dodaje uwagę, a ⌥←/⌥→ przeskakuje po otwartych notatkach. Można zaznaczyć fragment myszą na pasku notatek.

Po informacji, że użytkownik skończył, odczytaj `uwagi lista`. Następnie popraw oryginalny projekt renderu, sprawdź gotowy eksport i zamknij przeczytane uwagi z konkretnymi odpowiedziami. Niewykonane pomysły odłóż jawnie. Dopiero wtedy importuj kolejną wersję; odpowiedzi ✓ i odłożone uwagi zostaną przeniesione na nową oś. Przy dopasowaniu przybliżonym sprawdź miejsce ręcznie. Otwarte uwagi i niezapisany szkic trymera blokują zmianę wersji — nie obchodź tego bez potrzeby.

Do powiązania komentarzy ze scenami podaj `--sceny /sciezka/timeline.json`. Do mowy podaj istniejący `--slowa /sciezka/film.slowa.json`. Bez słów nadal działają komentarze i dopasowanie na podstawie obrazu.

## Ograniczenia i dane

Trymer operuje na spłaszczonym MP4, a nie warstwach źródłowego projektu Remotion. Zachowuj projekty źródłowe. Zmiany w projekcie źródłowym mogą wymagać renderu nowej wersji. Sam import oraz zamknięcie uwagi nie są akceptacją filmu przez użytkownika.

Nie zapisuj filmów, marek, sekretów ani danych konta w repo instalatora. Nie kopiuj profilu BMF z innego komputera. Po aktualizacji sprawdź łatkę przez `bin/recenzja lataj-trymer --sprawdz`; przy nieznanej sumie zatrzymaj aktualizację i poproś o adaptację do nowej wersji. Studio obsługuje dane lokalnie; nie włączaj dostępu z sieci.
