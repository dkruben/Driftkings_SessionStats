"""Driftkings classification scales and colour configuration: the single authoritative source.

Python classifies; the renderer only paints the colours it receives. Thresholds are inclusive lower
bounds. A rating is classified at the precision it is displayed (WN8 and WNX: whole numbers, Win
Rate: one decimal, ratios: two decimals), so a displayed value never sits in a different band from
its classification. Rating calculations themselves are not changed here.

Configuration: the packaged default ships with the package. A valid local override at
<storage root>/config/colors.json replaces it entirely. A missing, malformed or invalid override is
ignored with a log line; the file is never rewritten. Without a valid default, classification is
disabled and values are rendered as unavailable; nothing else is affected.
"""
import importlib
import json
import math
import numbers
import os
import re

from ..core.log import LOG

try:
    STRING_TYPES = basestring
except NameError:  # Python 3
    STRING_TYPES = str

SCHEMA_VERSION = 1
DEFAULT_FILE = 'colors_default.json'
OVERRIDE = os.path.join('config', 'colors.json')
METRICS = ('wn8', 'wnx', 'win_rate', 'damage_ratio', 'kill_death_ratio')
TOP_LEVEL = ('schema_version', 'name', 'scales', 'metrics', 'result_colors', 'unavailable_color',
             'metric_unavailable_colors', 'interface')
RESULTS = ('victory', 'defeat', 'draw')
INTERFACE = ('text_primary', 'text_secondary', 'accent', 'positive', 'negative')
# Displayed precision used before classification.
PLACES = {'wn8': 0, 'wnx': 0, 'win_rate': 1, 'damage_ratio': 2, 'kill_death_ratio': 2}
RANGES = {'win_rate': (0.0, 100.0)}
# WNX follows the released Driftkings SettingsLab resolver: a valid value below the first boundary takes the first
# band (it never becomes unavailable), values past the last boundary stay in the last band, and an unavailable
# WNX uses its own neutral colour. Other metrics keep their existing behaviour.
CLAMP_LOW = ('wnx',)
HEX = re.compile(r'\A#[0-9A-Fa-f]{6}\Z')
LABEL_MAX = 32


class ConfigError(ValueError):
    pass


def _number(value):
    if not isinstance(value, numbers.Real) or isinstance(value, bool):
        return False
    try:
        return not math.isnan(value) and not math.isinf(value)
    except OverflowError:  # an integer too large for a float is not a usable rating
        return False


def _colour(value, name):
    if not isinstance(value, STRING_TYPES) or not HEX.match(value):
        raise ConfigError('invalid colour for ' + name)
    return value.upper()


def parse(doc):
    """Validate a configuration document and return the normalised form. Unknown fields are ignored."""
    if not isinstance(doc, dict):
        raise ConfigError('configuration is not an object')
    if doc.get('schema_version') != SCHEMA_VERSION:
        raise ConfigError('unsupported schema_version')
    scales = {}
    raw_scales = doc.get('scales')
    if not isinstance(raw_scales, dict) or not raw_scales:
        raise ConfigError('scales missing')
    for name, bands in raw_scales.items():
        if not isinstance(bands, list) or not bands:
            raise ConfigError('scale without bands: ' + str(name))
        parsed = []
        previous = None
        for band in bands:
            if not isinstance(band, list) or len(band) != 3:
                raise ConfigError('band must be [minimum, label, colour] in ' + str(name))
            minimum, label, colour = band
            if not _number(minimum):
                raise ConfigError('boundary is not finite in ' + str(name))
            if previous is not None and minimum <= previous:
                raise ConfigError('thresholds must be strictly increasing in ' + str(name))
            if not isinstance(label, STRING_TYPES) or not label.strip() or len(label) > LABEL_MAX:
                raise ConfigError('invalid label in ' + str(name))
            parsed.append((float(minimum), label.strip(), _colour(colour, name)))
            previous = minimum
        if parsed[0][0] != 0:
            raise ConfigError('the first boundary must be 0 in ' + str(name))
        scales[str(name)] = parsed
    raw_metrics = doc.get('metrics')
    if not isinstance(raw_metrics, dict):
        raise ConfigError('metrics missing')
    for key in raw_metrics:
        if key not in METRICS:
            raise ConfigError('unknown metric ' + str(key))
    metrics = {}
    for key in METRICS:
        if key not in raw_metrics:
            raise ConfigError('missing classification for ' + key)
        if raw_metrics[key] not in scales:
            raise ConfigError('unknown scale for ' + key)
        metrics[key] = str(raw_metrics[key])
        for minimum, _label, _colour_value in scales[metrics[key]]:
            low, high = RANGES.get(key, (None, None))
            if low is not None and not (low <= minimum <= high):
                raise ConfigError('boundary outside the valid range for ' + key)
    raw_results = doc.get('result_colors')
    if not isinstance(raw_results, dict) or set(raw_results) != set(RESULTS):
        raise ConfigError('result_colors must define victory, defeat and draw')
    results = dict((key, _colour(raw_results[key], key)) for key in RESULTS)
    raw_interface = doc.get('interface')
    if not isinstance(raw_interface, dict) or set(raw_interface) != set(INTERFACE):
        raise ConfigError('interface colours incomplete')
    interface = dict((key, _colour(raw_interface[key], key)) for key in INTERFACE)
    name = doc.get('name')
    if not isinstance(name, STRING_TYPES) or not name.strip() or len(name) > 96:
        raise ConfigError('invalid name')
    raw_unavailable = doc.get('metric_unavailable_colors', {})
    if not isinstance(raw_unavailable, dict):
        raise ConfigError('metric_unavailable_colors is not an object')
    metric_unavailable = {}
    for key, value in raw_unavailable.items():
        if key not in METRICS:
            raise ConfigError('unknown metric ' + str(key))
        metric_unavailable[key] = _colour(value, 'metric_unavailable_colors')
    return {'name': name.strip(), 'scales': scales, 'metrics': metrics, 'result_colors': results,
            'unavailable_color': _colour(doc.get('unavailable_color'), 'unavailable_color'),
            'metric_unavailable_colors': metric_unavailable, 'interface': interface}


