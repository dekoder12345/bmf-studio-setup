#!/usr/bin/env python3
"""Czysta instalacja i obieg uwag na sztucznym filmie, w osobnej kopii repo.

Nie używa konfiguracji ani studia z bieżącej instalacji. --keep zachowuje
tymczasowy katalog do diagnozy. Test pobiera przypięte zależności npm/PyPI.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from runtime import clean_env, command  # noqa: E402


def run(args: list[str], cwd: Path, env: dict, timeout: int = 300) -> str:
    result = subprocess.run([str(a) for a in args], cwd=cwd, env=env,
                            capture_output=True, text=True, timeout=timeout)
    if result.returncode:
        raise RuntimeError(f'Nie powiodło się: {Path(args[0]).name} (exit {result.returncode})\n'
                           + (result.stdout + result.stderr)[-6000:])
    return result.stdout


def request(base: str, route: str, body=None):
    raw = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(base + route, data=raw,
                                 headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=10) as response:
        return json.load(response)


def stop(proc):
    if proc is None or proc.poll() is not None:
        return
    os.killpg(proc.pid, signal.SIGTERM)
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        proc.wait(timeout=5)


def exercise(folder: Path) -> dict:
    repo = folder / 'Paczka ze spacjami'
    repo.mkdir()
    # Jawna lista: ani lokalna konfiguracja, ani git, ani zainstalowana app nie wędrują do kopii.
    for name in ('app', 'bin', 'scripts', 'templates', 'narzedzia', 'tests'):
        shutil.copytree(ROOT / name, repo / name,
                        ignore=shutil.ignore_patterns('node_modules', '__pycache__', '*.pyc'))
    for name in ('install.sh', 'requirements.txt', 'README.md', 'CLAUDE.md', 'AGENTS.md',
                 'POCHODZENIE.md', 'provenance-review.json', '.gitignore'):
        shutil.copy2(ROOT / name, repo / name)
    studio = folder / 'Studio próbne ze spacjami'
    data = folder / 'Dane aplikacji'
    env = clean_env()
    env['PYTHONUNBUFFERED'] = '1'
    ffmpeg = command('ffmpeg')
    print('1/6 Czysta instalacja i powtórzenie instalatora', flush=True)
    install = [str(repo / 'install.sh'), '--studio', str(studio), '--data', str(data)]
    run(install, repo, env, 600)
    run(install, repo, env, 180)
    run([str(repo / 'install.sh'), '--check'], repo, env)
    py = str(repo / '.venv' / 'bin' / 'python')
    review = str(repo / 'bin' / 'recenzja')
    env['BMF_TEST_KIT'] = str(studio / '.studio')
    env['BMF_ORIGINALS'] = str(studio / '.studio' / 'bmf-backups' / '0.1.0')
    print('2/6 Testy narzędzi recenzji i instalatora', flush=True)
    run([py, 'tests/test_recenzja.py'], repo, env)
    if (repo / 'tests' / 'test_installer.py').exists():
        run([py, '-m', 'unittest', 'discover', '-s', 'tests', '-p', 'test_installer.py'], repo, env)
    print('3/6 Import sztucznego filmu', flush=True)
    v1, v2 = folder / 'demo_v01.mp4', folder / 'demo_v02.mp4'
    run([ffmpeg, '-hide_banner', '-loglevel', 'error', '-f', 'lavfi', '-i',
         'testsrc2=size=480x270:rate=30:duration=6', '-f', 'lavfi', '-i',
         'sine=frequency=330:sample_rate=48000:duration=6', '-c:v', 'libx264',
         '-preset', 'ultrafast', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-y', str(v1)], repo, env)
    r1 = folder / 'import-v01.json'
    run([review, 'do-studia', str(v1), '--tytul', 'Próba przenośna', '--bez-transkrypcji',
         '--raport', str(r1)], repo, env)
    report = json.loads(r1.read_text())
    assert report['ok'], report
    slug, cid = report['projekt'], report['klip']
    print('4/6 Załatany trymer HTTP, komentarz i strumień wideo', flush=True)
    log = folder / 'trymer.log'
    proc = None
    try:
        with log.open('w') as stream:
            proc = subprocess.Popen([review, 'podglad', slug, '--port', '0', '--no-open'],
                                    cwd=repo, env=env, stdout=stream, stderr=subprocess.STDOUT,
                                    start_new_session=True)
        deadline = time.monotonic() + 30
        base = None
        while time.monotonic() < deadline:
            content = log.read_text()
            match = re.search(r'http://127\.0\.0\.1:\d+/', content)
            if match:
                base = match.group(0).rstrip('/')
                break
            if proc.poll() is not None:
                raise RuntimeError('Trymer zakończył się przed startem: ' + content[-2000:])
            time.sleep(.2)
        assert base, 'Nie otrzymano lokalnego URL trymera'
        with urllib.request.urlopen(base + '/app.js', timeout=10) as response:
            app = response.read().decode()
        assert '[łata Video Edycja]' in app, 'Serwer nie podał załatanego JS'
        project = request(base, '/api/project')
        assert project['slug'] == slug and project['clips'][0]['id'] == cid
        notes = request(base, '/api/notes', {'ops': [{'op': 'add', 'note': {
            'text': 'Skróć przerwę', 'clip': cid, 'src': 1.5, 'len': .5, 'kind': 'cut'}}]})
        note = next(n for n in notes['notes'] if n['text'] == 'Skróć przerwę')
        assert note['kind'] == 'cut' and note['author'] == 'person' and note['len'] == .5
        assert request(base, '/api/notes')['notes'][0]['id'] == note['id']
        req = urllib.request.Request(base + '/proxy/' + cid + '.mp4', headers={'Range': 'bytes=0-31'})
        with urllib.request.urlopen(req, timeout=10) as response:
            assert response.status == 206 and len(response.read()) == 32
    finally:
        stop(proc)
    print('5/6 Odczyt uwagi i odpowiedź Claude', flush=True)
    note_json = folder / 'uwagi.json'
    run([review, 'uwagi', 'lista', slug, '-o', str(folder / 'uwagi.md'), '--json', str(note_json)], repo, env)
    assert 'Skróć przerwę' in (folder / 'uwagi.md').read_text()
    assert list(folder.glob('uwagi-kadry/*')), 'Brak kadru uwagi'
    run([review, 'uwagi', 'zamknij', slug, note['id'] + '=Skrócono fragment'], repo, env)
    print('6/6 Nowa wersja, historia i odpowiedź ✓ na osi', flush=True)
    run([ffmpeg, '-hide_banner', '-loglevel', 'error', '-i', str(v1),
         '-vf', 'select=not(between(t\,2\,3)),setpts=N/30/TB',
         '-af', 'aselect=not(between(t\,2\,3)),asetpts=N/SR/TB',
         '-c:v', 'libx264', '-preset', 'ultrafast', '-c:a', 'aac', '-y', str(v2)], repo, env)
    r2 = folder / 'import-v02.json'
    run([review, 'do-studia', str(v2), '--tytul', 'Próba przenośna', '--bez-transkrypcji',
         '--raport', str(r2)], repo, env)
    assert json.loads(r2.read_text())['ok']
    markers = list((studio / 'Projekty').glob('*/.studio/recenzja.json'))
    assert len(markers) == 1
    marker = json.loads(markers[0].read_text())
    assert len(marker['wersje']) == 2
    notes_file = markers[0].parent / 'notes.json'
    saved = json.loads(notes_file.read_text())['notes']
    assert any('✓' in n['text'] and 'Skrócono fragment' in n['text'] for n in saved)
    assert list((markers[0].parent / 'work' / 'trim').glob('edl-*.json')), 'Brak historii EDL'
    run([str(repo / 'install.sh'), '--check'], repo, env)
    return {'ok': True, 'stages': 6, 'synthetic_video': True, 'install_twice': True,
            'patched_http': True, 'person_note_saved': True, 'proxy_range': True,
            'review_report_and_frame': True, 'version_history': True, 'reply_transferred': True}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--keep', action='store_true', help='zostaw własny katalog testowy do diagnozy')
    args = ap.parse_args()
    folder = Path(tempfile.mkdtemp(prefix='bmf-smoke-'))
    try:
        report = exercise(folder)
        (folder / 'wynik.json').write_text(json.dumps(report, indent=2) + '\n')
        print(json.dumps(report, ensure_ascii=False))
        return 0
    except (Exception, KeyboardInterrupt) as exc:
        print(f'FAIL: {exc}', file=sys.stderr)
        return 1
    finally:
        if args.keep:
            print('Katalog testu: ' + str(folder))
        else:
            shutil.rmtree(folder)


if __name__ == '__main__':
    raise SystemExit(main())
