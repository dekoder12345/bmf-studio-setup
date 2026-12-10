"""Łatka trymera studia BMF 0.1.0: zaznaczanie fragmentu i rodzaje uwag Nikodema (Usuń, Wymień, Przejście).

Co zmienia (tylko w folderze studia, pliki instaluje aplikacja BMF):
- `.studio/trimmer/app.js`:
  - pasek notatek nad klipami: przeciągnięcie myszą zaznacza fragment i od razu otwiera nową uwagę z jego
    długością; klawisze I / O zaznaczają początek i koniec na wskaźniku, potem N; Esc czyści zaznaczenie;
  - rodzaje: Do poprawy (domyślny dla nowej uwagi), Usuń, Wymień, Przejście, Animacja, Pomysł, Notatka;
  - pomoc (Shift+N, ?) opisuje zaznaczanie;
- `.studio/trimmer/app.css`: kolory nowych rodzajów, pasek i zaznaczenie;
- `.studio/tools/notes.py`: nowe rodzaje w `KINDS` (inaczej serwer trymera odrzuci zapis takiej uwagi);
- poprawka błędu 0.1.0: N nie wpisuje już litery „n” do pola nowej notatki;
- interfejs trymera domyślnie po polsku (przełącznik EN zostaje i jest zapamiętywany);
- ⌥← / ⌥→: skok do poprzedniej / następnej otwartej notatki (sprawdzanie odpowiedzi ✓ w nowej wersji).

Bezpieczeństwo:
- łata nakłada się tylko na pliki 0.1.0 o znanych sumach SHA-256; inna wersja (aktualizacja studia) =
  odmowa i komunikat: wtedy łatkę trzeba przenieść na nowy kod (albo poprosić autora studia o tę funkcję);
- oryginały przed pierwszą zmianą trafiają do `~/Developer/narzedzia-zew/bmf-studio/oryginaly-0.1.0/`;
- `--cofnij` przywraca oryginały co do bajtu; app.js po zmianie przechodzi `node --check`.
Aplikacja BMF nadpisuje te pliki przy aktualizacji, więc po aktualizacji uruchom `--sprawdz`.

Polecenia: `--sprawdz` (domyślnie: stan plików), `--zastosuj`, `--cofnij`. Kody: 0 OK, 1 błąd.
Po zmianie odśwież stronę trymera (⌘R), jeśli była otwarta.

Przykład:
  python "<repo>/narzedzia/recenzja/lataj_trymer.py" --zastosuj

Źródło: prośba Nikodema 9.12.2026 (zaznaczanie fragmentów i rodzaje uwag w studiu BMF).
"""
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _studio as S  # noqa: E402

ZNACZNIK = '[łata Video Edycja]'
KOPIE_DOMYSLNE = Path.home() / 'Developer' / 'narzedzia-zew' / 'bmf-studio' / 'oryginaly-0.1.0'
ORYGINALY = {  # BMF Creator Studio 0.1.0, pliki z 5.12.2026
    'trimmer/app.js': 'f934c77887fc3238f51fddd3fb348bb8ced097c7bd43262706168265b5f1499e',
    'trimmer/app.css': 'a1d44eb2051bd9752ff0cbe0ab2d16d1754f94c98f524cf06094000135d8134e',
    'tools/notes.py': 'df3b45048b3603fc8f57aeaf340384bb1dffed53b1a66e0427afb5d7c721979c',
}

