"""Native gui.mods entry point for the SessionStats collector (EU and NA runtime validation)."""
import os
import logging
import re
from xml.etree import ElementTree

from driftkings_sessionstats.core import activation
from driftkings_sessionstats.native.battle_adapter import BattleAdapter
from driftkings_sessionstats.native import economic_diagnostic
from driftkings_sessionstats.native import native_economics
from driftkings_sessionstats.core.collector import BattleCollector
from driftkings_sessionstats.core.log import LOG
from driftkings_sessionstats.data.models import label

_collector = None
_ui = None
_player_events = None
_native_hooks = ()
_server_replay = False
_native_logger = None
_battle_context = False


def _enable_log():
    from debug_utils import LOG_NOTE, LOG_WARNING

    class NativeLog(logging.Handler):
        def emit(self, record):
            try:
                sink = LOG_WARNING if record.levelno >= logging.WARNING else LOG_NOTE
                sink('%s %s' % (record.name, record.getMessage()))
            except Exception:
                self.handleError(record)

    handler = NativeLog(logging.INFO)
    previous = LOG.level, LOG.propagate
    LOG.addHandler(handler)
    LOG.setLevel(logging.INFO)
    LOG.propagate = False
    return handler, previous


def _guard(action):
    def call(*args):
        if _collector is not None:
            try:
                _collector.diagnostic('Lifecycle callback', 'callback=%s', action.__name__)
                action(*args)
            except Exception as error:
                LOG.warning('%s failed (%s)', action.__name__, type(error).__name__)
    return call


def _result_event(reason):
    from helpers import dependency
    from skeletons.gui.battle_results import IBattleResultsService
    try:
        service = dependency.instance(IBattleResultsService)
        event = service.onResultPosted
    except Exception as error:
        _collector.diagnostic('Results service acquisition failed', 'reason=%s error=%s',
                               reason, type(error).__name__)
        raise
    _collector.diagnostic('Results service acquired', 'service=%s event=%s reason=%s',
                           id(service), id(event), reason)
    return event, id(service)


def _storage_root(realm, cwd=None):
    cwd = cwd if cwd is not None else (os.getcwdu() if hasattr(os, 'getcwdu') else os.getcwd())
    root = os.path.realpath(cwd)
    try:
        version = ElementTree.parse(os.path.join(root, 'version.xml')).getroot()
        paths = ElementTree.parse(os.path.join(root, 'paths.xml')).getroot()
        match = re.match(r'^v?\.?([0-9]+(?:\.[0-9]+){3})(?:\s|$)',
                         (version.findtext('version') or '').strip())
        if not match or (version.findtext('meta/realm') or '').strip() != realm:
            raise ValueError('version or realm mismatch')
        active = os.path.join('mods', match.group(1))
        listed = [os.path.normcase(os.path.normpath((item.text or '').strip()))
                  for item in paths.findall('./Paths/Path')]
        if os.path.normcase(active) not in listed or not os.path.isdir(os.path.join(root, active)):
            raise ValueError('active mods directory not validated')
    except (IOError, OSError, ValueError, ElementTree.ParseError) as error:
        LOG.warning('Storage path validation failed cwd=%s realm=%s error=%s',
                    cwd, realm, type(error).__name__)
        raise
    storage_root = os.path.join(root, 'mods', 'configs', 'driftkings_sessionstats')
    LOG.info('Storage path resolved cwd=%s client_root=%s storage=%s realm=%s validated=yes',
             cwd, root, storage_root, realm)
    return storage_root


def _replay_active():
    import BattleReplay
    return _server_replay or BattleReplay.isPlaying()


def _map_name(arena_type_id):
    import ArenaType
    from helpers import i18n
    arena_type = ArenaType.g_cache.get(arena_type_id)
    if arena_type is not None:
        try:
            return label(i18n.makeString(arena_type.name), 'map_name')
        except Exception as error:
            LOG.debug('Map name unavailable (%s)', type(error).__name__)
    return None


def _attribute(module_name, path):
    value = __import__(module_name, fromlist=['_'])
    for part in path:
        value = getattr(value, part)
    return value


