"""DGI public-surface verification and the optional Hangar UI start path, with synthetic DGI modules.

These tests need no real DGI package. The real packages are exercised by test_ui_provider.py when available.
"""
import shutil
import sys
import tempfile
import types
import unittest

from driftkings_sessionstats.view import dgi_contract, dgi_ui
from driftkings_sessionstats.data import storage
from driftkings_sessionstats.core.collector import BattleCollector
from fixtures import NOW, record


def attach_owner(collector, root, realm, account):
    """Test helper: the owner context as login() establishes it, including the account store."""
    collector.owner = (realm, account)
    collector._store = storage.History(root, realm, account)


class Result(object):
    def __init__(self, status):
        self.status = status


class Channel(object):
    @property
    def sequence(self):
        return 0

    def __init__(self, component, require_js_ready=True):
        self.component = component
        self.instance_id = None

    def publish(self, ptype, data):
        return 'published'

    def register_command(self, name, handler, arg_type=None, validator=None, required=False):
        return None

    def attach(self, sink):
        return None


class Sink(object):
    def send(self, text):
        return None


class WulfSink(Sink):
    def send_ack(self, text):
        return None


class Backend(object):
    def __init__(self, component, plugin_url, configure, natives=None, collector=None, interactive=False):
        self.interactive = interactive


class Client(object):
    realm = 'XX'
    version = (9, 9, 9)


def make_framework(refuse=False, fail_register=False, omit_register=False):
    class Framework(object):
        def __init__(self, client, allow_unvalidated=False, backends=None, collector=None):
            self.kwargs = dict(allow_unvalidated=allow_unvalidated, backends=backends)
            self.shutdown_calls = 0

        def activate(self, name, context):
            return Result('REFUSED' if refuse else 'ACTIVE')

        def shutdown(self):
            self.shutdown_calls += 1

    if not omit_register:
        def register_view(self, name, owner, context, resource, transport='own_window'):
            if fail_register:
                raise ValueError('duplicate registration')
            self.registered = (name, owner, context, resource, transport)
        Framework.register_view = register_view
    return Framework


def fake_modules(framework=None, build='0.1.0-poc.99-unknown', omit=None, sink=WulfSink, backend=Backend):
    """Synthetic DGI modules with the surface SessionStats uses. ``omit`` maps module name -> attributes to drop."""
    omit = omit or {}
    framework = framework or make_framework()

    def module(name, **attributes):
        for key in omit.get(name, ()):
            attributes.pop(key, None)
        item = types.ModuleType(name)
        for key, value in attributes.items():
            setattr(item, key, value)
        return item

    def detect_client_info():
        return Client()

    modules = {
        'driftkings_gameface': module('driftkings_gameface', Framework=framework, BridgeChannel=Channel, ViewSink=Sink),
        'driftkings_gameface.build_info': module('driftkings_gameface.build_info', BUILD_VERSION=build),
        'driftkings_gameface.injector': module('driftkings_gameface.injector', ACTIVE='ACTIVE'),
        'driftkings_gameface.bridge': module('driftkings_gameface.bridge', BridgeChannel=Channel, ViewSink=Sink),
        'driftkings_gameface.adapters': module('driftkings_gameface.adapters'),
        'driftkings_gameface.adapters.hangar_plugin': module(
            'driftkings_gameface.adapters.hangar_plugin', HangarPluginBackend=backend),
        'driftkings_gameface.adapters.natives': module(
            'driftkings_gameface.adapters.natives', detect_client_info=detect_client_info),
        'driftkings_gameface.adapters.wulf_model': module(
            'driftkings_gameface.adapters.wulf_model', WulfModelSink=sink),
    }
    return modules


MODULE_NAMES = ('driftkings_gameface', 'driftkings_gameface.build_info', 'driftkings_gameface.injector',
                'driftkings_gameface.bridge', 'driftkings_gameface.adapters',
                'driftkings_gameface.adapters.hangar_plugin', 'driftkings_gameface.adapters.natives',
                'driftkings_gameface.adapters.wulf_model')