ZAMIANY_APP = [
    # rodzaje uwag (kolejność = kolejność przycisków w formularzu)
    ('    kinds: { animation: "Animation", idea: "Idea", fix: "Fix", note: "Note" },',
     f'    kinds: {{ fix: "Fix", cut: "Remove", replace: "Replace", transition: "Transition", animation: "Animation", idea: "Idea", note: "Note" }}, // {ZNACZNIK}'),
    ('    kinds: { animation: "Animacja", idea: "Pomysł", fix: "Do poprawy", note: "Notatka" },',
     f'    kinds: {{ fix: "Do poprawy", cut: "Usuń", replace: "Wymień", transition: "Przejście", animation: "Animacja", idea: "Pomysł", note: "Notatka" }}, // {ZNACZNIK}'),
    # pomoc
    ('they show up here by themselves.",',
     'they show up here by themselves. A stretch: drag along the notes strip above the clips, or mark I (start) and O (end), then N.",'),
    ('— pojawiają się tu same.",',
     '— pojawiają się tu same. Fragment: przeciągnij myszą po pasku notatek nad klipami albo zaznacz I (początek) i O (koniec), potem N.",'),
    ('["N", "a note at the playhead (animation idea, fix…)"]',
     '["N", "a note at the playhead, or on the marked stretch"], ["drag the notes strip", "mark a stretch above the clips and add a note to it"], ["I / O", "start / end of a stretch at the playhead (Esc clears it)"]'),
    ('["N", "notatka na wskaźniku (pomysł na animację, poprawka…)"]',
     '["N", "uwaga na wskaźniku albo do zaznaczonego fragmentu"], ["przeciągnij po pasku notatek", "zaznacz fragment nad klipami i dodaj do niego uwagę"], ["I / O", "początek / koniec fragmentu na wskaźniku (Esc czyści)"]'),
    ('["Shift+N", "all notes; click one to go there"]',
     '["Shift+N", "all notes; click one to go there"], ["⌥← / ⌥→", "previous / next open note (in a new version: Claude\'s ✓ replies to your notes)"]'),
    ('["Shift+N", "wszystkie notatki; klik przenosi w to miejsce"]',
     '["Shift+N", "wszystkie notatki; klik przenosi w to miejsce"], ["⌥← / ⌥→", "poprzednia / następna otwarta notatka (w nowej wersji: odpowiedzi Claude\'a ✓ na twoje uwagi)"]'),
    # pasek notatek i zaznaczony fragment na osi
    ('  for (const n of S.notes) {\n    const at = placeOf(n);\n',
     f'''  // {ZNACZNIK} pasek notatek: przeciągnięcie zaznacza fragment (S.range, sekundy montażu)
  const lane = document.createElement("div");
  lane.className = "lane";
  lane.title = S.lang === "pl" ? "Przeciągnij, aby zaznaczyć fragment i dodać uwagę" : "Drag to mark a stretch and add a note";
  tl.appendChild(lane);
  if (S.range) {{
    const r = document.createElement("div");
    r.className = "range";
    tl.appendChild(r);
    drawRange(r);
  }}
  for (const n of S.notes) {{
    const at = placeOf(n);
'''),
    ('tlEl.addEventListener("mousedown", (e) => {\n  if (e.button !== 0) return;\n',
     f'''tlEl.addEventListener("mousedown", (e) => {{
  if (e.button !== 0) return;
  // {ZNACZNIK} przeciągnięcie po pasku notatek zaznacza fragment; puszczenie otwiera nową uwagę
  if (e.target.closest(".lane")) {{
    e.preventDefault();
    const tAt = (ev) => Math.max(0, Math.min(totalLength(), (ev.clientX - tlEl.getBoundingClientRect().left) / S.zoom));
    const a = tAt(e);
    S.range = {{ a, b: a }};
    renderList();
    moveHead(a);
    const move = (ev) => {{
      S.range.b = tAt(ev);
      const r = tlEl.querySelector(".range");
      if (r) drawRange(r);
    }};
    const up = () => {{
      window.removeEventListener("mousemove", move);
      window.removeEventListener("mouseup", up);
      if (Math.abs(S.range.b - S.range.a) < 0.15) {{
        S.range = null;
        renderList();
        return;
      }}
      addNoteAtHead();
    }};
    window.addEventListener("mousemove", move);
    window.addEventListener("mouseup", up);
    return;
  }}
'''),
    ('function addNoteAtHead() {\n  stopPlay();\n  S.noteDraft = { id: null, kind: "note", text: "", len: 0, done: false, author: "person", ...pinAt(S.head) };\n  openPanel("note");\n}\n',
     f'''function addNoteAtHead() {{
  stopPlay();
  // {ZNACZNIK} zaznaczony fragment (przeciągnięcie albo I/O): uwaga od jego początku na całą długość
  const r = S.range && Math.abs(S.range.b - S.range.a) >= 0.15 ? S.range : null;
  const t0 = r ? Math.min(r.a, r.b) : S.head;
  const len = r ? Number(Math.abs(r.b - r.a).toFixed(1)) : 0;
  if (r) moveHead(t0);
  S.noteDraft = {{ id: null, kind: "fix", text: "", len, done: false, author: "person", ...pinAt(t0) }};
  openPanel("note");
}}
/** {ZNACZNIK} położenie i podpis zaznaczonego fragmentu na osi. */
function drawRange(el) {{
  const a = Math.min(S.range.a, S.range.b);
  const d = Math.abs(S.range.b - S.range.a);
  el.style.left = `${{a * S.zoom}}px`;
  el.style.width = `${{Math.max(2, d * S.zoom)}}px`;
  el.dataset.d = `${{clock(a)}} · ${{d.toFixed(1)}} s`;
}}
/** {ZNACZNIK} ⌥← / ⌥→: wskaźnik do poprzedniej / następnej otwartej notatki (np. odpowiedzi ✓ w nowej wersji). */
function jumpNote(d) {{
  const ats = S.notes.filter((n) => !n.done).map(placeOf).filter((t) => t !== null).sort((x, y) => x - y);
  const t = d > 0 ? ats.find((x) => x > S.head + 0.05) : ats.filter((x) => x < S.head - 0.05).pop();
  if (t !== undefined) moveHead(t);
}}
'''),
    ('    if (d.id) await noteOps([{ op: "update", id: d.id, text, kind: d.kind, len, done: !!($("noteDone") && $("noteDone").checked) }]);\n',
     f'    S.range = null; // {ZNACZNIK}\n'
     '    if (d.id) await noteOps([{ op: "update", id: d.id, text, kind: d.kind, len, done: !!($("noteDone") && $("noteDone").checked) }]);\n'),
    # interfejs po polsku, dopóki Nikodem sam nie przełączy (marka Szhakal nie ma style.json, więc studio dawało EN)
    ('  } else if (mod || e.altKey) {\n    return;\n  } else if (e.key === "ArrowLeft" || e.key === "ArrowRight") {\n',
     f'''  }} else if (e.altKey && !mod && (e.key === "ArrowLeft" || e.key === "ArrowRight")) {{
    e.preventDefault(); // {ZNACZNIK} skok między notatkami
    jumpNote(e.key === "ArrowLeft" ? -1 : 1);
  }} else if (mod || e.altKey) {{
    return;
  }} else if (e.key === "ArrowLeft" || e.key === "ArrowRight") {{
'''),
    ('  if (!S.lang) S.lang = store.get("trim.lang") || (String(S.project?.lang || "en").startsWith("pl") ? "pl" : "en");\n',
     f'  if (!S.lang) S.lang = store.get("trim.lang") || "pl"; // {ZNACZNIK}\n'),
    ('  } else if (e.key === "Escape") {\n    S.sel = null;\n    renderList();\n',
     f'  }} else if (e.key === "Escape") {{\n    S.sel = null;\n    S.range = null; // {ZNACZNIK}\n    renderList();\n'),
    ('  else if (key === "n") e.shiftKey ? openPanel("notes") : addNoteAtHead();\n',
     f'''  else if (key === "i" || key === "o") {{
    // {ZNACZNIK} I / O: początek / koniec fragmentu na wskaźniku
    const r = S.range || {{ a: S.head, b: S.head }};
    if (key === "i") r.a = S.head;
    else r.b = S.head;
    S.range = r;
    renderList();
  }} else if (key === "n") {{
    e.preventDefault(); // {ZNACZNIK} bez tego litera „n” trafiała do pola nowej notatki
    e.shiftKey ? openPanel("notes") : addNoteAtHead();
  }}
'''),
]

