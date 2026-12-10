"""Izolowane testy kontraktu launcherów/instalatora; bez sieci, danych konta i prywatnych studiów."""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import socket
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import runtime as R
import install as I


class RuntimeContract(unittest.TestCase):
    def test_child_does_not_inherit_api_or_telemetry(self):
        injected = {
            'PATH': '/usr/bin:/bin',
            'GEMINI_API_KEY': 'not-a-real-secret',
            'OPENAI_API_KEY': 'not-a-real-secret',
            'OTEL_EXPORTER_OTLP_ENDPOINT': 'https://invalid.local',
            'ARC_DATA_DIR': '/wrong/data',
            'PYTHONPATH': '/untrusted/modules',
            'NODE_OPTIONS': '--require /untrusted/code.js',
            'DYLD_INSERT_LIBRARIES': '/untrusted/lib.dylib',
            'BUSINESS_AUTH_TOKEN': 'not-a-real-secret',
            'GITHUB_TOKEN': 'not-a-real-secret',
            'GH_TOKEN': 'not-a-real-secret',
            'HF_TOKEN': 'not-a-real-secret',
            'NPM_TOKEN': 'not-a-real-secret',
        }
        with mock.patch.dict(os.environ, injected, clear=True):
            result = R.clean_env()
        for name in set(injected) - {'PATH'}:
            self.assertNotIn(name, result)
        self.assertEqual(result['HF_HUB_OFFLINE'], '1')
        self.assertEqual(result['TRANSFORMERS_OFFLINE'], '1')
        self.assertTrue(result['PATH'].endswith('/usr/bin:/bin'))

    def test_launch_passes_data_with_spaces_as_one_argument(self):
        cfg = {'version': R.VERSION, 'studio': '/tmp/My Studio', 'data': '/tmp/App Data'}
        with mock.patch.object(R, 'config', return_value=cfg), \
             mock.patch.object(R, 'checked_app', return_value=Path('/tmp/repo with spaces/studio.js')), \
             mock.patch.object(R, 'command', return_value='/tmp/Node Runtime/node'), \
             mock.patch.object(R.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0)) as run:
            self.assertEqual(R.launch_studio(['--no-open']), 0)
        self.assertEqual(run.call_args.args[0], [
            '/tmp/Node Runtime/node', '/tmp/repo with spaces/studio.js',
            '--data', '/tmp/App Data', '--no-open'])
        self.assertNotIn('shell', run.call_args.kwargs)

    def test_launcher_will_not_switch_to_another_data_profile(self):
        for override in (['--data', '/tmp/other'], ['--data=/tmp/other']):
            with self.subTest(override=override), \
                 mock.patch.object(R, 'config', return_value={'data': '/tmp/original'}), \
                 mock.patch.object(R, 'checked_app', return_value=Path('/tmp/app.js')), \
                 mock.patch.object(R.subprocess, 'run') as run:
                with self.assertRaises(RuntimeError):
                    R.launch_studio(override)
                run.assert_not_called()

    def test_review_uses_installed_studio_and_keeps_paths_literal(self):
        cfg = {'version': R.VERSION, 'studio': '/tmp/My Studio', 'data': '/tmp/App Data'}
        argv = ['do-studia', '/tmp/My Film_v01.mp4', '--tytul', 'Mój Film']
        with mock.patch.object(R, 'config', return_value=cfg), \
             mock.patch.object(R.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0)) as run:
            self.assertEqual(R.review(argv), 0)
        called = run.call_args
        self.assertIn('/tmp/My Film_v01.mp4', called.args[0])
        self.assertIn('Mój Film', called.args[0])
        self.assertIn('--bez-transkrypcji', called.args[0])
        self.assertEqual(called.kwargs['env']['STUDIO_BMF'], '/tmp/My Studio')
        # The launcher must not edit the caller's original argument list.
        self.assertEqual(argv, ['do-studia', '/tmp/My Film_v01.mp4', '--tytul', 'Mój Film'])

    def test_supplied_words_do_not_silently_disappear(self):
        with mock.patch.object(R, 'config', return_value={'studio': '/tmp/My Studio'}), \
             mock.patch.object(R.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0)) as run:
            R.review(['do-studia', '/tmp/a.mp4', '--slowa=/tmp/Words File.json'])
        self.assertIn('--slowa=/tmp/Words File.json', run.call_args.args[0])
        self.assertNotIn('--bez-transkrypcji', run.call_args.args[0])

    def test_review_will_not_target_unconfigured_studio(self):
        for override in (['--studio', '/tmp/other'], ['--studio=/tmp/other']):
            with self.subTest(override=override), \
                 mock.patch.object(R, 'config', return_value={'studio': '/tmp/owned'}), \
                 mock.patch.object(R.subprocess, 'run') as run:
                with self.assertRaises(RuntimeError):
                    R.review(['uwagi', *override, 'projekty'])
                run.assert_not_called()

    def test_expanded_preview_uses_patched_kit_without_losing_spaces(self):
        cfg = {'studio': '/tmp/My Studio', 'data': '/tmp/App Data'}
        with mock.patch.object(R, 'config', return_value=cfg), \
             mock.patch.object(R, 'require_patch') as require, \
             mock.patch.object(R.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0)) as run:
            self.assertEqual(R.review(['podglad', 'moj-film', '--no-open']), 0)
        require.assert_called_once_with(Path('/tmp/My Studio'))
        self.assertEqual(run.call_args.args[0][-5:], ['tools/trim.py', 'moj-film', '--no-open', '--port', '0'])
        self.assertEqual(run.call_args.kwargs['cwd'], Path('/tmp/My Studio/.studio'))

    def test_preview_stops_before_server_for_unknown_or_missing_patch(self):
        with tempfile.TemporaryDirectory(prefix='bmf-preview-contract-') as name:
            cfg = {'studio': name, 'data': str(Path(name) / 'data')}
            with mock.patch.object(R, 'config', return_value=cfg), \
                 mock.patch.object(R.subprocess, 'run') as run:
                with self.assertRaises(RuntimeError):
                    R.review(['podglad', 'moj-film', '--no-open'])
            run.assert_not_called()

    def test_wrong_version_app_is_rejected_before_launch(self):
        with tempfile.TemporaryDirectory(prefix='bmf-contract-') as name:
            app = Path(name) / 'App With Spaces'
            app.mkdir()
            (app / 'package.json').write_text(json.dumps({
                'name': '@businessmodelfirst/studio', 'version': '99.0.0'}), encoding='utf-8')
            with mock.patch.object(R, 'APP', app):
                with self.assertRaises(RuntimeError):
                    R.checked_app()

    def test_config_version_mismatch_is_rejected(self):
        with tempfile.TemporaryDirectory(prefix='bmf-contract-') as name:
            file = Path(name) / 'config.json'
            file.write_text('{"version": "99.0.0"}', encoding='utf-8')
            with mock.patch.object(R, 'CONFIG', file):
                with self.assertRaises(RuntimeError):
                    R.config()