def _read_json(path):
    with open(path, 'rb') as handle:
        return json.loads(handle.read().decode('utf-8'))


def _read_default():
    """The packaged default. The embedded copy is authoritative at run time.

    The World of Tanks client imports mods from .wotmod archives with its own importer: __file__ is not a
    readable file and __loader__ is not set, so reading a data file from the package fails there. The
    default is therefore compiled into the package as the module colors_default (generated from
    colors_default.json by tools/build_wotmod.py). The JSON file is read only when it exists next to the
    module, which is the workspace layout used by development and the test suite.
    """
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), DEFAULT_FILE)
    if os.path.isfile(path):
        return _read_json(path), 'workspace file'
    module = importlib.import_module(__name__.rsplit('.', 1)[0] + '.colors_default')
    return json.loads(module.TEXT), 'embedded module'


def load(root=None):
    """Return the validated configuration (or None) and log the outcome once."""
    if root:
        path = os.path.join(root, OVERRIDE)
        if os.path.isfile(path):
            try:
                cfg = parse(_read_json(path))
            except (IOError, ValueError, ConfigError) as error:
                LOG.warning('colour configuration override ignored (%s); packaged defaults used', type(error).__name__)
            else:
                _report('local override', cfg)
                return cfg
    try:
        document, origin = _read_default()
        cfg = parse(document)
    except (IOError, OSError, ImportError, ValueError, ConfigError) as error:
        LOG.warning('packaged colour defaults unavailable (%s); classification disabled, values stay visible',
                    type(error).__name__)
        return None
    _report('packaged default (' + origin + ')', cfg)
    return cfg


def _report(source, cfg):
    bands = sum(len(bands) for bands in cfg['scales'].values())
    LOG.info('colour configuration loaded source=%s name=%s scales=%s bands=%d classification=enabled',
             source, cfg['name'], ','.join(sorted(cfg['scales'])), bands)


def display_value(metric, value):
    """The value as displayed: rounded half-up to the displayed precision, or None when unavailable."""
    if not _number(value):
        return None
    factor = 10.0 ** PLACES[metric]
    return math.floor(value * factor + 0.5) / factor


def classify_raw(metric, value, cfg):
    """Classify an exact value (inclusive lower boundaries). Unavailable values are neutral."""
    unavailable = {'label': None, 'color': cfg.get('metric_unavailable_colors', {}).get(metric, cfg['unavailable_color'])}
    if not _number(value):
        return unavailable
    low, high = RANGES.get(metric, (None, None))
    if low is not None and not (low <= value <= high):
        return unavailable
    bands = cfg['scales'][cfg['metrics'][metric]]
    chosen = (bands[0][1], bands[0][2]) if metric in CLAMP_LOW else None
    for minimum, label, colour in bands:
        if value >= minimum:
            chosen = (label, colour)
    if chosen is None:
        return unavailable
    return {'label': chosen[0], 'color': chosen[1]}


def classify(metric, value, cfg):
    """Classify the value as displayed (the rule the interface uses)."""
    return classify_raw(metric, display_value(metric, value), cfg)


def _ratings(source, cfg, names):
    result = {}
    for name in names:
        value = source.get(name)
        if isinstance(value, dict):
            value = value.get('value')
        result[name] = classify(name, value, cfg)
    return result


def _summary(summary, cfg):
    summary['classes'] = _ratings(summary, cfg, METRICS)


def annotate(payload, cfg):
    """Attach classification metadata to a response in place. Python decides every band."""
    if cfg is None:
        return payload
    summary = payload.get('summary')
    if isinstance(summary, dict):
        _summary(summary, cfg)
    page = payload.get('page')
    if isinstance(page, dict):
        for item in page.get('items', []):
            if not isinstance(item, dict):
                continue
            if isinstance(item.get('summary'), dict):
                _summary(item['summary'], cfg)
            if 'wn8' in item or 'wnx' in item:
                item['classes'] = _ratings(item, cfg, ('wn8', 'wnx'))
    return payload


def palette(cfg):
    """The colours the renderer may use outside classification: results, unavailable and interface."""
    return {'results': dict(cfg['result_colors']), 'unavailable': cfg['unavailable_color'],
            'interface': dict(cfg['interface'])}
