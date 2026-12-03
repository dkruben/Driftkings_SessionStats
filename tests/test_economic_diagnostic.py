"""Phase 10E: controlled economic diagnostic. Synthetic fixtures only.

These tests check the diagnostic's safety controls and its capture contract. They do not establish native financial
semantics, and they do not decode anything."""
import hashlib
import json
import os
import shutil
import tempfile
import unittest

from driftkings_sessionstats.native import battle_adapter, economic_diagnostic as diag
from driftkings_sessionstats.core import collector
from driftkings_sessionstats.data import models, storage
from fixtures import NOW
from test_collector import Event, Scheduler, adapter, event_args, result

REPLAY = b'\x02\x00' + b'\x00' * 8     # synthetic packed replay: a step count of two, then zeros
SHIPPED_DEFAULT = diag.DIAGNOSTIC_ENABLED   # the shipped value, read before any test changes it


class FakeController(object):
    def __init__(self, raw):
        self.raw = raw

    def getResults(self):
        raw = self.raw

        class Bundle(object):
            results = raw
        return Bundle()


def write_activation(root, enabled=True, realm='NA', account='7', raw_text=None):
    folder = os.path.join(root, diag.FOLDER)
    if not os.path.isdir(folder):
        os.makedirs(folder)
    path = os.path.join(folder, diag.ACTIVATION)
    with open(path, 'wb') as stream:
        if raw_text is not None:
            stream.write(raw_text)
        else:
            stream.write(json.dumps({'enabled': enabled, 'realm': realm, 'account_id': account}).encode('ascii'))
    return path


def tree_digest(folder):
    digest = hashlib.sha256()
    for directory, _, names in sorted(os.walk(folder)):
        for name in sorted(names):
            path = os.path.join(directory, name)
            digest.update(path[len(folder):].encode('utf-8'))
            with open(path, 'rb') as stream:
                digest.update(stream.read())
    return digest.hexdigest()


def sample(**changes):
    """A validated normalized row, its reusable object and its raw result for a regular NA battle."""
    raw = result(1)
    raw['personal'][65].update(changes)
    reusable, controller, _ = event_args(raw, 'win')
    row = adapter().normalize(reusable, controller, ('NA', '7'), NOW)
    return row, reusable, raw


def read_bytes(path):
    with open(path, 'rb') as stream:
        return stream.read()


def enable_build(test):
    # Tests model an enabled build; the shipped constant stays False. Restored after each test.
    test.addCleanup(setattr, diag, 'DIAGNOSTIC_ENABLED', diag.DIAGNOSTIC_ENABLED)
    diag.DIAGNOSTIC_ENABLED = True


class ProbeTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix='dss-diagnostic-')
        self.addCleanup(shutil.rmtree, self.root)
        enable_build(self)
        self.probe = diag.Probe(self.root, modules={})
        self.addCleanup(setattr, diag, 'MAX_OUTPUT_BYTES', diag.MAX_OUTPUT_BYTES)

    def capture_path(self):
        return os.path.join(self.root, diag.FOLDER, diag.CAPTURE)

    def observe(self, row, reusable, raw):
        return self.probe.observe(row, reusable, FakeController(raw))

    def test_candidate_default_is_disabled(self):
        self.assertIs(SHIPPED_DEFAULT, False)

    def test_shipped_build_ignores_an_activation_file(self):
        row, reusable, raw = sample()
        write_activation(self.root)
        diag.DIAGNOSTIC_ENABLED = False
        self.assertEqual(self.observe(row, reusable, raw), 'disabled')
        self.assertFalse(os.path.exists(self.capture_path()))

    def test_disabled_by_default_without_activation(self):
        row, reusable, raw = sample()
        self.assertEqual(self.observe(row, reusable, raw), 'disabled')
        self.assertFalse(os.path.exists(os.path.join(self.root, diag.FOLDER)))

    def test_inert_activation_documents_are_ignored(self):
        row, reusable, raw = sample()
        for text in (b'{"enabled": false, "realm": "NA", "account_id": "7"}', b'not json',
                     b'{"enabled": "yes", "realm": "NA", "account_id": "7"}',
                     b'{"enabled": true, "realm": "NA", "account_id": "seven"}', b'[]',
                     b'{"enabled": true, "realm": "NA", "account_id": "7", "pad": "' + b'x' * 600 + b'"}'):
            shutil.rmtree(os.path.join(self.root, diag.FOLDER), ignore_errors=True)
            write_activation(self.root, raw_text=text)
            self.assertEqual(self.observe(row, reusable, raw), 'disabled', text[:30])
            self.assertFalse(os.path.exists(self.capture_path()))

    def test_explicit_activation_captures_once_and_consumes_the_activation(self):
        row, reusable, raw = sample()
        activation = write_activation(self.root)
        self.assertEqual(self.observe(row, reusable, raw), 'captured')
        self.assertTrue(os.path.exists(self.capture_path()))
        self.assertFalse(os.path.exists(activation))
        self.assertTrue(os.path.exists(activation + '.used'))
        self.assertEqual(self.observe(row, reusable, raw), 'spent', 'single capture per activation')

    def test_realm_and_account_scope_are_explicit(self):
        row, reusable, raw = sample()
        activation = write_activation(self.root, realm='EU')
        self.assertEqual(self.observe(row, reusable, raw), 'scope_mismatch')
        self.assertFalse(os.path.exists(self.capture_path()))
        self.assertTrue(os.path.exists(activation), 'a mismatch does not consume the activation')
        shutil.rmtree(os.path.join(self.root, diag.FOLDER))
        write_activation(self.root, account='8')
        self.assertEqual(self.observe(row, reusable, raw), 'scope_mismatch')

    def test_arena_and_vehicle_provenance_mismatches_are_refused(self):
        row, reusable, raw = sample()
        write_activation(self.root)
        other = dict(raw, arenaUniqueID=2)
        self.assertEqual(self.observe(row, reusable, other), 'provenance_mismatch')
        moved = dict(raw)
        moved['personal'] = {'avatar': raw['personal']['avatar'], 66: raw['personal'][65]}
        self.assertEqual(self.observe(row, reusable, moved), 'provenance_mismatch')
        self.assertFalse(os.path.exists(self.capture_path()))

    def test_unsupported_battle_mode_is_refused(self):
        row, reusable, raw = sample()
        row = dict(row, battle_mode='onslaught')
        write_activation(self.root)
        self.assertEqual(self.observe(row, reusable, raw), 'unsupported_mode')

    def test_replay_is_excluded_from_the_capture_document(self):
        row, reusable, raw = sample(creditsReplay=REPLAY)
        write_activation(self.root)
        self.assertEqual(self.observe(row, reusable, raw), 'captured')
        document = json.loads(read_bytes(self.capture_path()).decode('ascii'))
        self.assertIs(document['packed_credit_replay']['captured'], True)
        self.assertEqual(document['packed_credit_replay']['step_count'], 2)

    def test_missing_economic_fields_are_recorded_as_null(self):
        row, reusable, raw = sample()
        for name in ('piggyBank', 'autoLoadCost', 'originalCreditsToDraw'):
            raw['personal'][65].pop(name, None)
        write_activation(self.root)
        self.assertEqual(self.observe(row, reusable, raw), 'captured')
        economy = json.loads(read_bytes(self.capture_path()).decode('ascii'))['economy']
        self.assertIsNone(economy['piggyBank'])
        self.assertIsNone(economy['autoLoadCost'])
        self.assertIsNone(economy['originalCreditsToDraw'])

    def test_malformed_economic_input_is_typed_and_never_fatal(self):
        row, reusable, raw = sample(autoLoadCost='x', piggyBank=(1, 2), originalCreditsToDraw=True,
                                    autoEquipCost=(float('nan'), 1, 2), premiumCreditsFactor100=10 ** 30)
        write_activation(self.root)
        self.assertEqual(self.observe(row, reusable, raw), 'captured')
        economy = json.loads(read_bytes(self.capture_path()).decode('ascii'))['economy']
        self.assertEqual(economy['autoLoadCost'], 'type:str')
        self.assertEqual(economy['piggyBank'], [1, 2])
        self.assertEqual(economy['originalCreditsToDraw'], True)
        self.assertEqual(economy['premiumCreditsFactor100'], 'out_of_range')

    def test_oversized_replay_is_refused_inside_the_document(self):
        row, reusable, raw = sample(creditsReplay=b'\x00' * (diag.MAX_REPLAY_BYTES + 1))
        write_activation(self.root)
        self.assertEqual(self.observe(row, reusable, raw), 'captured')
        replay = json.loads(read_bytes(self.capture_path()).decode('ascii'))['packed_credit_replay']
        self.assertIs(replay['captured'], False)
        self.assertEqual(replay['reason'], 'too_large')
        self.assertNotIn('base64', replay)

    def test_output_size_is_enforced_before_writing(self):
        row, reusable, raw = sample()
        activation = write_activation(self.root)
        diag.MAX_OUTPUT_BYTES = 64
        self.assertEqual(self.observe(row, reusable, raw), 'size_exceeded')
        self.assertFalse(os.path.exists(self.capture_path()))
        self.assertTrue(os.path.exists(activation), 'a refused capture does not consume the activation')

    def test_write_failure_raises_and_keeps_the_activation(self):
        row, reusable, raw = sample()
        activation = write_activation(self.root)
        real_open = os.open

        def failing(path, flags, *args):
            if path.endswith(diag.CAPTURE):
                raise OSError(13, 'denied (test)')
            return real_open(path, flags, *args)
        os.open = failing
        self.addCleanup(setattr, os, 'open', real_open)
        with self.assertRaises(OSError):
            self.observe(row, reusable, raw)
        os.open = real_open
        self.assertFalse(os.path.exists(self.capture_path()))
        self.assertTrue(os.path.exists(activation))

    def test_native_decoder_is_unavailable_and_not_invoked(self):
        row, reusable, raw = sample()
        write_activation(self.root)
        self.assertEqual(self.observe(row, reusable, raw), 'captured')
        decoder = json.loads(read_bytes(self.capture_path()).decode('ascii'))['native_decoder']
        self.assertEqual(decoder['decoding'], 'not_performed')
        self.assertEqual(decoder['record_map'], 'not_accessed_by_design')
        self.assertEqual(decoder['configuration'], {'configuration': 'module_absent'})

    def test_runtime_configuration_is_read_without_initialisation(self):
        class Module(object):
            g_config = {'checksums': {}, 'bonusTypes': {}, 'allResults': object()}
        module = Module()
        self.assertEqual(diag.native_state({'common.battle_results': module}), {'configuration': 'not_initialised'})
        module.g_config = 'corrupt'
        self.assertEqual(diag.native_state({'common.battle_results': module}), {'configuration': 'unavailable'})
        module.g_config = {'checksums': {'a': 1, 'b': 2}}
        self.assertEqual(diag.native_state({'battle_results': module}),
                         {'configuration': 'initialised', 'checksums': 2})
        self.assertEqual(module.g_config, {'checksums': {'a': 1, 'b': 2}}, 'read only')
        self.assertEqual(diag.native_state({}), {'configuration': 'module_absent'})

    def test_capture_contains_only_the_whitelisted_fields(self):
        row, reusable, raw = sample(creditsReplay=REPLAY)
        write_activation(self.root)
        self.observe(row, reusable, raw)
        text = read_bytes(self.capture_path()).decode('ascii')
        document = json.loads(text)
        self.assertEqual(sorted(document), sorted(['schema', 'purpose', 'realm', 'account_id', 'arena_id',
                                                   'vehicle_id', 'battle_mode', 'stored', 'battle_time_flags',
                                                   'economy', 'packed_credit_replay', 'native_decoder', 'excluded']))
        def keys(node):
            if isinstance(node, dict):
                for key, value in node.items():
                    if key != 'excluded':          # the exclusion list documents what is NOT captured
                        yield key
                    for child in keys(value):
                        yield child
            elif isinstance(node, list):
                for item in node:
                    for child in keys(item):
                        yield child
        names = ' '.join(keys(document))
        for word in ('token', 'password', 'avatar', 'accountDBID', 'session'):
            self.assertNotIn(word, names)
        self.assertLessEqual(len(text), diag.MAX_OUTPUT_BYTES)

    def test_source_contains_no_network_or_native_entry_points(self):
        here = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src', 'python',
                            'driftkings_sessionstats', 'native', 'economic_diagnostic.py')
        source = read_bytes(here).decode('utf-8')
        for token in ('socket', 'urllib', 'httplib', 'requests', 'BigWorld', 'collectReplayRecordMap(',
                      'setBattleResultsConfig(', 'g_playerEvents', 'init()', 'import battle_results'):
            self.assertNotIn(token, source, token)