class InstallerContract(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='bmf-installer-contract-')
        self.base = Path(self.temp.name).resolve()
        self.repo = self.base / 'Repository With Spaces'
        self.repo.mkdir()
        self.studio = self.base / 'Studio With Spaces'
        self.data = self.base / 'Application Data With Spaces'
        self.patches = [mock.patch.object(I, 'ROOT', self.repo),
                        mock.patch.object(I, 'CONFIG', self.repo / '.local' / 'config.json')]
        for patch in self.patches:
            patch.start()
        self.addCleanup(self.temp.cleanup)
        for patch in reversed(self.patches):
            self.addCleanup(patch.stop)

    def markers(self):
        marker = {'schema': 1, 'version': I.VERSION,
                  'studio': str(self.studio), 'data': str(self.data)}
        I.write(self.studio / '.studio' / I.MARKER, marker)
        I.write(self.data / I.MARKER, marker)
        return marker

    def test_existing_unowned_studio_is_rejected_without_writes(self):
        self.studio.mkdir()
        file = self.studio / 'Private work.txt'
        file.write_text('leave me alone', encoding='utf-8')
        with mock.patch.object(I, 'prerequisites', return_value={}), \
             mock.patch.object(I, 'run') as run:
            self.assertEqual(I.main(['--studio', str(self.studio), '--data', str(self.data)]), 1)
        run.assert_not_called()
        self.assertEqual(file.read_text(encoding='utf-8'), 'leave me alone')
        self.assertFalse(self.data.exists())
        self.assertFalse((self.studio / '.studio').exists())

    def test_existing_unowned_app_profile_is_rejected(self):
        self.data.mkdir()
        file = self.data / 'profile.json'
        file.write_text('{"do": "not copy"}', encoding='utf-8')
        with self.assertRaises(RuntimeError):
            I.validate_target(self.studio, self.data)
        self.assertEqual(list(self.data.iterdir()), [file])
        self.assertFalse(self.studio.exists())

    def test_owned_studio_with_spaces_is_accepted(self):
        self.markers()
        I.validate_target(self.studio, self.data)

    def test_marker_for_a_different_pair_is_rejected(self):
        marker = self.markers()
        marker['studio'] = str(self.base / 'Another Studio')
        I.write(self.data / I.MARKER, marker)
        with self.assertRaises(RuntimeError):
            I.validate_target(self.studio, self.data)

    def test_unknown_marker_version_is_rejected(self):
        marker = self.markers()
        marker['version'] = '99.0.0'
        I.write(self.studio / '.studio' / I.MARKER, marker)
        with self.assertRaises(RuntimeError):
            I.validate_target(self.studio, self.data)

    def test_nested_or_repository_data_paths_are_rejected(self):
        bad_pairs = [(self.studio, self.studio),
                     (self.studio, self.studio / 'data'),
                     (self.data / 'studio', self.data),
                     (self.repo / 'studio', self.data),
                     (self.studio, self.repo / 'data'),
                     (self.base, self.data)]
        for studio, data in bad_pairs:
            with self.subTest(studio=studio, data=data), self.assertRaises(RuntimeError):
                I.validate_target(studio, data)

    def test_legacy_production_studio_and_profile_are_rejected(self):
        with mock.patch.object(I.Path, 'home', return_value=self.base):
            old_studio = self.base / 'Movies' / 'BMF Studio'
            old_data = self.base / 'Library' / 'Application Support' / 'com.businessmodelfirst.creatorstudio'
            with self.assertRaises(RuntimeError):
                I.validate_target(old_studio, self.data)
            with self.assertRaises(RuntimeError):
                I.validate_target(self.studio, old_data)

    def test_icloud_symlink_alias_is_detected(self):
        with mock.patch.object(I.Path, 'home', return_value=self.base):
            docs = self.base / 'Documents'
            docs.mkdir()
            alias = self.base / 'alias'
            alias.symlink_to(docs, target_is_directory=True)
            self.assertTrue(I.cloud_path(alias / 'studio'))
            with self.assertRaises(RuntimeError):
                I.validate_target(alias / 'studio', self.data)

    def test_atomic_config_roundtrip_preserves_literal_unicode_paths(self):
        path = self.repo / '.local' / 'config.json'
        config = {'version': I.VERSION, 'studio': str(self.base / 'Zażółć Studio'),
                  'data': str(self.data)}
        I.write(path, config)
        self.assertEqual(I.read(path), config)
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertFalse(path.with_suffix('.json.tmp').exists())

    def test_failed_atomic_replace_keeps_previous_valid_configuration(self):
        path = self.repo / '.local' / 'config.json'
        before = {'version': I.VERSION, 'studio': 'Previous Studio'}
        I.write(path, before)
        with mock.patch.object(Path, 'replace', side_effect=OSError('simulated disk error')):
            with self.assertRaises(OSError):
                I.write(path, {'version': I.VERSION, 'studio': 'New Studio'})
        self.assertEqual(I.read(path), before)

    def test_listen_configuration_blocks_both_install_and_launch(self):
        self.markers()
        listen = self.data / 'listen.json'
        listen.write_text('{"host": "0.0.0.0"}', encoding='utf-8')
        with self.assertRaises(RuntimeError):
            I.validate_target(self.studio, self.data)
        with mock.patch.object(R, 'config', return_value={'data': str(self.data)}), \
             mock.patch.object(R, 'checked_app', return_value=Path('/tmp/app.js')), \
             mock.patch.object(R.subprocess, 'run') as run:
            with self.assertRaises(RuntimeError):
                R.launch_studio(['--no-open'])
        run.assert_not_called()
        self.assertTrue(listen.exists())

    def test_bootstrap_refuses_live_profile_before_spawning_or_pairing(self):
        self.data.mkdir()
        with socket.socket() as server:
            server.bind(('127.0.0.1', 0))
            server.listen(1)
            port = server.getsockname()[1]
            I.write(self.data / 'port.json', {'actualPort': port})
            with mock.patch.object(I.subprocess, 'Popen') as popen, \
                 mock.patch.object(I, 'api') as api:
                with self.assertRaises(RuntimeError):
                    I.bootstrap(self.studio, self.data, '/not-invoked/node')
            popen.assert_not_called()
            api.assert_not_called()

    def test_failed_venv_is_preserved_and_builder_uses_symlinks(self):
        env = self.repo / '.venv'
        python = env / 'bin' / 'python'
        python.parent.mkdir(parents=True)
        python.write_text('#!/bin/sh\nexit 1\n', encoding='utf-8')
        python.chmod(0o755)
        with mock.patch.object(I, 'VENV', env), \
             mock.patch.object(I.venv, 'EnvBuilder') as builder, \
             mock.patch.object(I, 'run') as run:
            I.setup_venv()
        backups = list((self.repo / '.local').glob('venv-niesprawny-*'))
        self.assertEqual(len(backups), 1)
        self.assertEqual((backups[0] / 'bin' / 'python').read_text(encoding='utf-8'), '#!/bin/sh\nexit 1\n')
        self.assertFalse(env.exists())  # fake builder did not create an environment
        builder.assert_called_once_with(with_pip=True, symlinks=True)
        builder.return_value.create.assert_called_once_with(env)
        self.assertEqual(run.call_args.args[0][:3], [str(python), '-m', 'pip'])

    def test_check_does_not_report_success_for_unpatched_or_unknown_files(self):
        platform_pkg = self.repo / 'app' / 'node_modules' / '@businessmodelfirst' / 'studio-darwin-arm64'
        I.write(platform_pkg / 'package.json', {'version': I.VERSION})
        for name in I.TOOLS:
            file = self.studio / '.studio' / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text('{}' if name == 'studio.json' else 'unknown content', encoding='utf-8')
        patch_dir = self.repo / 'narzedzia' / 'recenzja'
        patch_dir.mkdir(parents=True)
        for source in (ROOT / 'narzedzia' / 'recenzja').glob('*.py'):
            shutil.copy2(source, patch_dir / source.name)
        # CLI --sprawdz itself returns zero even for an unknown hash. The
        # installer must examine actual patch state rather than that exit code.
        with mock.patch.object(I, 'checked_app'), mock.patch.object(I, 'run'):
            with self.assertRaises(RuntimeError):
                I.check(self.studio, self.data, {'arch': 'arm64'})

    def test_unknown_trimmer_hash_is_rejected_without_backup_or_mutation(self):
        kit = self.studio / '.studio'
        kit.mkdir(parents=True)
        (kit / 'studio.json').write_text('{}', encoding='utf-8')
        files = ['trimmer/app.js', 'trimmer/app.css', 'tools/notes.py']
        for name in files:
            path = kit / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('unknown upstream content', encoding='utf-8')
        backup = self.base / 'Backups'
        result = subprocess.run([
            sys.executable, str(ROOT / 'narzedzia' / 'recenzja' / 'lataj_trymer.py'),
            '--studio', str(self.studio), '--kopie', str(backup), '--zastosuj'],
            env=R.clean_env(), capture_output=True, text=True, timeout=15)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('nieznana wersja', result.stderr)
        self.assertFalse(backup.exists())
        for name in files:
            self.assertEqual((kit / name).read_text(encoding='utf-8'), 'unknown upstream content')

    def test_unrelated_existing_python_environment_is_not_replaced(self):
        venv = self.base / 'Other Python Environment'
        venv.mkdir()
        kit = self.studio / '.studio'
        kit.mkdir(parents=True)
        link = kit / '.venv'
        link.symlink_to(venv, target_is_directory=True)
        with mock.patch.object(I, 'VENV', self.repo / '.venv'):
            with self.assertRaises(RuntimeError):
                I.link_venv(self.studio)
        self.assertEqual(link.resolve(), venv.resolve())


if __name__ == '__main__':
    unittest.main()