DOPISEK_CSS = f'''
/* {ZNACZNIK} rodzaje uwag Nikodema, pasek notatek i zaznaczony fragment */
.kind-cut {{ background: #ff5f5f; }}
.kind-replace {{ background: #5ec8f2; }}
.kind-transition {{ background: #7ee0a8; }}
.tl .lane {{ position: absolute; left: 0; right: 0; top: 16px; height: 20px; cursor: crosshair; z-index: 1; }}
.tl .lane:hover {{ background: rgba(255, 255, 255, 0.05); }}
.tl .range {{ position: absolute; top: 16px; bottom: 0; background: rgba(242, 181, 68, 0.16); border-left: 2px solid var(--accent); border-right: 2px solid var(--accent); z-index: 2; pointer-events: none; }}
.tl .range::after {{ content: attr(data-d); position: absolute; left: 4px; top: 2px; font-size: 10px; color: var(--accent); white-space: nowrap; }}
'''

ZAMIANY_NOTES = [
    ('KINDS = ("animation", "idea", "fix", "note")\n',
     f'KINDS = ("animation", "idea", "fix", "note", "cut", "replace", "transition")  # {ZNACZNIK}: Usuń, Wymień, Przejście\n'),
]


def sha(dane: bytes) -> str:
    return hashlib.sha256(dane).hexdigest()


def zamien(tekst: str, zamiany: list[tuple[str, str]], plik: str) -> str:
    for stary, nowy in zamiany:
        if tekst.count(stary) != 1:
            raise S.BladStudia(f'{plik}: kotwica łatki występuje {tekst.count(stary)} razy (oczekiwano 1): {stary[:70]!r}')
        tekst = tekst.replace(stary, nowy)
    return tekst


def latany(rel: str, oryginal: str) -> str:
    if rel == 'trimmer/app.js':
        return zamien(oryginal, ZAMIANY_APP, rel)
    if rel == 'trimmer/app.css':
        return oryginal.rstrip('\n') + '\n' + DOPISEK_CSS
    return zamien(oryginal, ZAMIANY_NOTES, rel)