class CollectorDiagnosticTests(unittest.TestCase):
    class SpyProbe(object):
        def __init__(self, error=None):
            self.calls = []
            self.error = error

        def observe(self, row, reusable, controller):
            self.calls.append(row['arena_id'])
            if self.error is not None:
                raise self.error
            return 'spy'

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix='dss-diagnostic-col-')
        self.addCleanup(shutil.rmtree, self.root)
        enable_build(self)
        self.scheduler = Scheduler()
        self.event = Event()
        self.replaying = False
        self.history = storage.History(self.root, 'NA', 7)
        self.probe = diag.Probe(self.root, modules={})
        self.build(self.probe)

    def build(self, probe):
        self.collector = collector.BattleCollector(self.root, adapter(), self.scheduler.schedule,
                                                   self.scheduler.cancel, lambda: self.replaying,
                                                   lambda: NOW, economic_probe=probe)
        self.addCleanup(self.collector.close)
        self.collector.login('NA', 7, self.event)
        self.collector.observe_arena(1, False)

    def capture_path(self):
        return os.path.join(self.root, diag.FOLDER, diag.CAPTURE)

    def test_disabled_collection_is_unchanged(self):
        self.event(*event_args(result(1)))
        self.scheduler.run()
        self.assertEqual(len(self.history.load()), 1)
        self.assertFalse(os.path.exists(os.path.join(self.root, diag.FOLDER)))

    def test_activation_captures_the_validated_battle_and_the_commit_still_happens(self):
        write_activation(self.root)
        self.event(*event_args(result(1)))
        self.scheduler.run()
        rows = self.history.load()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['damage_dealt'], 2000)
        self.assertTrue(os.path.exists(self.capture_path()))

    def test_probe_failure_does_not_affect_the_accepted_result(self):
        self.build(self.SpyProbe(error=RuntimeError('diagnostic fault')))
        self.event(*event_args(result(1)))
        self.scheduler.run()
        self.assertEqual(len(self.history.load()), 1)

    def test_replay_is_excluded_before_the_probe_is_called(self):
        spy = self.SpyProbe()
        self.build(spy)
        self.replaying = True
        self.event(*event_args(result(1)))
        self.scheduler.run()
        self.assertEqual(spy.calls, [])
        self.assertEqual(self.history.load(), [])

    def test_capture_does_not_modify_the_authoritative_history(self):
        self.event(*event_args(result(1)))
        self.scheduler.run()
        before = tree_digest(os.path.join(self.root, 'history'))
        write_activation(self.root)
        raw = result(2)
        reusable, controller, _ = event_args(raw, 'win')
        row = adapter().normalize(reusable, controller, ('NA', '7'), NOW)
        self.assertEqual(self.probe.observe(row, reusable, controller), 'captured')
        self.assertEqual(tree_digest(os.path.join(self.root, 'history')), before)

    def test_a_second_battle_after_capture_is_not_captured(self):
        write_activation(self.root)
        self.event(*event_args(result(1)))
        first = read_bytes(self.capture_path())
        self.collector.observe_arena(2, False)
        self.event(*event_args(result(2)))
        self.scheduler.run()
        self.assertEqual(read_bytes(self.capture_path()), first)
        self.assertEqual(len(self.history.load()), 2)

    def test_realm_scope_is_enforced_in_collection(self):
        write_activation(self.root, realm='EU')
        self.event(*event_args(result(1)))
        self.scheduler.run()
        self.assertFalse(os.path.exists(self.capture_path()))
        self.assertEqual(len(self.history.load()), 1)


if __name__ == '__main__':
    unittest.main()
