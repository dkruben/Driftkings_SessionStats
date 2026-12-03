"""Optional DGI Hangar transport. The collector has no DGI imports."""
import re

from ..core.log import LOG
from ..data import storage
from . import dgi_contract
from .ui_provider import OPTIONS, UIDataProvider

VIEW = 'DriftkingsSessionStats'
OWNER = 'driftkings.sessionstats'
COMPONENT = 'driftkings_sessionstats'
RESOURCE = 'mods/driftkings_sessionstats/hangar'
URL = 'coui://gui/gameface/mods/driftkings_sessionstats/hangar.js'
MAX_ENVELOPE = 64 * 1024
# Same outer format as the validated DGI bridge, with the longest permitted request ID.
_WIRE = b'{"v":1,"seq":%d,"type":"hangar.response","data":%s}'
_ERROR = re.compile(r'\A[a-z_]+\Z')


class HangarUI(object):
    def __init__(self, collector, vehicle_lookup=None):
        self.collector = collector
        self.provider = UIDataProvider(collector, vehicle_lookup)
        self.framework = None
        self._ready = {}

    def start(self):
        try:
            report = dgi_contract.verify()
            if not report.ok:
                LOG.info('SessionStats UI unavailable: DGI public surface incomplete (%s)', ', '.join(report.missing))
                self.close()
                return False
            LOG.info('SessionStats UI DGI build=%s surface=%s (diagnostic only)', report.build_label, dgi_contract.CONTRACT)
            from driftkings_gameface import Framework
            from driftkings_gameface.adapters.hangar_plugin import HangarPluginBackend
            from driftkings_gameface.adapters.natives import detect_client_info
            client = detect_client_info()
            backend = HangarPluginBackend(COMPONENT, URL, self.configure, interactive=True)
            arguments = dgi_contract.framework_arguments(Framework)
            self.framework = Framework(client, backends={'hangar_plugin': backend}, **arguments)
            self.framework.register_view(VIEW, OWNER, 'hangar', RESOURCE, transport='hangar_plugin')
            result = self.framework.activate(VIEW, 'hangar')
            if result.status != dgi_contract.ACTIVE_STATUS:
                self.close()
                LOG.info('SessionStats UI unavailable: %s', result.status)
                return False
            self.collector.on_commit = self.committed
            return True
        except ImportError:
            LOG.info('SessionStats UI unavailable: DGI missing or incomplete')
        except Exception as error:
            LOG.warning('SessionStats UI initialization failed (%s)', type(error).__name__)
        self.close()
        return False

    def _invalidate_views(self):
        for channel in list(self._ready.values()):
            try:
                channel.publish('sessionstats.invalidate', {
                    'instance_id': channel.instance_id, 'revision': str(self.provider.revision),
                    'account_available': self.provider.owner is not None})
            except Exception as error:
                LOG.warning('SessionStats UI invalidation failed (%s)', type(error).__name__)

    def context_changed(self):
        revision = self.provider.revision
        self.provider.sync_context()
        if revision != self.provider.revision:
            self._invalidate_views()

    def committed(self, owner):
        self.provider.sync_context()
        if owner is not None and owner == self.provider.owner:
            self.provider.invalidate()
            self._invalidate_views()

    def configure(self, channel, sink):
        instance = channel.instance_id
        resets = {}
        context = [None]

        def on_ready():
            sink.send_ack(storage.encode({'v': 1, 'ack': 'onReady', 'component': COMPONENT,
                                          'instance_id': instance}).decode('ascii'))
            self._ready[instance] = channel

        def bind(operation):
            def handle(args):
                self.provider.sync_context()
                if context[0] != self.provider.context:
                    resets.clear()
                    context[0] = self.provider.context
                try:
                    value = self.provider.request(operation, args, resets)
                    body = storage.encode({'request_id': 'x' * 64, 'instance_id': instance,
                                           'owner': OWNER, 'ok': True, 'value': value})
                    if len(_WIRE % (channel.sequence + 1, body)) > MAX_ENVELOPE:
                        return {'ok': False, 'error': 'response_too_large'}
                    return value
                except storage.CorruptData:
                    return {'ok': False, 'error': 'history_unavailable'}
                except ValueError as error:
                    reason = str(error)
                    return {'ok': False, 'error': reason if _ERROR.match(reason) else 'invalid_arguments'}
                except (IOError, OSError):
                    return {'ok': False, 'error': 'storage_unavailable'}
            channel.register_command('request_' + operation, handle, 'object', required=True)

        channel.register_command('onReady', on_ready)
        for operation in OPTIONS:
            bind(operation)

        def dispose():
            self._ready.pop(instance, None)
            resets.clear()

        return dispose

    def close(self):
        if self.collector.on_commit == self.committed:
            self.collector.on_commit = None
        framework, self.framework = self.framework, None
        self._ready.clear()
        self.provider.invalidate()
        if framework is not None:
            try:
                framework.shutdown()
            except Exception as error:
                LOG.warning('SessionStats UI shutdown failed (%s)', type(error).__name__)