def _probe_capabilities():
    """Native capabilities the collector needs, checked before activation. A failed check means disabled."""
    import BigWorld
    checks = {
        'BigWorld.callback': lambda: callable(BigWorld.callback),
        'BigWorld.cancelCallback': lambda: callable(BigWorld.cancelCallback),
        'BigWorld.player': lambda: callable(BigWorld.player),
        'BattleReplay.isPlaying': lambda: callable(_attribute('BattleReplay', ('isPlaying',))),
        'constants.ARENA_BONUS_TYPE.REGULAR': lambda: _attribute('constants', ('ARENA_BONUS_TYPE', 'REGULAR')) is not None,
        'constants.DEATH_REASON_ALIVE': lambda: _attribute('constants', ('DEATH_REASON_ALIVE',)) is not None,
        'gui.battle_results.settings.PLAYER_TEAM_RESULT': lambda: all(
            _attribute('gui.battle_results.settings', ('PLAYER_TEAM_RESULT', name)) is not None
            for name in ('WIN', 'DRAW', 'DEFEAT')),
    }
    for event in ('onAvatarReady', 'onServerReplayEntering', 'onServerReplayExiting'):
        checks['PlayerEvents.' + event] = (lambda e: lambda: _attribute('PlayerEvents', ('g_playerEvents', e)) is not None)(event)
    present = {}
    for name, check in checks.items():
        try:
            present[name] = bool(check())
        except Exception:
            present[name] = False
    return present


def init():
    global _collector, _player_events, _native_hooks, _native_logger, _ui
    if _collector is not None:
        return
    try:
        import BigWorld
        from constants import CURRENT_REALM
        enabled, reason = activation.decide(CURRENT_REALM)
        if not enabled:
            LOG.info('Collector not activated realm=%s reason=%s', CURRENT_REALM, reason)
            return
        missing = activation.missing_capabilities(_probe_capabilities())
        if missing:
            LOG.warning('Collector not activated realm=%s missing=%s', CURRENT_REALM, ','.join(missing))
            return
        from constants import ARENA_BONUS_TYPE, DEATH_REASON_ALIVE
        from gui.battle_results.settings import PLAYER_TEAM_RESULT
        from PlayerEvents import g_playerEvents
        _native_logger = _enable_log()
        LOG.info("Mod init realm=%s reason=%s", CURRENT_REALM, reason)
        outcomes = {PLAYER_TEAM_RESULT.WIN: 'victory', PLAYER_TEAM_RESULT.DRAW: 'draw',
                    PLAYER_TEAM_RESULT.DEFEAT: 'defeat'}
        adapter = BattleAdapter(ARENA_BONUS_TYPE.REGULAR, DEATH_REASON_ALIVE,
                                outcomes, _map_name)
        root = _storage_root(CURRENT_REALM)
        _collector = BattleCollector(root, adapter, lambda action, delay=0: BigWorld.callback(delay, action),
                                     BigWorld.cancelCallback, _replay_active,
                                     economic_probe=economic_diagnostic.Probe(root),
                                     economic_adapter=native_economics.enrich)
        _player_events = g_playerEvents
        for name, handler in (('onAvatarReady', onAvatarReady),
                              ('onServerReplayEntering', _replay_enter),
                              ('onServerReplayExiting', _replay_exit)):
            event = getattr(g_playerEvents, name)
            event += handler
            _native_hooks += ((name, handler),)
        _collector.diagnostic('Collector initialized',
                              'client_realm=%s current_started_at=%s WNX_assistance=unavailable',
                              CURRENT_REALM, _collector.sessions.started_at)
        _guard(_account_context)('init')
    except Exception as error:
        LOG.warning('Collector initialization failed (%s)', type(error).__name__)
        fini()

    else:
        try:
            from driftkings_sessionstats.view.dgi_ui import HangarUI
            interface = HangarUI(_collector, _vehicle_metadata)
            if interface.start():
                _ui = interface
        except Exception as error:
            LOG.warning('Optional UI unavailable (%s)', type(error).__name__)


