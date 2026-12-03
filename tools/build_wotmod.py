# -*- coding: utf-8 -*-
"""Build and verify a SessionStats .wotmod package.

Run with Python 2.7 (the game runtime). The package layout matches the earlier candidates:
meta.xml at the archive root, Python 2.7 bytecode under res/scripts/client, Gameface assets
under res/gui, and stored (uncompressed) ZIP entries. The script never installs anything.

Sources: src/python (mirrors res/scripts/client) and src/gameface. The explicit inventory below is the runtime contract.

Build (refuses to overwrite an existing package; the default output is build\\<version>):
    py -2.7 tools\\build_wotmod.py build --version 0.1.0-alpha.11
    py -2.7 tools\\build_wotmod.py build --version 0.1.0-alpha.11 --output-dir some\\dir

Verify an existing package without rebuilding it:
    py -2.7 tools\\build_wotmod.py verify --version 0.1.0-alpha.11 --package build\\0.1.0-alpha.11\\net.driftkings.sessionstats.wotmod
"""
import argparse
import hashlib
import json
import os
import py_compile
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

PACKAGE_NAME = 'net.driftkings.sessionstats.wotmod'
DESCRIPTION = 'EU and NA collector and optional Hangar UI compatibility candidate'
PROJECT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SRC_PYTHON = os.path.join(PROJECT, 'src', 'python')
SRC_GAMEFACE = os.path.join(PROJECT, 'src', 'gameface')
# Source-to-archive mapping. Archive paths (the keys and the PY_MODULES entries) are the runtime contract and must not
# change. Python sources mirror 'scripts/client/' under src/python; Gameface sources are flat under src/gameface.
PY_ARCHIVE_PREFIX = 'scripts/client/'
GUI_SOURCES = {
    'gui/gameface/mods/driftkings_sessionstats/hangar.js': 'hangar.js',
    'gui/gameface/mods/driftkings_sessionstats/widget.css': 'widget.css',
    'gui/gen_resources/driftkings.sessionstats.json': 'driftkings.sessionstats.json',
}

# Explicit inventory. Anything outside these lists is not packaged. Every package needs its __init__ (compiled to
# __init__.pyc): the client imports mods with its own importer and does not synthesize namespace packages.
PY_PACKAGE = 'scripts/client/driftkings_sessionstats/'
PY_MODULES = (
    PY_PACKAGE + '__init__.py',
    PY_PACKAGE + 'core/__init__.py',
    PY_PACKAGE + 'core/activation.py',
    PY_PACKAGE + 'core/collector.py',
    PY_PACKAGE + 'core/log.py',
    PY_PACKAGE + 'data/__init__.py',
    PY_PACKAGE + 'data/migration.py',
    PY_PACKAGE + 'data/models.py',
    PY_PACKAGE + 'data/partitioned.py',
    PY_PACKAGE + 'data/records.py',
    PY_PACKAGE + 'data/storage.py',
    PY_PACKAGE + 'native/__init__.py',
    PY_PACKAGE + 'native/battle_adapter.py',
    PY_PACKAGE + 'native/economic_diagnostic.py',
    PY_PACKAGE + 'native/native_economics.py',
    PY_PACKAGE + 'statistics/__init__.py',
    PY_PACKAGE + 'statistics/finance.py',
    PY_PACKAGE + 'statistics/metrics.py',
    PY_PACKAGE + 'statistics/ratings.py',
    PY_PACKAGE + 'statistics/sessions.py',
    PY_PACKAGE + 'view/__init__.py',
    PY_PACKAGE + 'view/contract.py',
    PY_PACKAGE + 'view/dgi_contract.py',
    PY_PACKAGE + 'view/dgi_ui.py',
    PY_PACKAGE + 'view/ui_provider.py',
    PY_PACKAGE + 'color_scale/__init__.py',
    PY_PACKAGE + 'color_scale/scale.py',
    'scripts/client/gui/mods/mod_driftkings_sessionstats.py',
)
# The colour defaults are compiled into the package from the workspace JSON (the source of truth).
# The client's mod importer cannot read data files from a .wotmod, so the default ships as a module.
GENERATED_JSON = PY_PACKAGE + 'color_scale/colors_default.json'
GENERATED_MODULE = PY_PACKAGE + 'color_scale/colors_default.py'
GUI_ASSETS = (
    'gui/gameface/mods/driftkings_sessionstats/hangar.js',
    'gui/gameface/mods/driftkings_sessionstats/widget.css',
    'gui/gen_resources/driftkings.sessionstats.json',
)
# Never packaged: tests, fixtures, player histories, caches, external rating tables, debug output.
FORBIDDEN = re.compile(r'(^|/)(tests?|fixtures?|history|cache|debug|__pycache__)(/|$)|'
                       r'(_expected|wn8|wnx|xvm)[^/]*\.json|\.(log|lock|previous|bak|wotreplay)$', re.I)
