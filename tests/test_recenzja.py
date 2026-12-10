"""Test obszaru recenzja/: do_studia.py, uwagi.py i lataj_trymer.py na udawanym studiu BMF (bez sieci).

Udawane studio ma własny studio.json i atrapy narzędzi studia (ingest, catalog, transcribe). Dwie syntetyczne
wersje filmu (v1 3 s, v2 3,5 s). Łatka trymera: na kopiach prawdziwych plików studia 0.1.0, jeśli są na dysku
w katalogu BMF_ORIGINALS; inaczej ta część jest pominięta z komunikatem. Test nie odczytuje domyślnego studia.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TU = Path(__file__).resolve()
N = TU.parents[1] / 'narzedzia'
R = N / 'recenzja'
sys.path.insert(0, str(R))
import _studio as S  # noqa: E402
import _mapa as M  # noqa: E402
import _sceny as Z  # noqa: E402
import lataj_trymer as L  # noqa: E402

_TMP = tempfile.TemporaryDirectory(prefix='bmf-review-tests-')
W = Path(_TMP.name)
STUDIO = W / 'Studio testowe'
KIT = STUDIO / '.studio'
sys.path.insert(0, str(N))
from wspolne.media import FFMPEG, FFPROBE  # noqa: E402

bledy = []


def sprawdz(warunek, opis):
    print(('OK   ' if warunek else 'BŁĄD ') + opis)
    if not warunek:
        bledy.append(opis)


def uruchom(narzedzie, *args):
    r = subprocess.run([sys.executable, str(R / narzedzie), *args], capture_output=True, text=True, timeout=300)
    return r.returncode, r.stdout + r.stderr


# ── mapa czasu i sceny (bez studia) ────────────────────────────────────────────────────────────────
st = [(0.0, 0.3, 'Dzień'), (0.3, 0.6, 'dobry,'), (0.6, 1.0, 'to'), (1.0, 1.4, 'jest'), (1.4, 2.0, 'zbędne'),
      (2.0, 2.4, 'zdanie.'), (3.0, 3.3, 'A'), (3.3, 3.8, 'tu'), (3.8, 4.2, 'koniec.')]
no = [(a, b, w) for a, b, w in st[:3]] + [(a - 1.4, b - 1.4, w) for a, b, w in st[6:]]   # wycięte 1,0–2,4 s
mp = M.Mapa(M.najdluzszy_rosnacy(M.kotwice_slow(st, no)), 4.2, 2.8)
sprawdz(abs(mp.przenies(0.5).t - 0.5) < 0.01 and mp.przenies(0.5).pewne, 'mapa: przed cięciem bez zmian')
sprawdz(abs(mp.przenies(3.5).t - 2.1) < 0.01, 'mapa: po cięciu przesunięte o 1,4 s')
m_ciete = mp.przenies(1.5)
sprawdz(1.0 <= m_ciete.t <= 1.6 and m_ciete.wycieto > 1.0 and not m_ciete.pewne, 'mapa: wycięty środek → miejsce cięcia, wycięto > 1 s')
sprawdz(M.najdluzszy_rosnacy([(0, 0), (1, 1), (2, 9), (3, 3), (4, 4)]) == [(0, 0), (1, 1), (3, 3), (4, 4)],
        'mapa: fałszywa para spoza kolejności wypada')
sprawdz(M.najdluzszy_rosnacy([(1, 1), (1, 2), (2, 3)]) in ([(1, 1), (2, 3)], [(1, 2), (2, 3)]), 'mapa: jeden stary czas = jedna para')
sprawdz(abs(M.Mapa([], 10, 5).przenies(4).t - 2) < 1e-6, 'mapa bez kotwic: proporcja długości')
os_r = W / 'os-renderu.json'
os_r.parent.mkdir(parents=True, exist_ok=True)
os_r.write_text(json.dumps({'fps': '25', 'layers': [{'id': 'L1', 'src': 'media/plaza.mp4', 'from': 0, 'dur': 50},
                                                   {'id': 'L2', 'src': 'media/las.mp4', 'from': 50, 'dur': 50}],
                            'overlays': [{'kind': 'tag', 'text': 'Cena 99 zł', 'start': 25, 'end': 75}],
                            'captions': [{'start': 0, 'end': 10, 'words': []}],
                            'sceny_s': [{'id': 'S1', 't0': 0.0, 't1': 4.0, 'nazwa': 'Wstęp'}]}), encoding='utf-8')
sc = Z.wczytaj_sceny(os_r)
sprawdz(list(sc['sciezki']) == ['layers', 'overlays', 'sceny_s'] and sc['sciezki']['layers'][1][:2] == [2.0, 4.0],
        'sceny: klatki → sekundy (fps tekstem), kolejność ścieżek, napisy pominięte')
op = Z.opis_miejsca(sc, [1.0, 2.0], 4.0, 1.5, None)
sprawdz(op[0] == 'layers: L1 · plaza.mp4 (0:00,0–0:02,0)' and 'Cena 99 zł' in op[1] and op[-1] == 'ujęcie 2/3 (0:01,0–0:02,0)',
        f'sceny: opis miejsca uwagi ({op})')

# ── udawane studio ───────────────────────────────────────────────────────────────────────────────
(KIT / 'tools').mkdir(parents=True)
(KIT / '.venv' / 'bin').mkdir(parents=True)
os.symlink(sys.executable, KIT / '.venv' / 'bin' / 'python')
(KIT / 'studio.json').write_text(json.dumps({
    'standard': 1, 'language': 'pl', 'defaultBrand': 'Szhakal',
    'folders': {'footage': 'Nagrania', 'projects': 'Projekty', 'brands': 'Marki', 'photos': 'Zdjęcia'},
    'project': {'idea': 'Pomysł.md'}}), encoding='utf-8')
(KIT / 'tools' / 'ingest.py').write_text(f'''
import hashlib, json, os, shutil, subprocess, sys
from pathlib import Path
kit = Path(__file__).resolve().parent.parent
lib = kit / "library"; (lib / "proxies").mkdir(parents=True, exist_ok=True)
mp = lib / "manifest.json"
man = json.loads(mp.read_text()) if mp.exists() else {{"clips": {{}}}}
for a in sys.argv[1:]:
    p = Path(a).resolve()
    d = json.loads(subprocess.run([{FFPROBE!r}, "-v", "error", "-print_format", "json",
        "-show_format", "-show_streams", str(p)], capture_output=True, text=True, check=True).stdout)
    v = [s for s in d["streams"] if s["codec_type"] == "video"][0]
    cid = "20261209-120000-" + hashlib.sha1(f"{{p.name}}|{{p.stat().st_size}}".encode()).hexdigest()[:4]
    man["clips"][cid] = {{"source": os.path.relpath(p, kit), "duration": float(d["format"]["duration"]), "fps": 25.0,
        "fps_std": "25", "width": v["width"], "height": v["height"], "audio": True, "kind": "video"}}
    shutil.copy(p, lib / "proxies" / f"{{cid}}.mp4")
    print("ingest", cid)
mp.write_text(json.dumps(man))
''', encoding='utf-8')
(KIT / 'tools' / 'catalog.py').write_text('print("katalog")\n', encoding='utf-8')
(KIT / 'tools' / 'transcribe.py').write_text('''
import json, sys
from pathlib import Path
lib = Path(__file__).resolve().parent.parent / "library" / "transcripts"; lib.mkdir(parents=True, exist_ok=True)
for cid in [a for a in sys.argv[1:] if not a.startswith("--") and a != "pl"]:
    (lib / f"{cid}.json").write_text(json.dumps({"language": "pl", "backend": "atrapa", "speech": True,
        "segments": [{"start": 0.5, "end": 1.0, "text": "whisper", "words": [{"w": "whisper", "start": 0.5, "end": 1.0}]}]}))
''', encoding='utf-8')

# ── dwie wersje filmu ────────────────────────────────────────────────────────────────────────────
ZR = W / 'render'
ZR.mkdir(parents=True)
for nazwa, dl in (('Film-testowy_v1.mp4', 3.0), ('Film-testowy_v2.mp4', 3.5)):
    subprocess.run([FFMPEG, '-nostdin', '-loglevel', 'error', '-f', 'lavfi', '-i', f'testsrc2=size=320x180:rate=25:duration={dl}',
                    '-f', 'lavfi', '-i', f'sine=frequency=440:duration={dl}', '-c:v', 'libx264', '-pix_fmt', 'yuv420p',
                    '-c:a', 'aac', '-shortest', str(ZR / nazwa)], check=True, timeout=120)
slowa = {'zrodlo': 'Film-testowy_v1.mp4', 'jezyk': 'pol', 'model': 'test', 'tekst': 'Dzień dobry. To jest test.',
         'slowa': [{'t0': 0.2, 't1': 0.5, 'w': 'Dzień', 'p': 1}, {'t0': 0.5, 't1': 0.9, 'w': 'dobry.', 'p': 1},
                   {'t0': 2.0, 't1': 2.2, 'w': 'To', 'p': 1}, {'t0': 2.2, 't1': 2.4, 'w': 'jest', 'p': 1},
                   {'t0': 2.4, 't1': 2.8, 'w': 'test.', 'p': 1}]}
(ZR / 'v1.slowa.json').write_text(json.dumps(slowa, ensure_ascii=False), encoding='utf-8')

# 1. pierwsza wersja
kod, out = uruchom('do_studia.py', str(ZR / 'Film-testowy_v1.mp4'), '--tytul', 'Film testowy — próba',
                   '--slowa', str(ZR / 'v1.slowa.json'), '--opis', 'Test narzędzi.', '--studio', str(STUDIO),
                   '--raport', str(W / 'raport1.json'))
sprawdz(kod == 0, f'do_studia v1: kod 0 ({out.strip().splitlines()[-1] if out.strip() else ""})')
studio = S.Studio(STUDIO)
p = studio.projekt('film-testowy-proba')
sprawdz(p is not None and p.tytul == 'Film testowy — próba', 'projekt z tytułu i slugu')
sprawdz((STUDIO / 'Nagrania' / 'Film testowy — próba' / 'Film-testowy_v1.mp4').exists(), 'plik w Nagraniach')
edl = p.edl()
c1 = edl['clips'][0]['id']
sprawdz(len(edl['clips']) == 1 and edl['clips'][0]['in'] == 0 and abs(edl['clips'][0]['out'] - 3.0) < 0.1
        and edl['clips'][0]['role'] == 'v1' and edl['format'] == '16x9' and edl['fps'] == 25, 'edl: jeden klip na całą v1')
tr = json.loads(studio.transkrypt(c1).read_text(encoding='utf-8'))
sprawdz(tr['backend'].startswith('scribe') and len(tr['segments']) == 2 and tr['segments'][0]['text'] == 'Dzień dobry.',
        'słowa ze Scribe w formacie studia (2 segmenty, cięte na pauzie)')
sprawdz(studio.transkrypt(c1).with_suffix('.srt').read_text().startswith('1\n00:00:00,200 --> 00:00:00,900\nDzień dobry.'),
        'napisy .srt')
sprawdz('## Wersje' in (p.folder / 'Pomysł.md').read_text() and '`Film-testowy_v1.mp4`' in (p.folder / 'Pomysł.md').read_text(),
        'Pomysł.md z listą wersji')
sprawdz((KIT / 'library' / 'notes' / f'{c1}.md').exists(), 'opis klipu w bibliotece')
sprawdz([w['wersja'] for w in p.wersje_huba()] == ['v1'], 'znacznik huba: recenzja.json z wersją v1')

# 2. powtórka bez zmian
kod, out = uruchom('do_studia.py', str(ZR / 'Film-testowy_v1.mp4'), '--slug', 'film-testowy-proba', '--studio', str(STUDIO))
sprawdz(kod == 0 and 'bez zmian' in out and not (p.tech / 'work' / 'trim').exists(), 'powtórne wgranie: edl bez zmian, bez kopii')

# 3. uwagi z trymera (jak zapisuje trim.py) i cięcie w trymerze
notatki = [
    {'id': 'n-aaa111', 'kind': 'cut', 'text': 'to usuń', 'src': 2.0, 'len': 0.8, 'author': 'person',
     'created': '2026-12-09 20:00:00', 'done': False, 'clip': c1},
    {'id': 'n-bbb222', 'kind': 'transition', 'text': 'tu szybkie przejście', 'src': 0.6, 'len': 0, 'author': 'person',
     'created': '2026-12-09 20:01:00', 'done': False, 'clip': c1},
    {'id': 'n-ccc333', 'kind': 'note', 'text': 'stara flaga', 'src': 1.0, 'len': 0, 'author': 'ai',
     'created': '2026-12-09 19:00:00', 'done': False, 'clip': c1},
]
p.zapisz_notatki(notatki)
edl_ciete = dict(edl, clips=[{**edl['clips'][0], 'out': 1.2}, {**edl['clips'][0], 'in': 1.6, 'out': edl['clips'][0]['out'], 'mute': True}])
S.zapisz_json(p.edl_plik, edl_ciete)
kod, out = uruchom('uwagi.py', '--studio', str(STUDIO), 'lista', '-o', str(W / 'uwagi.md'), '--json', str(W / 'uwagi.json'))
md = (W / 'uwagi.md').read_text(encoding='utf-8')
js = json.loads((W / 'uwagi.json').read_text(encoding='utf-8'))
sprawdz(kod == 0 and 'Uwag: 2' in out, 'lista: 2 otwarte uwagi Nikodema (bez flagi Claude\'a)')
pj = js['projekty'][0]
sprawdz([n['id'] for n in pj['notatki']] == ['n-bbb222', 'n-aaa111'], 'uwagi w kolejności czasu')
sprawdz('**Usuń** 0:02,0–0:02,8 (0,8 s)' in md and '„to usuń”' in md, 'fragment: rodzaj po polsku, czas od–do')
sprawdz(pj['notatki'][1]['mowa'] == 'To jest test.' and pj['notatki'][0]['mowa'] == 'Dzień dobry.', 'mowa w miejscu uwagi')
sprawdz(all(Path(k).exists() for n in pj['notatki'] for k in n['kadry']) and len(pj['notatki'][0]['kadry']) == 1,
        'kadry z podglądu (punkt: 1)')
sprawdz(any('wycięte w trymerze: 0:01,2–0:01,6' in z for z in pj['zmiany_trymera'])
        and any('wyciszony dźwięk' in z for z in pj['zmiany_trymera']), 'zmiany w trymerze: wycięty fragment i wyciszenie')
# montaż studia z wielu źródeł bez znacznika huba: bez fałszywych „wycięć”
obcy = studio.projekty / 'Obcy montaż' / '.studio'
S.zapisz_json(obcy / 'project.json', {'id': 'obcy-montaz', 'title': 'Obcy montaż'})
S.zapisz_json(obcy / 'edl.json', {'title': 'x', 'fps': 25, 'clips': [{'id': c1, 'in': 0.5, 'out': 1.0}, {'id': 'inny-klip', 'in': 0, 'out': 2}]})
from uwagi import zmiany_trymera  # noqa: E402
sprawdz(zmiany_trymera(studio.projekt('obcy-montaz'), c1, 3.0) == [], 'obcy montaż z wielu źródeł: bez zmian trymera')
import shutil as _sh; _sh.rmtree(obcy.parent)
S.zapisz_json(p.edl_plik, edl)

# 4. bezpiecznik: otwarte uwagi blokują v2
kod, out = uruchom('do_studia.py', str(ZR / 'Film-testowy_v2.mp4'), '--slug', 'film-testowy-proba', '--studio', str(STUDIO))
sprawdz(kod == 1 and 'otwartych uwag' in out and not (STUDIO / 'Nagrania' / 'Film testowy — próba' / 'Film-testowy_v2.mp4').exists(),
        'otwarte uwagi blokują nową wersję, nic nie skopiowane')

# 5. zamknięcie: tylko uwagi z ostatniej listy; dopisana później zostaje otwarta
sprawdz(p.znacznik().get('odczytane', {}).get('ids') == ['n-bbb222', 'n-aaa111'], 'lista zapisuje, które uwagi Claude przeczytał')
p.zapisz_notatki(p.notatki() + [{'id': 'n-ddd444', 'kind': 'idea', 'text': 'dopisane po liście', 'src': 1.0, 'len': 0,
                                 'author': 'person', 'created': '2026-12-09 20:05:00', 'done': False, 'clip': c1}])
kod, out = uruchom('uwagi.py', '--studio', str(STUDIO), 'zamknij', 'film-testowy-proba', '--wszystkie', '--odpowiedz', 'poprawione w v2')
nn = {n['id']: n for n in p.notatki()}
sprawdz(kod == 0 and nn['n-aaa111']['done'] and nn['n-bbb222']['odpowiedz'] == 'poprawione w v2' and not nn['n-ccc333']['done'],
        'zamknij --wszystkie: tylko uwagi Nikodema')
sprawdz(not nn['n-ddd444']['done'] and 'Zostawiam otwarte 1' in out, 'uwaga dopisana po liście zostaje otwarta')
kod, out = uruchom('uwagi.py', '--studio', str(STUDIO), 'zamknij', 'film-testowy-proba', 'n-ddd444')
sprawdz(kod == 0 and {n['id']: n for n in p.notatki()}['n-ddd444']['done'], 'zamknięcie pojedynczej uwagi po id')
# niezapisane zmiany w trymerze blokują nową wersję
szkic = p.szkic()
S.zapisz_json(szkic, {'base': 'x', 'hist': [[], [1]], 'hi': 1})
import os as _os, time as _t
_os.utime(szkic, (_t.time() + 5, _t.time() + 5))
kod, out = uruchom('do_studia.py', str(ZR / 'Film-testowy_v2.mp4'), '--slug', 'film-testowy-proba', '--studio', str(STUDIO))
sprawdz(kod == 1 and 'niezapisane zmiany' in out, 'niezapisane zmiany w trymerze blokują nową wersję')
szkic.unlink()
kod, out = uruchom('uwagi.py', '--studio', str(STUDIO), 'zamknij', 'film-testowy-proba', 'n-nie-ma')
sprawdz(kod == 1, 'zamknięcie nieistniejącej notatki: błąd')

# 6. v2 z flagą (słowa lokalnym Whisperem studia, tu atrapa)
kod, out = uruchom('do_studia.py', str(ZR / 'Film-testowy_v2.mp4'), '--slug', 'film-testowy-proba', '--studio', str(STUDIO),
                   '--flaga', '1,5:0,5:Poprawione przejście', '--flaga', '9:0:poza filmem')
edl2 = p.edl()
c2 = edl2['clips'][0]['id']
kopie = list((p.tech / 'work' / 'trim').glob('edl-*.json'))
sprawdz(kod == 0 and c2 != c1 and edl2['clips'][0]['role'] == 'v2', 'v2 w edl')
sprawdz(len(kopie) == 1 and json.loads(kopie[0].read_text())['clips'][0]['id'] == c1, 'poprzedni edl w work/trim (panel wersji)')
flagi = [n for n in p.notatki() if n['author'] == 'ai' and n['clip'] == c2 and not n.get('odpowiedz_do')]
sprawdz(len(flagi) == 1 and flagi[0]['src'] == 1.5 and flagi[0]['len'] == 0.5 and 'poza filmem' in out, 'flaga Claude\'a w v2, flaga poza filmem pominięta')
odp = {n['odpowiedz_do']: n for n in p.notatki() if n['clip'] == c2 and n.get('odpowiedz_do')}
sprawdz(set(odp) == {'n-aaa111', 'n-bbb222', 'n-ddd444'} and 'odpowiedzi ✓ 3' in out, 'v2: odpowiedzi ✓ przy 3 zamkniętych uwagach')
sprawdz(abs(odp['n-aaa111']['src'] - 2.0) < 0.15 and abs(odp['n-aaa111']['len'] - 0.8) < 0.15
        and odp['n-aaa111']['text'] == '✓ Usuń: to usuń → poprawione w v2', 'odpowiedź ✓ w tym samym miejscu (v2 = v1 + 0,5 s na końcu)')
sprawdz(all(n.get('przeniesiona') == c2 for n in p.notatki() if n['id'] in odp), 'stare uwagi oznaczone jako przeniesione')
sprawdz(studio.transkrypt(c2).exists(), 'v2 bez --slowa: Whisper studia')
kod, out = uruchom('uwagi.py', '--studio', str(STUDIO), 'projekty')
sprawdz(kod == 0 and 'Film-testowy_v2.mp4' in out and 'otwarte uwagi:  0' in out, 'projekty: aktualna wersja i brak otwartych uwag')
kod, out = uruchom('uwagi.py', '--studio', str(STUDIO), 'flaga', 'film-testowy-proba', '--at', '2', 'sprawdź koniec')
sprawdz(kod == 0 and len([n for n in p.notatki() if n['author'] == 'ai' and n['clip'] == c2 and not n.get('odpowiedz_do')]) == 2,
        'uwagi.py flaga')
kod, out = uruchom('do_studia.py', str(ZR / 'Film-testowy_v2.mp4'), '--slug', 'film-testowy-proba', '--studio', str(STUDIO))
sprawdz(kod == 0 and len([n for n in p.notatki() if n['clip'] == c2 and n.get('odpowiedz_do')]) == 3, 'ponowne wgranie v2: bez dubli ✓')

# 6b. v3 = v2 bez 1,0–2,0 s: odpowiedź przy wycięciu, własne odpowiedzi, odłożony pomysł, sygnał hooka
subprocess.run([FFMPEG, '-nostdin', '-loglevel', 'error', '-i', str(ZR / 'Film-testowy_v2.mp4'), '-filter_complex',
                '[0:v]trim=0:1,setpts=PTS-STARTPTS[a];[0:v]trim=2,setpts=PTS-STARTPTS[b];[a][b]concat=n=2:v=1[v];'
                '[0:a]atrim=0:1,asetpts=PTS-STARTPTS[x];[0:a]atrim=2,asetpts=PTS-STARTPTS[y];[x][y]concat=n=2:v=0:a=1[w]',
                '-map', '[v]', '-map', '[w]', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac', str(ZR / 'Film-testowy_v3.mp4')],
               check=True, timeout=120)
p.zapisz_notatki(p.notatki() + [
    {'id': 'n-eee555', 'kind': 'cut', 'text': 'cały ten kawałek out', 'src': 1.0, 'len': 1.0, 'author': 'person',
     'created': '2026-12-09 21:00:00', 'done': False, 'clip': c2},
    {'id': 'n-fff666', 'kind': 'fix', 'text': 'jaśniej', 'src': 2.5, 'len': 0, 'author': 'person',
     'created': '2026-12-09 21:01:00', 'done': False, 'clip': c2},
    {'id': 'n-ggg777', 'kind': 'idea', 'text': 'kiedyś animacja', 'src': 3.0, 'len': 0, 'author': 'person',
     'created': '2026-12-09 21:02:00', 'done': False, 'clip': c2}])
HOOK = [sys.executable, '-I', str(R / 'sygnal.py'), '--studio', str(STUDIO)]
h = subprocess.run(HOOK, capture_output=True, text=True, timeout=30)
sprawdz(h.returncode == 0 and '(film-testowy-proba): 3' in h.stdout, f'hook: 3 nowe uwagi ({h.stdout.strip()[:90]})')
kod, out = uruchom('uwagi.py', '--studio', str(STUDIO), 'lista', 'film-testowy-proba', '--bez-kadrow')
sprawdz(kod == 0 and '- w filmie: ujęcie' in out, 'lista: ujęcie w miejscu uwagi')
h = subprocess.run(HOOK, capture_output=True, text=True, timeout=30)
sprawdz(h.returncode == 0 and h.stdout == '', 'hook po liście: cisza')
kod, out = uruchom('uwagi.py', '--studio', str(STUDIO), 'odloz', 'film-testowy-proba', 'n-ggg777', '--powod', 'po akcepcie')
kod2, out2 = uruchom('uwagi.py', '--studio', str(STUDIO), 'zamknij', 'film-testowy-proba', 'n-fff666=rozjaśnione o 10%',
                     '--wszystkie', '--odpowiedz', 'wycięte')
nn = {n['id']: n for n in p.notatki()}
sprawdz(kod == 0 and kod2 == 0 and nn['n-eee555']['odpowiedz'] == 'wycięte' and nn['n-fff666']['odpowiedz'] == 'rozjaśnione o 10%'
        and not nn['n-ggg777']['done'] and nn['n-ggg777']['odlozona'], 'zamknij: własna odpowiedź po „=”, odłożony pomysł zostaje')
kod, out = uruchom('uwagi.py', '--studio', str(STUDIO), 'projekty')
sprawdz('otwarte uwagi:  0 · odłożone: 1' in out, 'projekty: odłożone liczone osobno')
slowa3 = {'slowa': [{'t0': 0.5, 't1': 0.9, 'w': 'whisper', 'p': 1}]}
(ZR / 'v3.slowa.json').write_text(json.dumps(slowa3), encoding='utf-8')
kod, out = uruchom('do_studia.py', str(ZR / 'Film-testowy_v3.mp4'), '--slug', 'film-testowy-proba', '--studio', str(STUDIO),
                   '--slowa', str(ZR / 'v3.slowa.json'), '--sceny', str(os_r))
c3 = p.aktualny_klip()
sprawdz(kod == 0 and c3 not in (c1, c2) and 'odpowiedzi ✓ 2, przeniesione uwagi 1' in out, f'v3 mimo odłożonego pomysłu ({out.strip().splitlines()[-1]})')
v3 = {n.get('odpowiedz_do') or n.get('przeniesiona_z'): n for n in p.notatki() if n['clip'] == c3}
w = v3.get('n-eee555', {})
sprawdz(abs(w.get('src', -9) - 1.0) < 0.2 and w.get('len', 9) == 0 and '(fragment 1,0 s wycięty, tu jest cięcie)' in w.get('text', ''),
        f'✓ przy wyciętym fragmencie: w miejscu cięcia, długość ~0 ({w.get("src")}, {w.get("len")}, {w.get("text")})')
w = v3.get('n-fff666', {})
sprawdz(abs(w.get('src', -9) - 1.5) < 0.2 and w.get('text') == '✓ Do poprawy: jaśniej → rozjaśnione o 10%', f'✓ przesunięte o wycięcie ({w.get("src")})')
w = v3.get('n-ggg777', {})
sprawdz(w.get('author') == 'person' and abs(w.get('src', -9) - 2.0) < 0.2 and w.get('text') == '↪ v2: kiedyś animacja'
        and w.get('odlozona') and w.get('powod') == 'po akcepcie', f'odłożony pomysł przeniesiony ({w.get("src")}, {w.get("text")})')
stare = {n['id']: n for n in p.notatki()}
sprawdz(stare['n-ggg777']['done'] and stare['n-ggg777']['odpowiedz'] == 'przeniesione do v3', 'stary pomysł zamknięty „przeniesione do v3”')
h = subprocess.run(HOOK, capture_output=True, text=True, timeout=30)
sprawdz(h.stdout == '', 'hook: przeniesione i odłożone to nie nowe uwagi')
wv = p.wersja_klipu(c3)
sprawdz(wv.get('sceny', {}).get('sciezki', {}).get('layers') and isinstance(wv.get('ujecia'), list), 'v3: sceny z osi i ujęcia przy wersji')
p.zapisz_notatki(p.notatki() + [{'id': 'n-hhh888', 'kind': 'replace', 'text': 'inne ujęcie', 'src': 2.2, 'len': 0.5,
                                 'author': 'person', 'created': '2026-12-09 22:00:00', 'done': False, 'clip': c3}])
kod, out = uruchom('uwagi.py', '--studio', str(STUDIO), 'lista', 'film-testowy-proba', '--bez-kadrow')
sprawdz('- w filmie: layers: L2 · las.mp4' in out and 'odłożona (po akcepcie)' in out, 'lista v3: scena z osi renderu, odłożona oznaczona')
kod, out = uruchom('uwagi.py', '--studio', str(STUDIO), 'sceny', 'film-testowy-proba', str(os_r))
sprawdz(kod == 0 and 'Sceny: layers 2' in out, 'uwagi.py sceny: oś renderu dla aktualnej wersji')
kod, out = uruchom('do_studia.py', str(ZR / 'Film-testowy_v3.mp4'), '--slug', 'film-testowy-proba', '--studio', str(STUDIO))
sprawdz(kod == 0 and p.wersja_klipu(c3).get('sceny'), 'ponowne wgranie bez --sceny: sceny zostają')
p.zapisz_notatki([n for n in p.notatki() if n['id'] != 'n-hhh888'])

# 7. ta sama nazwa, inna treść = błąd
inny = W / 'inny' / 'Film-testowy_v2.mp4'
inny.parent.mkdir()
shutil.copy(ZR / 'Film-testowy_v1.mp4', inny)
kod, out = uruchom('do_studia.py', str(inny), '--slug', 'film-testowy-proba', '--studio', str(STUDIO))
sprawdz(kod == 1 and 'inny plik o tej nazwie' in out, 'inna treść pod tą samą nazwą: odmowa')

# 8. łatka trymera na kopiach prawdziwych plików 0.1.0
zrodla = {}
# Test never reads the user's default studio or account folders.
# Set BMF_ORIGINALS to a freshly bootstrapped .studio (or its original backup).
# For backend notes.py test also provide BMF_TEST_KIT with tools/common.py.
orig_dir = Path(os.environ['BMF_ORIGINALS']).expanduser() if os.environ.get('BMF_ORIGINALS') else None
kit_dir = Path(os.environ['BMF_TEST_KIT']).expanduser() if os.environ.get('BMF_TEST_KIT') else orig_dir
for rel, suma in L.ORYGINALY.items():
    for kand in ([orig_dir / rel] if orig_dir else []):
        if kand.exists() and L.sha(kand.read_bytes()) == suma:
            zrodla[rel] = kand
            break
if len(zrodla) < len(L.ORYGINALY):
    print('POMINIĘTE: łatka trymera (brak oryginałów studia 0.1.0 na tym komputerze)')
else:
    for rel, z in zrodla.items():
        (KIT / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(z, KIT / rel)
    common = kit_dir / 'tools' / 'common.py' if kit_dir else None
    if common and common.exists():  # notes.py importuje common.py studia
        shutil.copy2(common, KIT / 'tools' / 'common.py')
    kop = W / 'kopie-oryginalow'
    lat = ['lataj_trymer.py', '--studio', str(STUDIO), '--kopie', str(kop)]
    kod, out = uruchom(*lat, '--zastosuj')
    sprawdz(kod == 0 and 'Załatano plików: 3' in out, 'łatka: 3 pliki (node --check w środku)')
    js_t = (KIT / 'trimmer' / 'app.js').read_text(encoding='utf-8')
    sprawdz(js_t.count(L.ZNACZNIK) >= 8 and 'cut: "Usuń"' in js_t and 'function drawRange' in js_t, 'app.js: rodzaje, pasek, I/O')
    sprawdz('"cut", "replace", "transition"' in (KIT / 'tools' / 'notes.py').read_text(), 'notes.py: nowe rodzaje')
    kod, out = uruchom(*lat)
    sprawdz(kod == 0 and out.count('załatany') == 3, 'sprawdź: 3 × załatany')
    kod, out = uruchom(*lat, '--zastosuj')
    sprawdz(kod == 0 and 'Załatano plików: 0' in out, 'druga łatka nic nie zmienia')
    # serwer trymera przyjmuje nowy rodzaj (apply_ops z załatanego notes.py)
    if (KIT / 'tools' / 'common.py').exists():
        r = subprocess.run([str(KIT / '.venv' / 'bin' / 'python'), '-c',
                            'import notes; print(" ".join(notes.new_note(text="x", kind=k)["kind"] for k in ("cut", "replace", "transition")))'],
                           cwd=KIT / 'tools', capture_output=True, text=True)
        sprawdz(r.returncode == 0 and r.stdout.strip() == 'cut replace transition', 'notes.new_note przyjmuje Usuń, Wymień, Przejście')
    else:
        print('POMINIĘTE: notes.new_note (brak common.py studia)')
    sprawdz('e.preventDefault(); // ' + L.ZNACZNIK in js_t, 'N bez litery „n” w polu notatki')
    sprawdz('store.get("trim.lang") || "pl"' in js_t, 'trymer domyślnie po polsku')
    sprawdz('function jumpNote' in js_t and 'jumpNote(e.key === "ArrowLeft" ? -1 : 1)' in js_t and '"⌥← / ⌥→"' in js_t,
            '⌥← / ⌥→: skok między notatkami (z pomocą)')
    (KIT / 'trimmer' / 'app.js').write_text(js_t.replace('cut: "Usuń"', 'cut: "Usun"'), encoding='utf-8')
    kod, out = uruchom(*lat)
    sprawdz('starsza łatka' in out, 'starsza wersja naszej łatki rozpoznana')
    kod, out = uruchom(*lat, '--zastosuj')
    sprawdz(kod == 0 and (KIT / 'trimmer' / 'app.js').read_text(encoding='utf-8') == js_t, 'starsza łatka podmieniona na aktualną')
    (KIT / 'trimmer' / 'app.js').write_text(js_t + '\n// obca zmiana\n', encoding='utf-8')
    kod, out = uruchom(*lat, '--zastosuj')
    sprawdz(kod == 0 and 'Załatano plików: 1' in out, 'nasza łatka z dopiskiem obcym: nakładana od nowa na oryginał')
    (KIT / 'trimmer' / 'app.js').write_text('// zupełnie inny plik\n', encoding='utf-8')
    kod, out = uruchom(*lat, '--zastosuj')
    sprawdz(kod == 1 and 'nieznana wersja' in out, 'obcy app.js (bez naszego znacznika): odmowa łatki')
    (KIT / 'trimmer' / 'app.js').write_text(js_t, encoding='utf-8')
    kod, out = uruchom(*lat, '--cofnij')
    sprawdz(kod == 0 and all(L.sha((KIT / rel).read_bytes()) == s for rel, s in L.ORYGINALY.items()),
            'cofnij: oryginały co do bajtu')

print(f'\n{"BŁĘDY: " + str(len(bledy)) if bledy else "Wszystko OK"}')
sys.exit(1 if bledy else 0)