def stan(kit: Path, kopie: Path) -> dict[str, str]:
    """oryginał | załatany | starsza łatka | inna wersja | brak."""
    out = {}
    for rel, suma in ORYGINALY.items():
        p = kit / rel
        if not p.exists():
            out[rel] = 'brak'
            continue
        b = p.read_bytes()
        if sha(b) == suma:
            out[rel] = 'oryginał'
            continue
        kopia = kopie / rel
        if kopia.exists() and sha(kopia.read_bytes()) == suma:
            tekst = b.decode('utf-8', errors='replace')
            if tekst == latany(rel, kopia.read_text(encoding='utf-8')):
                out[rel] = 'załatany'
            else:  # nasza wcześniejsza łatka: nakładamy nową na oryginał z kopii
                out[rel] = 'starsza łatka' if ZNACZNIK in tekst else 'inna wersja'
        else:
            out[rel] = 'inna wersja'
    return out


def sprawdz_js(tekst: str, folder: Path) -> None:
    node = shutil.which('node') or '/usr/local/bin/node'
    if not Path(node).exists():
        print('Uwaga: brak node, pomijam kontrolę składni app.js')
        return
    tmp = folder / '.app-lata-kontrola.js'
    tmp.write_text(tekst, encoding='utf-8')
    try:
        r = subprocess.run([node, '--check', str(tmp)], capture_output=True, text=True, timeout=60)
    finally:
        tmp.unlink(missing_ok=True)
    if r.returncode != 0:
        raise S.BladStudia(f'app.js po łatce nie przechodzi node --check:\n{r.stderr[-800:]}')


def zapisz(p: Path, tekst: str) -> None:
    tmp = p.with_name(f'.{p.name}.lata-tmp')
    tmp.write_text(tekst, encoding='utf-8')
    os.replace(tmp, p)


def main() -> int:
    ap = argparse.ArgumentParser(description='Łatka trymera studia BMF 0.1.0: zaznaczanie fragmentu i rodzaje uwag.')
    g = ap.add_mutually_exclusive_group()
    g.add_argument('--sprawdz', action='store_true', help='pokaż stan plików (domyślnie)')
    g.add_argument('--zastosuj', action='store_true', help='nałóż łatkę')
    g.add_argument('--cofnij', action='store_true', help='przywróć oryginały')
    ap.add_argument('--studio', help=f'folder studia (domyślnie {S.STUDIO_DOMYSLNE} albo $STUDIO_BMF)')
    ap.add_argument('--kopie', help=f'folder kopii oryginałów (domyślnie {KOPIE_DOMYSLNE})')
    a = ap.parse_args()
    try:
        kit = S.Studio(a.studio).kit
        kopie = Path(a.kopie).expanduser() if a.kopie else KOPIE_DOMYSLNE
        st = stan(kit, kopie)
        for rel, s in st.items():
            print(f'{rel:18s} {s}')
        if a.zastosuj:
            zle = [r for r, s in st.items() if s not in ('oryginał', 'załatany', 'starsza łatka')]
            if zle:
                raise S.BladStudia(f'nieznana wersja plików ({", ".join(zle)}): łatka jest dla studia 0.1.0. '
                                   'Po aktualizacji studia trzeba ją przenieść na nowy kod.')
            nowe = {}
            for rel, s in st.items():
                if s in ('oryginał', 'starsza łatka'):
                    oryg = (kit / rel if s == 'oryginał' else kopie / rel).read_text(encoding='utf-8')
                    nowe[rel] = (oryg, latany(rel, oryg))
            if 'trimmer/app.js' in nowe:
                sprawdz_js(nowe['trimmer/app.js'][1], kit / 'trimmer')
            for rel, (oryg, nowy) in nowe.items():  # najpierw kopie oryginałów, potem zmiany
                kopia = kopie / rel
                if not kopia.exists():
                    kopia.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(kit / rel, kopia)
                if sha(kopia.read_bytes()) != ORYGINALY[rel]:
                    raise S.BladStudia(f'kopia oryginału ma złą sumę: {kopia}')
            for rel, (oryg, nowy) in nowe.items():
                zapisz(kit / rel, nowy)
            print(f'Załatano plików: {len(nowe)}' + (' (reszta już była)' if len(nowe) < len(st) else '') +
                  '. Odśwież stronę trymera (⌘R), jeśli jest otwarta.')
        elif a.cofnij:
            n = 0
            for rel, s in st.items():
                if s in ('załatany', 'starsza łatka'):
                    shutil.copy2(kopie / rel, kit / rel)
                    n += 1
                elif s == 'inna wersja':
                    print(f'Pomijam {rel}: nieznana wersja, nie ruszam')
            print(f'Przywrócono oryginały: {n}')
        return 0
    except S.BladStudia as e:
        print(f'BŁĄD: {e}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