VERSION = re.compile(r'\A0\.1\.0-alpha\.\d+(-(widget|ui|compat|storage|finance)\.\d+)?\Z')
MARKER = 'driftkings_sessionstats'


def fail(message):
    raise SystemExit('ERROR: ' + message)


def check_interpreter():
    if sys.version_info[:2] != (2, 7):
        fail('Python 2.7 is required to compile game bytecode; running %d.%d. '
             'Use the 2.7 interpreter, for example: py -2.7 tools\\build_wotmod.py ...'
             % sys.version_info[:2])


def expected_names():
    names = set(['meta.xml'])
    for rel in PY_MODULES:
        names.add('res/' + rel[:-3] + '.pyc')
    for rel in GUI_ASSETS:
        names.add('res/' + rel)
    names.add('res/' + GENERATED_MODULE[:-3] + '.pyc')
    return names


def meta_xml(version):
    return ('<root><id>net.driftkings.sessionstats</id><version>%s</version>'
            '<name>Driftkings SessionStats</name><description>%s</description>'
            '<author>Driftkings</author></root>') % (version, DESCRIPTION)


def source_path(rel):
    if rel in GUI_SOURCES:
        path = os.path.join(SRC_GAMEFACE, GUI_SOURCES[rel])
    elif rel.startswith(PY_ARCHIVE_PREFIX):
        path = os.path.join(SRC_PYTHON, rel[len(PY_ARCHIVE_PREFIX):].replace('/', os.sep))
    else:
        fail('no source mapping for archive path: ' + rel)
    if not os.path.isfile(path):
        fail('required source missing: ' + path)
    return path


def generated_module_source():
    with open(source_path(GENERATED_JSON), 'rb') as handle:
        text = handle.read()
    json.loads(text.decode('utf-8'))  # refuse to package a document that does not parse
    return ('# Generated by tools/build_wotmod.py from colors_default.json. Do not edit.\n'
            'TEXT = ' + repr(text.decode('utf-8')) + '\n').encode('utf-8')


def build(version, output_dir):
    check_interpreter()
    if not VERSION.match(version):
        fail('version must look like 0.1.0-alpha.N or 0.1.0-alpha.N-widget.N or 0.1.0-alpha.N-ui.N or 0.1.0-alpha.N-finance.N, got %r' % version)
    output_dir = os.path.abspath(output_dir)
    target = os.path.join(output_dir, PACKAGE_NAME)
    if os.path.exists(target):
        fail('refusing to overwrite existing package: ' + target)
    if not os.path.isdir(output_dir):
        os.makedirs(output_dir)
    entries = [('meta.xml', meta_xml(version))]
    tmp = tempfile.mkdtemp(prefix='wotmod-')
    try:
        for rel in PY_MODULES:
            compiled = os.path.join(tmp, 'module.pyc')
            try:
                py_compile.compile(source_path(rel), cfile=compiled, doraise=True)
            except py_compile.PyCompileError as error:
                fail('compilation failed for %s: %s' % (rel, error))
            with open(compiled, 'rb') as handle:
                entries.append(('res/' + rel[:-3] + '.pyc', handle.read()))
        for rel in GUI_ASSETS:
            with open(source_path(rel), 'rb') as handle:
                entries.append(('res/' + rel, handle.read()))
        generated = os.path.join(tmp, 'colors_default.py')
        with open(generated, 'wb') as handle:
            handle.write(generated_module_source())
        compiled = os.path.join(tmp, 'colors_default.pyc')
        py_compile.compile(generated, cfile=compiled, doraise=True)
        with open(compiled, 'rb') as handle:
            entries.append(('res/' + GENERATED_MODULE[:-3] + '.pyc', handle.read()))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    entries.sort(key=lambda item: (item[0] != 'meta.xml', item[0]))
    part = target + '.part'
    with zipfile.ZipFile(part, 'w', zipfile.ZIP_STORED) as archive:
        for name, data in entries:
            archive.writestr(name, data)
    os.rename(part, target)
    print('built ' + target)
    return verify(version, target)


