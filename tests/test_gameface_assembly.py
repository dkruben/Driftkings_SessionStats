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

# Phase 15C.7 deliberately changed the assembled Finance presentation (b6dc6112..., 89123 bytes and 3f437d4a..., 40346 bytes).
# Phase 15C.8 deliberately changes the assembled output again: the adaptive panel geometry (layout.js, placement.js, constants),
# weighted column widths and the roomy text steps (styles/adaptive.css). The two values below are the intentional new pins.
# Phase 16H.2/16H.3 deliberately remove the Gameface-unsupported display:inline-block, max-width:none and dashed border values (16H.3 also adds align-self to .dss-chip; 16H.5 drops the DSSWarhelios @font-face and base.css for the native Warhelios family) (previous pins,
# the alpha.12-ui.2 candidate: 9eff366f..., 96902 bytes and e56a0b57..., 46276 bytes).
# Phase 17.1 deliberately changes the assembled output (ring label box and readable colour, History date/time and Finance value/coverage flex columns,
# portrait scale). Reviewed diff against the alpha.12-ui.3 candidate (previous pins b55b4b38..., 96895 bytes and 638d75b3..., 45748 bytes).
PIN = {
    JS: ('b705beb072a4b8f3429cacf0a96026d6212e068ca6e0f06d76ad904fc4da6a8a', 101393),
    CSS: ('0e1127be7b2f6459b12fc643a72d4d1bcb2b771e83db908d4069ce4f3c908b4f', 46693),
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
        markers = ['/* SessionStats Hangar widget', 'var runtimeURL', 'function carouselState(', 'function panelGeometry(', 'function measure(', 'function formatNumber(',
                   'function parse(', 'function loadAsset(', 'function mount(window, source)', 'var stopped = false',
                   'function reportVisibility(', 'function render(', 'function icon(', 'function ring(',
                   'function sendRequest(', 'function inspect(', 'var VEHICLE_COLUMNS', 'function heroCard(',
                   'function overviewHeadline(', 'function overviewBody(', 'function pager(', 'function vehiclesBody(',
                   'function historyBody(', 'var FINANCE_VEHICLE_COLUMNS', 'function expenseDistribution(',
                   'function buildContent(', 'function dispose(', 'return dispose;', 'function Empty()', 'export default {']
        positions = [script.index(marker) for marker in markers]
        self.assertEqual(positions, sorted(positions))
        self.assertEqual(script.count('export default'), 1)
        self.assertEqual(script.count('function mount('), 1)
        self.assertTrue(script.endswith('};\n'))

    def test_css_cascade_order_is_preserved(self):
        css = build_wotmod.assemble_gameface(CSS).decode('utf-8')
        markers = ['.dss-widget {', '.dss-panel {', '.dss-content {', '.dss-head {', '.dss-area {',
                   '.dss-row {', '.dss-stat {', '.dss-pagerbar {', '\n.dss-footer {', '.dss-stat-net-up',
                   '.dss-ico-nav-overview {', '/* Phase 14C premium theme', '/* Phase 15C.8 adaptive panel']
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
    def test_assembled_files_equal_the_pinned_bytes(self):
        for rel, (digest, size) in PIN.items():
            data = build_wotmod.assemble_gameface(rel)
            self.assertEqual(len(data), size, rel)
            self.assertEqual(sha(data), digest, rel)

    def test_runtime_resource_paths_and_the_descriptor_are_unchanged(self):
        script = build_wotmod.assemble_gameface(JS)
        self.assertIn(b"'coui://gui/gameface/mods/driftkings_sessionstats/widget.css'", script)
        self.assertIn(b"'coui://gui/gameface/mods/dgi/dgi_runtime.js'", script)
        self.assertEqual(build_wotmod.GUI_ASSETS[:3], (JS, CSS, 'gui/gen_resources/driftkings.sessionstats.json'))
        self.assertEqual(build_wotmod.GUI_ASSETS[3:], build_wotmod.GUI_IMAGES)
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


class GraphicalAssetTests(unittest.TestCase):
    def test_image_inventory_is_complete(self):
        self.assertEqual(build_wotmod.gui_image_problems(), [])
        self.assertEqual(len(build_wotmod.GUI_IMAGES), len(set(build_wotmod.GUI_IMAGES)))
        self.assertEqual(len(build_wotmod.GUI_IMAGES), 35)

    def test_every_image_is_a_small_png_and_no_extra_file_exists(self):
        base = os.path.join(GAMEFACE, 'assets')
        total = 0
        for name in build_wotmod.GUI_IMAGE_NAMES:
            with open(os.path.join(base, *name.split('/')), 'rb') as stream:
                data = stream.read()
            self.assertTrue(data.startswith(build_wotmod.PNG_SIGNATURE), name)
            self.assertLessEqual(len(data), build_wotmod.MAX_IMAGE_BYTES, name)
            total += len(data)
        self.assertLess(total, 300 * 1024)
        on_disk = sorted(os.path.relpath(os.path.join(folder, f), base).replace(os.sep, '/')
                         for folder, _d, files in os.walk(base) for f in files)
        self.assertEqual(on_disk, sorted(build_wotmod.GUI_IMAGE_NAMES))

    def test_icon_family_covers_the_required_categories(self):
        names = set(build_wotmod.GUI_IMAGE_NAMES)
        for stem in ('battles', 'victory', 'defeat', 'damage', 'received', 'accuracy', 'penetration', 'frags', 'spotting',
                     'assistance', 'survival', 'xp', 'rating'):
            self.assertIn('icons/statistics/%s.png' % stem, names)
        for stem in ('credits', 'ammunition', 'repairs', 'consumables', 'expenses', 'profit', 'reserve'):
            self.assertIn('icons/finance/%s.png' % stem, names)
        for stem in ('overview', 'vehicles', 'history', 'finance'):
            self.assertIn('icons/navigation/%s.png' % stem, names)
            self.assertIn('icons/navigation/%s_active.png' % stem, names)
        self.assertIn('images/branding/emblem.png', names)

    def test_stylesheet_urls_are_local_and_point_at_inventory_files(self):
        import re
        css = build_wotmod.assemble_gameface(CSS).decode('utf-8')
        urls = re.findall(r"url\('([^']+)'\)", css)
        prefix = 'coui://' + build_wotmod.GAMEFACE_ARCHIVE
        images = set()
        for url in urls:
            self.assertTrue(url.startswith('coui://gui/gameface/'), url)
            if url.startswith(prefix):
                images.add(url[len(prefix):])
        self.assertEqual(sorted(images), sorted(build_wotmod.GUI_IMAGE_ROOT + n for n in build_wotmod.GUI_IMAGE_NAMES
                                               ))
        for forbidden in ('http:', 'https:', '@import', 'data:'):
            self.assertNotIn(forbidden, css)

    def test_icon_names_in_the_renderer_match_the_stylesheet_rules(self):
        import re
        script = build_wotmod.assemble_gameface(JS).decode('utf-8')
        css = build_wotmod.assemble_gameface(CSS).decode('utf-8')
        table = re.search(r'var ICON_NAMES = \[([^\]]*)\]', script).group(1)
        names = re.findall(r"'([^']+)'", table)
        self.assertEqual(len(names), len(set(names)))
        rules = re.findall(r'\.dss-ico-([a-z-]+) \{', css)
        self.assertEqual(sorted(names), sorted(rules))

    def test_a_missing_unlisted_or_invalid_image_is_reported(self):
        temp = tempfile.mkdtemp(prefix='dss-gf-')
        self.addCleanup(shutil.rmtree, temp)
        copy = os.path.join(temp, 'gameface')
        shutil.copytree(GAMEFACE, copy)
        os.remove(os.path.join(copy, 'assets', 'icons', 'finance', 'credits.png'))
        with open(os.path.join(copy, 'assets', 'extra.png'), 'wb') as stream:
            stream.write(build_wotmod.PNG_SIGNATURE)
        with open(os.path.join(copy, 'assets', 'icons', 'finance', 'loss.png'), 'wb') as stream:
            stream.write(b'not a png')
        problems = build_wotmod.gui_image_problems(copy)
        self.assertIn('missing image: icons/finance/credits.png', problems)
        self.assertIn('image not in the inventory: extra.png', problems)
        self.assertIn('not a PNG file: icons/finance/loss.png', problems)

    def test_package_source_mapping_resolves_every_image(self):
        for rel in build_wotmod.GUI_IMAGES:
            self.assertTrue(os.path.isfile(build_wotmod.source_path(rel)), rel)
            self.assertIn('res/' + rel, build_wotmod.expected_names())

    @unittest.skipUnless(sys.version_info[:2] == (2, 7), 'the package build needs the Python 2.7 runtime')
    def test_a_throwaway_build_packages_every_image_unchanged(self):
        temp = tempfile.mkdtemp(prefix='dss-build-')
        self.addCleanup(shutil.rmtree, temp)
        build_wotmod.build('0.1.0-alpha.99', temp)
        with zipfile.ZipFile(os.path.join(temp, build_wotmod.PACKAGE_NAME)) as archive:
            for rel in build_wotmod.GUI_IMAGES:
                with open(build_wotmod.source_path(rel), 'rb') as stream:
                    self.assertEqual(archive.read('res/' + rel), stream.read(), rel)


if __name__ == '__main__':
    unittest.main()
