# Pochodzenie i prawa

- Aplikacja: `@businessmodelfirst/studio` **0.1.0**, BMF Creator Studio, Business Model First. [Oficjalny pakiet npm](https://www.npmjs.com/package/@businessmodelfirst/studio/v/0.1.0). Instalator pobiera go z rejestru npm, a integralność paczek sprawdza `package-lock.json`. Repo nie zawiera binariów ani pełnego kodu aplikacji BMF.
- Pakiety BMF mają deklarację `UNLICENSED`. Ta prywatna paczka służy instalacji na własnych komputerach użytkownika i nie nadaje praw do redystrybucji BMF. Obowiązują warunki autora aplikacji. Nie publikuj repo ani nie dopisuj licencji MIT do całości.
- Nasze narzędzia recenzji, łatka i moduły pomocnicze pochodzą z lokalnego huba Video Edycja. Lista skopiowanych plików i sum znajduje się w `provenance-review.json`. Zmiany przenośności i testy są opisane w tym pliku. Jest to wyodrębnienie narzędzi, bez źródłowych mediów i danych produkcji.
- Łatka trymera nakłada zmiany tylko na znane pliki BMF 0.1.0. Przed zmianą zachowuje lokalne oryginały. Przy nieznanych sumach należy przerwać, zamiast omijać sprawdzenie.
- Minimalna zależność Python: numpy, przypięta w `requirements.txt`; pozostaje na własnej licencji. Nie dołączamy jej kodu do repo.
- Połączenia instalatora: GitHub przy klonowaniu, npm/PyPI przy pobieraniu przypiętych zależności, potem lokalny `127.0.0.1` podczas inicjalizacji. Serwer uruchamiamy bez kluczy dostawców i OTEL. Logowanie BMF oraz zewnętrzne funkcje aplikacji wymagają osobnej decyzji użytkownika.

Weryfikacja przenośności: czysta instalacja oraz test syntetyczny na Macu autora. Nie jest to deklaracja testu na drugim fizycznym Macu ani na każdej wersji macOS/Intel. Wynik konkretnej wersji zapisuje `WERYFIKACJA.md`.