class DgiContractTests(unittest.TestCase):
    def verify(self, modules):
        def load(name):
            if name not in modules or modules[name] is None:
                raise ImportError(name)
            return modules[name]
        return dgi_contract.verify(load)

    def test_missing_package_is_reported_not_raised(self):
        report = self.verify({})
        self.assertFalse(report.ok)
        self.assertIn('driftkings_gameface', report.missing)
        self.assertIsNone(report.build_label)

    def test_compatible_surface_with_any_build_label_is_ok(self):
        for label in ('0.1.0-poc.15-wulf.1', '0.1.0-poc.16', '0.1.0-poc.99-unknown', None):
            report = self.verify(fake_modules(build=label))
            self.assertTrue(report.ok, (label, report.missing))
            self.assertEqual(report.build_label, label)

    def test_build_label_is_not_an_activation_input(self):
        self.assertFalse(hasattr(dgi_ui, 'DGI_BUILD'))
        self.assertTrue(self.verify(fake_modules(build='anything-at-all')).ok)

    def test_missing_required_method_is_reported(self):
        report = self.verify(fake_modules(framework=make_framework(omit_register=True)))
        self.assertFalse(report.ok)
        self.assertIn('Framework.register_view', report.missing)

    def test_missing_send_ack_is_reported(self):
        class NoAck(Sink):
            pass
        report = self.verify(fake_modules(sink=NoAck))
        self.assertIn('WulfModelSink.send_ack', report.missing)

    def test_incompatible_signature_is_reported(self):
        def backend(component, plugin_url, configure):
            return None
        report = self.verify(fake_modules(backend=backend))
        self.assertFalse(report.ok)
        self.assertIn('HangarPluginBackend(component,plugin_url,configure,interactive)', report.missing)

    def test_missing_bridge_class_is_reported(self):
        report = self.verify(fake_modules(omit={'driftkings_gameface.bridge': ('BridgeChannel',)}))
        self.assertIn('driftkings_gameface.bridge.BridgeChannel', report.missing)

    def test_missing_injector_status_is_reported(self):
        modules = fake_modules()
        modules['driftkings_gameface.injector'].ACTIVE = 'ENABLED'
        self.assertIn('injector.ACTIVE', self.verify(modules).missing)

    def test_missing_module_is_reported_and_others_still_checked(self):
        modules = fake_modules()
        modules['driftkings_gameface.adapters.wulf_model'] = None
        report = self.verify(modules)
        self.assertIn('driftkings_gameface.adapters.wulf_model', report.missing)

    def test_optional_framework_argument_only_when_accepted(self):
        class Accepting(object):
            def __init__(self, client, allow_unvalidated=False, backends=None):
                pass

        class Rejecting(object):
            def __init__(self, client, backends=None):
                pass
        self.assertEqual(dgi_contract.framework_arguments(Accepting), {'allow_unvalidated': True})
        self.assertEqual(dgi_contract.framework_arguments(Rejecting), {})


class OptionalHangarUiTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix='dss-contract-')
        self.addCleanup(shutil.rmtree, self.root)
        self.collector = BattleCollector(self.root, None, None, None, lambda: False, lambda: NOW)
        self.addCleanup(self.collector.close)
        attach_owner(self.collector, self.root, 'EU', '7')
        self.history = storage.History(self.root, 'EU', 7)
        self.ui = dgi_ui.HangarUI(self.collector, lambda key: None)
        self.addCleanup(self.ui.close)
        self.saved = dict((name, sys.modules.get(name)) for name in MODULE_NAMES)
        self.addCleanup(self._restore)

    def _restore(self):
        for name, value in self.saved.items():
            if value is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = value

    def install(self, modules):
        for name in MODULE_NAMES:
            sys.modules.pop(name, None)
        sys.modules.update(modules)

    def test_dgi_missing_disables_gui_and_keeps_collecting(self):
        for name in MODULE_NAMES:
            sys.modules[name] = None      # import raises ImportError
        self.assertFalse(self.ui.start())
        self.assertIsNone(self.collector.on_commit)
        self.collector._store.accept(record(9, realm='EU'))
        self.collector._flush()
        self.assertEqual(len(self.history.load()), 1)

    def test_incompatible_api_disables_gui_only(self):
        self.install(fake_modules(omit={'driftkings_gameface.bridge': ('BridgeChannel',)}))
        self.assertFalse(self.ui.start())
        self.assertIsNone(self.collector.on_commit)

    def test_unknown_build_with_required_api_starts_gui(self):
        self.install(fake_modules(build='0.1.0-poc.99-unknown'))
        self.assertTrue(self.ui.start())
        self.assertEqual(self.collector.on_commit, self.ui.committed)
        self.ui.close()
        self.assertIsNone(self.collector.on_commit)

    def test_framework_registration_failure_is_contained(self):
        self.install(fake_modules(framework=make_framework(fail_register=True)))
        self.assertFalse(self.ui.start())
        self.assertIsNone(self.collector.on_commit)
        self.assertIsNone(self.ui.framework)

    def test_refused_activation_disables_gui(self):
        self.install(fake_modules(framework=make_framework(refuse=True)))
        self.assertFalse(self.ui.start())
        self.assertIsNone(self.collector.on_commit)

    def test_collection_unaffected_when_gui_unavailable(self):
        self.install(fake_modules(framework=make_framework(fail_register=True)))
        self.assertFalse(self.ui.start())
        self.collector._store.accept(record(10, realm='EU'))
        self.collector._flush()
        self.assertEqual(len(self.history.load()), 1)
        self.ui.context_changed()
        self.ui.committed(('EU', '7'))
        self.assertEqual(self.ui._ready, {})


if __name__ == '__main__':
    unittest.main()
