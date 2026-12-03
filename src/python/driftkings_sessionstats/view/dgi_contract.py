"""Verification of the DGI public surface that SessionStats consumes.

DGI does not expose a public API version, so this module does not invent one. The surface below is the set of
names and parameters that SessionStats calls. It was checked by introspection of DGI 0.1.0-poc.15-wulf.1 and
0.1.0-poc.16 (identical for every entry). The DGI build label is returned for diagnostics only and never gates
activation. A missing element disables the optional GUI and nothing else.
"""
import importlib
import inspect

# Name of the surface this consumer requires. A label for logs, not a DGI version.
CONTRACT = 'sessionstats-dgi-surface-1'

# (module, class or function, member names that must exist)
MEMBERS = (
    ('driftkings_gameface', 'Framework', ('activate', 'register_view', 'shutdown')),
    ('driftkings_gameface.adapters.hangar_plugin', 'HangarPluginBackend', ()),
    ('driftkings_gameface.adapters.natives', 'detect_client_info', ()),
    ('driftkings_gameface.bridge', 'BridgeChannel', ('publish', 'register_command', 'attach', 'sequence')),
    ('driftkings_gameface.bridge', 'ViewSink', ('send',)),
    ('driftkings_gameface.adapters.wulf_model', 'WulfModelSink', ('send', 'send_ack')),
)
# (module, class, method or None for __init__, parameter names that must be accepted)
PARAMETERS = (
    ('driftkings_gameface', 'Framework', None, ('client', 'backends')),
    ('driftkings_gameface', 'Framework', 'register_view', ('name', 'owner', 'context', 'resource', 'transport')),
    ('driftkings_gameface', 'Framework', 'activate', ('name', 'context')),
    ('driftkings_gameface.adapters.hangar_plugin', 'HangarPluginBackend', None,
     ('component', 'plugin_url', 'configure', 'interactive')),
    ('driftkings_gameface.bridge', 'BridgeChannel', 'register_command', ('name', 'handler', 'arg_type', 'required')),
)
# Optional parameter of Framework.__init__: passed only when accepted. Newer builds ignore it.
OPTIONAL_FRAMEWORK_ARGUMENTS = ('allow_unvalidated',)
ACTIVE_STATUS = 'ACTIVE'


class Report(object):
    def __init__(self, missing, build_label):
        self.missing = tuple(missing)
        self.build_label = build_label

    @property
    def ok(self):
        return not self.missing


_argspec = getattr(inspect, 'getfullargspec', None) or inspect.getargspec  # getargspec was removed in Python 3.11


def _parameters(function):
    try:
        return tuple(_argspec(function).args)
    except TypeError:
        return None


def verify(load=importlib.import_module):
    """Checks the surface. ``load`` is injectable for tests. Never raises for a missing module."""
    missing = []
    modules = {}
    for module_name, name, members in MEMBERS:
        try:
            modules.setdefault(module_name, load(module_name))
        except ImportError:
            missing.append(module_name)
            continue
        target = getattr(modules[module_name], name, None)
        if target is None:
            missing.append('%s.%s' % (module_name, name))
            continue
        missing.extend('%s.%s' % (name, member) for member in members if not hasattr(target, member))
    for module_name, name, method, parameters in PARAMETERS:
        if module_name not in modules:
            continue
        target = getattr(modules[module_name], name, None)
        if target is None:
            continue
        if method is None:
            function = target.__init__ if isinstance(target, type) else target
        else:
            function = getattr(target, method, None)
        accepted = _parameters(function) if function is not None else None
        if accepted is None or not all(p in accepted for p in parameters):
            missing.append('%s(%s)' % (name if method is None else '%s.%s' % (name, method), ','.join(parameters)))
    if 'driftkings_gameface.injector' not in missing:
        try:
            injector = load('driftkings_gameface.injector')
            if getattr(injector, 'ACTIVE', None) != ACTIVE_STATUS:
                missing.append('injector.ACTIVE')
        except ImportError:
            missing.append('driftkings_gameface.injector')
    label = None
    try:
        label = getattr(load('driftkings_gameface.build_info'), 'BUILD_VERSION', None)
    except ImportError:
        label = None
    return Report(missing, label)


def framework_arguments(framework_class):
    """Optional keyword arguments the installed Framework accepts."""
    accepted = _parameters(framework_class.__init__) or ()
    return dict((name, True) for name in OPTIONAL_FRAMEWORK_ARGUMENTS if name in accepted)