def verify(version, package):
    check_interpreter()
    package = os.path.abspath(package)
    if not os.path.isfile(package):
        fail('package not found: ' + package)
    problems = []
    with zipfile.ZipFile(package) as archive:
        bad = archive.testzip()
        if bad is not None:
            problems.append('ZIP CRC failure in ' + bad)
        names = set(archive.namelist())
        meta = archive.read('meta.xml').decode('utf-8')
        if '<version>%s</version>' % version not in meta:
            problems.append('internal version is not ' + version)
        expected = expected_names()
        if names != expected:
            problems.append('inventory mismatch: extra=%s missing=%s' % (
                sorted(names - expected), sorted(expected - names)))
        for name in names:
            if FORBIDDEN.search(name):
                problems.append('forbidden entry: ' + name)
        descriptor = json.loads(archive.read('res/gui/gen_resources/driftkings.sessionstats.json'))
        for item in descriptor:
            target = 'res/gui/gameface/mods' + item['path'][len('/mods'):] + '.js'
            if target not in names:
                problems.append('descriptor path not packaged: %s -> %s' % (item['path'], target))
        script = archive.read('res/gui/gameface/mods/driftkings_sessionstats/hangar.js')
        if b'coui://gui/gameface/mods/driftkings_sessionstats/widget.css' not in script:
            problems.append('hangar.js stylesheet path mismatch')
        if b'coui://gui/gameface/mods/dgi/dgi_runtime.js' not in script:
            problems.append('hangar.js DGI runtime path missing')
    if problems:
        for problem in problems:
            print('FAIL: ' + problem)
        fail('package verification failed')
    digest = hashlib.sha256(open(package, 'rb').read()).hexdigest()
    print('package   ' + package)
    print('size      %d bytes' % os.path.getsize(package))
    print('sha256    ' + digest)
    print('entries   %d (inventory exact, ZIP CRC ok, version %s)' % (len(names), version))
    check_import(package)
    return digest


def import_names():
    """Dotted names of every packaged package and module except the game-only entry (it needs the client)."""
    names = []
    for rel in PY_MODULES:
        if not rel.startswith(PY_ARCHIVE_PREFIX + MARKER + '/'):
            continue
        dotted = rel[len(PY_ARCHIVE_PREFIX):-3].replace('/', '.')
        names.append(dotted[:-len('.__init__')] if dotted.endswith('.__init__') else dotted)
    return names


def check_import(package):
    # Imports every production package and module from the archive, then proves the colour defaults come from the
    # embedded colors_default module (the archive carries no readable JSON). The entry module is not imported here.
    with open(source_path(GENERATED_JSON), 'rb') as handle:
        expected_colors = handle.read().decode('utf-8')
    root = package + '/res/scripts/client'
    lines = [
        'import json, sys',
        'sys.path.insert(0, %r)' % root,
        'names = %r' % (import_names(),),
        'for name in names:',
        '    __import__(name)',
        'import driftkings_sessionstats',
        'assert driftkings_sessionstats.__file__.replace(chr(92), "/").startswith(%r), driftkings_sessionstats.__file__' % root.replace(os.sep, '/'),
        'from driftkings_sessionstats.color_scale import scale, colors_default',
        'document, origin = scale._read_default()',
        'assert origin == "embedded module", origin',
        'assert document == json.loads(%r), "embedded colour defaults differ from the source JSON"' % expected_colors,
        'assert json.loads(colors_default.TEXT) == document',
        'assert scale.parse(document) is not None',
        'print("archive import ok: %d modules, embedded colour defaults match" % len(names))',
    ]
    try:
        subprocess.check_call([sys.executable, '-B', '-c', '\n'.join(lines) + '\n'])
    except (OSError, subprocess.CalledProcessError) as error:
        fail('archive import check failed: %s' % error)


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='command')
    build_cmd = sub.add_parser('build')
    build_cmd.add_argument('--version', required=True)
    build_cmd.add_argument('--output-dir', default=None,
                           help='default: build\\<version> under the project')
    verify_cmd = sub.add_parser('verify')
    verify_cmd.add_argument('--version', required=True)
    verify_cmd.add_argument('--package', required=True)
    args = parser.parse_args(argv)
    if args.command == 'build':
        build(args.version, args.output_dir or os.path.join(PROJECT, 'build', args.version))
    elif args.command == 'verify':
        verify(args.version, args.package)
    else:
        parser.print_help()
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