def _vehicle_metadata(vehicle_id):
    try:
        from items import vehicles
        descriptor = vehicles.getVehicleType(int(vehicle_id))
        return {'name': label(descriptor.userString, 'vehicle name'), 'tier': descriptor.level,
                'icon': getattr(descriptor, 'name', None),
                'class': next((tag for tag in ('lightTank', 'mediumTank', 'heavyTank', 'AT-SPG', 'SPG')
                               if tag in descriptor.tags), None)}
    except Exception:
        return None


def fini():
    global _collector, _player_events, _native_hooks, _server_replay, _native_logger, _battle_context, _ui
    if _collector is not None:
        _collector.diagnostic("Mod fini")
    if _ui is not None:
        _ui.close()
        _ui = None
    collector, _collector = _collector, None
    _battle_context = False
    for name, handler in _native_hooks:
        try:
            event = getattr(_player_events, name)
            event -= handler
        except Exception as error:
            LOG.warning('Failed to remove %s (%s)', name, type(error).__name__)
    _native_hooks = ()
    _player_events = None
    _server_replay = False
    if collector is not None:
        collector.close()
    if _native_logger is not None:
        handler, previous = _native_logger
        _native_logger = None
        LOG.removeHandler(handler)
        handler.close()
        LOG.setLevel(previous[0])
        LOG.propagate = previous[1]


def _account_context(reason):
    global _battle_context
    import BigWorld
    from constants import CURRENT_REALM
    player = BigWorld.player()
    account_id = getattr(player, 'databaseID', None)
    avatar = hasattr(player, 'arena')
    if not account_id or avatar:
        _collector.diagnostic('Account context unavailable', 'trigger=%s reason=%s',
                               reason, 'avatar_context' if avatar else 'no_account')
        return
    if _replay_active():
        _collector.diagnostic('Account context unavailable', 'trigger=%s reason=replay', reason)
        return
    if _battle_context:
        _collector.diagnostic('Battle context exited', 'trigger=%s context=account', reason)
        _battle_context = False
        _collector.diagnostic('Account context restored', 'trigger=%s context=account', reason)
    event, service_id = _result_event(reason)
    _collector.login(CURRENT_REALM, account_id, event, service_id, reason)
    if _ui is not None:
        _ui.context_changed()


@_guard
def onAccountBecomePlayer():
    _account_context('onAccountBecomePlayer')


@_guard
def onAccountShowGUI(_ctx):
    _account_context('onAccountShowGUI')


@_guard
def onAvatarBecomePlayer():
    global _battle_context
    _battle_context = True
    _collector.diagnostic('Battle context entered', 'context=avatar')
    # Native personality has already cleared the battle-result event manager.
    event, service_id = _result_event('onAvatarBecomePlayer')
    _collector.bind(event, service_id, 'onAvatarBecomePlayer')
    if _replay_active():
        _mark_arena(True)


@_guard
def onDisconnected():
    global _server_replay, _battle_context
    _server_replay = _battle_context = False
    _collector.logout()
    if _ui is not None:
        _ui.context_changed()


def _mark_arena(excluded):
    import BigWorld
    player = BigWorld.player()
    avatar = hasattr(player, 'arena')
    arena = getattr(player, 'arenaUniqueID', None) if avatar else None
    account = _collector.owner is not None
    context = 'avatar' if avatar else 'other' if player is not None else 'none'
    _collector.diagnostic('Avatar context inspected',
                           'player=%s context=%s arena_available=%s account_context=%s replay=%s',
                           player is not None, context, bool(arena), account, bool(excluded))
    if not arena:
        _collector.diagnostic('Arena observation skipped', 'reason=%s',
                               'missing_arena_id' if avatar else 'missing_avatar_context')
        return
    # Keep the original short circuit during replay.
    observer = None if excluded else player.isObserver()
    _collector.diagnostic('Avatar context validated', 'arena=%s observer=%s replay=%s',
                           arena, observer, bool(excluded))
    if not account and not (excluded or observer):
        _collector.diagnostic('Arena observation skipped', 'arena=%s reason=no_account', arena)
    _collector.observe_arena(arena, excluded or observer)


@_guard
def onAvatarReady():
    _mark_arena(_replay_active())


@_guard
def _replay_enter():
    global _server_replay
    _server_replay = True
    _mark_arena(True)


@_guard
def _replay_exit():
    global _server_replay
    _mark_arena(True)
    _server_replay = False
