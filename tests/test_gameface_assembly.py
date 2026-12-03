# -*- coding: utf-8 -*-
"""Gameface source assembly: completeness, deterministic order and output equivalence (Python 2.7 and 3)."""
import hashlib
import io
import os
import shutil
import sys
import tempfile
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
GAMEFACE = os.path.join(ROOT, 'src', 'gameface')
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import build_wotmod  # noqa: E402

JS = build_wotmod.GAMEFACE_ARCHIVE + 'hangar.js'
CSS = build_wotmod.GAMEFACE_ARCHIVE + 'widget.css'

# Phase 14B equivalence pin: the assembled files are byte-identical to the Phase 14A sources (commit ace26dc, LF text).
# A later phase that changes the Gameface output on purpose must update these two values and say so in its report.
PIN = {
    JS: ('a6ceae45c4f0b12e6c19e30edd4b756090c87542971f40c300e8cd7600ba368f', 65261),
    CSS: ('fe1c20fcc6f5968728d558fcbca47c3923b5951e6fd09348ddfdb9020c8ba063', 17313),
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


class InventoryTests(unittest.TestCase):
    def test_inventory_is_complete_and_has_no_duplicates(self):
        self.assertEqual(build_wotmod.gameface_inventory_problems(), [])

    def test_every_source_fragment_is_listed_and_every_listed_fragment_exists_and_is_not_empty(self):
        listed = set()
        for rel in (JS, CSS):
            for name in build_wotmod.GAMEFACE_ASSEMBLY[rel]:
                listed.add(name)
                path = os.path.join(GAMEFACE, *name.split('/'))
                self.assertTrue(os.path.isfile(path), name)
                self.assertGreater(os.path.getsize(path), 0, name)
        on_disk = set()
        for folder, _dirs, files in os.walk(GAMEFACE):
            for name in files:
                if name.endswith(('.js', '.css')):
                    on_disk.add(os.path.relpath(os.path.join(folder, name), GAMEFACE).replace(os.sep, '/'))
        self.assertEqual(listed, on_disk)

    def test_runtime_outputs_are_not_kept_as_generated_source_files(self):
        self.assertFalse(os.path.exists(os.path.join(GAMEFACE, 'widget.css')))
        self.assertTrue(os.path.isfile(os.path.join(GAMEFACE, 'driftkings.sessionstats.json')))
        self.assertEqual(sorted(build_wotmod.GUI_SOURCES.values()), ['driftkings.sessionstats.json'])

    def test_fragment_folders_are_the_documented_ones(self):
        folders = sorted(set(name.split('/')[0] for rel in (JS, CSS) for name in build_wotmod.GAMEFACE_ASSEMBLY[rel]
                             if '/' in name))
        self.assertEqual(folders, ['components', 'core', 'styles', 'views'])
        self.assertEqual(build_wotmod.GAMEFACE_ASSEMBLY[JS][-1], 'hangar.js', 'the native plugin entry comes last')

    def test_a_missing_or_unlisted_fragment_is_reported(self):
        temp = tempfile.mkdtemp(prefix='dss-gf-')
        self.addCleanup(shutil.rmtree, temp)
        copy = os.path.join(temp, 'gameface')
        shutil.copytree(GAMEFACE, copy)
        os.remove(os.path.join(copy, 'core', 'format.js'))
        with io.open(os.path.join(copy, 'core', 'extra.js'), 'w', encoding='utf-8') as stream:
            stream.write(u'var extra = 1;\n')
        problems = build_wotmod.gameface_inventory_problems(copy)
        self.assertIn('missing fragment: core/format.js', problems)
        self.assertIn('fragment not in the inventory: core/extra.js', problems)
        with self.assertRaises(SystemExit):
            build_wotmod.assemble_gameface(JS, copy)


class OrderTests(unittest.TestCase):
    def test_mount_opens_in_the_shell_and_closes_in_the_lifecycle_fragment(self):
        names = build_wotmod.GAMEFACE_ASSEMBLY[JS]
        text = {}
        for name in names:
            with io.open(os.path.join(GAMEFACE, *name.split('/')), encoding='utf-8') as stream:
                text[name] = stream.read()
        self.assertEqual([name for name in names if 'function mount(' in text[name]], ['core/shell.js'])
        self.assertEqual([name for name in names if 'export default' in text[name]], ['hangar.js'])
        inner = names[names.index('core/shell.js'):names.index('core/lifecycle.js') + 1]
        self.assertGreater(len(inner), 10, 'mount() state is shared by the fragments between the shell and the lifecycle')
        self.assertTrue(text['core/lifecycle.js'].rstrip().endswith('}'))

    def test_assembled_markers_keep_the_runtime_order(self):
        script = build_wotmod.assemble_gameface(JS).decode('utf-8')
        markers = ['/* SessionStats Hangar widget', 'var runtimeURL', 'function measure(', 'function formatNumber(',
                   'function parse(', 'function loadAsset(', 'function mount(window, source)', 'var stopped = false',
                   'function reportVisibility(', 'function render(', 'function sendRequest(', 'function inspect(',
                   'var VEHICLE_COLUMNS', 'function overviewBody(', 'function pager(', 'function vehiclesBody(',
                   'function historyBody(', 'var FINANCE_VEHICLE_COLUMNS', 'function buildContent(',
                   'function dispose(', 'return dispose;', 'function Empty()', 'export default {']
        positions = [script.index(marker) for marker in markers]
        self.assertEqual(positions, sorted(positions))
        self.assertEqual(script.count('export default'), 1)
        self.assertEqual(script.count('function mount('), 1)
        self.assertTrue(script.endswith('};\n'))

    def test_css_cascade_order_is_preserved(self):
        css = build_wotmod.assemble_gameface(CSS).decode('utf-8')
        markers = ['@font-face', '.dss-widget {', '.dss-panel {', '.dss-content {', '.dss-head {', '.dss-area {',
                   '.dss-row {', '.dss-stat {', '.dss-pagerbar {', '\n.dss-footer {', '.dss-stat-net-up']
        positions = [css.index(marker) for marker in markers]
        self.assertEqual(positions, sorted(positions))
        self.assertEqual(css.count('{'), css.count('}'))


class DeterminismTests(unittest.TestCase):
    def test_assembly_is_repeatable(self):
        for rel in (JS, CSS):
            self.assertEqual(build_wotmod.assemble_gameface(rel), build_wotmod.assemble_gameface(rel))

    def test_assembled_text_does_not_depend_on_the_checkout_line_endings(self):
        temp = tempfile.mkdtemp(prefix='dss-gf-')
        self.addCleanup(shutil.rmtree, temp)
        copy = os.path.join(temp, 'gameface')
        shutil.copytree(GAMEFACE, copy)
        for folder, _dirs, files in os.walk(copy):
            for name in files:
                if name.endswith(('.js', '.css')):
                    path = os.path.join(folder, name)
                    with open(path, 'rb') as stream:
                        data = stream.read().replace(b'\r\n', b'\n').replace(b'\n', b'\r\n')
                    with open(path, 'wb') as stream:
                        stream.write(data)
        for rel in (JS, CSS):
            crlf = build_wotmod.assemble_gameface(rel, copy)
            self.assertNotIn(b'\r', crlf)
            self.assertEqual(crlf, build_wotmod.assemble_gameface(rel))

    def test_a_byte_order_mark_is_refused(self):
        temp = tempfile.mkdtemp(prefix='dss-gf-')
        self.addCleanup(shutil.rmtree, temp)
        copy = os.path.join(temp, 'gameface')
        shutil.copytree(GAMEFACE, copy)
        path = os.path.join(copy, 'core', 'constants.js')
        with open(path, 'rb') as stream:
            data = stream.read()
        with open(path, 'wb') as stream:
            stream.write(b'\xef\xbb\xbf' + data)
        with self.assertRaises(SystemExit):
            build_wotmod.assemble_gameface(JS, copy)


class EquivalenceTests(unittest.TestCase):
    def test_assembled_files_equal_the_phase_14a_baseline_bytes(self):
        for rel, (digest, size) in PIN.items():
            data = build_wotmod.assemble_gameface(rel)
            self.assertEqual(len(data), size, rel)
            self.assertEqual(sha(data), digest, rel)

    def test_runtime_resource_paths_and_the_descriptor_are_unchanged(self):
        script = build_wotmod.assemble_gameface(JS)
        self.assertIn(b"'coui://gui/gameface/mods/driftkings_sessionstats/widget.css'", script)
        self.assertIn(b"'coui://gui/gameface/mods/dgi/dgi_runtime.js'", script)
        self.assertEqual(build_wotmod.GUI_ASSETS, (JS, CSS, 'gui/gen_resources/driftkings.sessionstats.json'))
        with open(build_wotmod.source_path('gui/gen_resources/driftkings.sessionstats.json'), 'rb') as stream:
            self.assertIn(b'R.mods.driftkings_sessionstats.hangar', stream.read())

    def test_the_package_uses_the_assembled_bytes(self):
        for rel in (JS, CSS):
            self.assertEqual(build_wotmod.gui_asset_bytes(rel), build_wotmod.assemble_gameface(rel))

    @unittest.skipUnless(sys.version_info[:2] == (2, 7), 'the package build needs the Python 2.7 runtime')
    def test_a_throwaway_build_packages_exactly_the_assembled_files(self):
        # Built into a temporary directory and deleted: a test fixture, not a candidate.
        temp = tempfile.mkdtemp(prefix='dss-build-')
        self.addCleanup(shutil.rmtree, temp)
        build_wotmod.build('0.1.0-alpha.99', temp)
        with zipfile.ZipFile(os.path.join(temp, build_wotmod.PACKAGE_NAME)) as archive:
            for rel in (JS, CSS):
                self.assertEqual(archive.read('res/' + rel), build_wotmod.assemble_gameface(rel))


if __name__ == '__main__':
    unittest.main()
