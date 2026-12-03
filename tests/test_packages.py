# -*- coding: utf-8 -*-
"""Package layout, import independence and packaging inventory (Python 2.7 and 3)."""
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
SRC = os.path.join(ROOT, 'src', 'python')
PACKAGE_DIR = os.path.join(SRC, 'driftkings_sessionstats')
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import build_wotmod  # noqa: E402

PACKAGES = ('core', 'data', 'native', 'statistics', 'view', 'color_scale')
MODULES = {
    'core': ('activation', 'collector', 'log'),
    'data': ('migration', 'models', 'partitioned', 'records', 'storage'),
    'native': ('battle_adapter', 'economic_diagnostic', 'native_economics'),
    'statistics': ('finance', 'metrics', 'ratings', 'sessions'),
    'view': ('contract', 'dgi_contract', 'dgi_ui', 'ui_provider'),
    'color_scale': ('scale',),
}


def dotted_names():
    names = ['driftkings_sessionstats']
    for package in PACKAGES:
        names.append('driftkings_sessionstats.' + package)
        names.extend('driftkings_sessionstats.%s.%s' % (package, module) for module in MODULES[package])
    return names


def run_python(code):
    env = dict(os.environ)
    env['PYTHONPATH'] = SRC
    process = subprocess.Popen([sys.executable, '-B', '-c', code], env=env,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    out, err = process.communicate()
    return process.returncode, out.decode('utf-8', 'replace'), err.decode('utf-8', 'replace')


class LayoutTests(unittest.TestCase):
    def test_every_package_has_an_init_and_no_loose_modules_remain(self):
        for package in PACKAGES:
            self.assertTrue(os.path.isfile(os.path.join(PACKAGE_DIR, package, '__init__.py')), package)
        loose = sorted(name for name in os.listdir(PACKAGE_DIR) if name.endswith('.py') and name != '__init__.py')
        self.assertEqual(loose, [], 'modules must live in a package')
        self.assertEqual(sorted(name for name in os.listdir(PACKAGE_DIR)
                                if os.path.isdir(os.path.join(PACKAGE_DIR, name)) and name != '__pycache__'),
                         sorted(PACKAGES), 'no extra or empty future packages')

    def test_module_inventory_matches_the_documented_tree(self):
        for package in PACKAGES:
            found = sorted(name[:-3] for name in os.listdir(os.path.join(PACKAGE_DIR, package))
                           if name.endswith('.py') and name != '__init__.py')
            self.assertEqual(found, sorted(MODULES[package]), package)

    def test_package_data_and_game_entry_stay_in_place(self):
        self.assertTrue(os.path.isfile(os.path.join(PACKAGE_DIR, 'color_scale', 'colors_default.json')))
        self.assertTrue(os.path.isfile(os.path.join(SRC, 'gui', 'mods', 'mod_driftkings_sessionstats.py')))


class ImportTests(unittest.TestCase):
    def test_every_module_imports_alone_in_a_fresh_interpreter(self):
        # A fresh interpreter per module proves there is no hidden import order and no circular dependency.
        for name in dotted_names():
            code, out, err = run_python('import %s' % name)
            self.assertEqual(code, 0, '%s failed to import:\n%s' % (name, err))

    def test_shared_logger_keeps_its_name_and_is_one_object(self):
        code, out, err = run_python(
            'from driftkings_sessionstats.core import log, collector\n'
            'from driftkings_sessionstats.core.log import LOG\n'
            'from driftkings_sessionstats.view import dgi_ui\n'
            'from driftkings_sessionstats.color_scale import scale\n'
            'import logging\n'
            'assert LOG.name == "[Driftkings SessionStats]", LOG.name\n'
            'assert LOG is logging.getLogger("[Driftkings SessionStats]")\n'
            'assert collector.LOG is LOG and dgi_ui.LOG is LOG and scale.LOG is LOG\n'
            'print("ok")')
        self.assertEqual(code, 0, err)

    def test_storage_keeps_lazy_imports_of_schema_two_modules(self):
        code, out, err = run_python(
            'import sys\n'
            'from driftkings_sessionstats.data import storage\n'
            'assert "driftkings_sessionstats.data.partitioned" not in sys.modules\n'
            'assert "driftkings_sessionstats.data.migration" not in sys.modules\n'
            'print("ok")')
        self.assertEqual(code, 0, err)

    def test_lower_layers_do_not_import_higher_layers(self):
        # data imports nothing from the other packages; statistics and native only from data.
        allowed = {'data': set(), 'statistics': set(['data']), 'native': set(['data']),
                   'color_scale': set(['core']), 'core': set(['data', 'native', 'statistics']),
                   'view': set(['core', 'data', 'statistics', 'color_scale'])}
        for package in PACKAGES:
            for module in MODULES[package]:
                path = os.path.join(PACKAGE_DIR, package, module + '.py')
                with open(path, 'rb') as stream:
                    text = stream.read().decode('utf-8')
                for line in text.splitlines():
                    stripped = line.strip()
                    if not stripped.startswith('from ..'):
                        continue
                    target = stripped[len('from ..'):].split(' ')[0].split('.')[0]
                    self.assertIn(target, allowed[package], '%s/%s imports %s' % (package, module, target))


class PackagingTests(unittest.TestCase):
    def test_inventory_lists_every_source_module_and_package_init(self):
        listed = set(rel[len(build_wotmod.PY_ARCHIVE_PREFIX):] for rel in build_wotmod.PY_MODULES)
        on_disk = set()
        for folder, _dirs, files in os.walk(SRC):
            for name in files:
                if name.endswith('.py'):
                    on_disk.add(os.path.relpath(os.path.join(folder, name), SRC).replace(os.sep, '/'))
        self.assertEqual(listed, on_disk)
        self.assertEqual(len([rel for rel in listed if rel.endswith('/__init__.py')]), len(PACKAGES) + 1)

    def test_every_listed_source_exists_and_game_entry_path_is_unchanged(self):
        for rel in build_wotmod.PY_MODULES:
            self.assertTrue(os.path.isfile(build_wotmod.source_path(rel)), rel)
        self.assertIn('scripts/client/gui/mods/mod_driftkings_sessionstats.py', build_wotmod.PY_MODULES)
        self.assertEqual(build_wotmod.PACKAGE_NAME, 'net.driftkings.sessionstats.wotmod')

    def test_expected_archive_names_have_compiled_inits_and_embedded_colours_only(self):
        names = build_wotmod.expected_names()
        for package in ('',) + tuple(p + '/' for p in PACKAGES):
            self.assertIn('res/scripts/client/driftkings_sessionstats/%s__init__.pyc' % package, names)
        self.assertIn('res/scripts/client/driftkings_sessionstats/color_scale/colors_default.pyc', names)
        self.assertFalse([name for name in names if name.endswith('.json') and 'colors_default' in name])
        self.assertIn('res/gui/gen_resources/driftkings.sessionstats.json', names)
        self.assertEqual([name for name in names if name.endswith('.py')], [])

    def test_import_check_covers_every_production_package_and_module(self):
        self.assertEqual(sorted(build_wotmod.import_names()), sorted(dotted_names()))

    def test_generated_colour_module_matches_the_source_json(self):
        source = build_wotmod.generated_module_source().decode('utf-8')
        scope = {}
        exec(compile(source, 'colors_default.py', 'exec'), scope)
        with open(build_wotmod.source_path(build_wotmod.GENERATED_JSON), 'rb') as stream:
            self.assertEqual(scope['TEXT'], stream.read().decode('utf-8'))


if __name__ == '__main__':
    unittest.main()
