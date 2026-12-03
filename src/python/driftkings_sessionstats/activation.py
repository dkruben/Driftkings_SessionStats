"""Collector activation policy (pure logic, no client imports).

Realm identity and the native capabilities are the only inputs. The realm list is a product-scope list for
runtime validation, not a permanent technical allowlist: each entry is added when its runtime validation exists.
Unknown realms are rejected and are never mapped to another realm.
"""

try:
    _TEXT = basestring  # Python 2.7 client
except NameError:  # pragma: no cover - Python 3 test runner
    _TEXT = str

# Runtime validation targets of this candidate (EU primary, NA secondary regression).
VALIDATION_REALMS = ('EU', 'NA')
# Known realms that stay disabled for this candidate: pending assessment or development-only.
DEFERRED_REALMS = ('ASIA', 'CN', 'CT')
# Native capabilities the collector needs, by name. Each is verified before activation.
REQUIRED_CAPABILITIES = (
    'BigWorld.callback', 'BigWorld.cancelCallback', 'BigWorld.player',
    'BattleReplay.isPlaying', 'constants.ARENA_BONUS_TYPE.REGULAR', 'constants.DEATH_REASON_ALIVE',
    'gui.battle_results.settings.PLAYER_TEAM_RESULT', 'PlayerEvents.onAvatarReady',
    'PlayerEvents.onServerReplayEntering', 'PlayerEvents.onServerReplayExiting',
)


def decide(realm):
    """Returns (enabled, reason). Reasons are fixed tokens for logs and tests."""
    if not isinstance(realm, _TEXT):
        return False, 'realm_unknown'
    if realm in VALIDATION_REALMS:
        return True, 'validation_realm'
    if realm in DEFERRED_REALMS:
        return False, 'realm_deferred'
    return False, 'realm_unknown'


def missing_capabilities(present):
    """``present`` maps capability name -> bool. Returns the sorted names that are missing or false."""
    return sorted(name for name in REQUIRED_CAPABILITIES if not present.get(name, False))
