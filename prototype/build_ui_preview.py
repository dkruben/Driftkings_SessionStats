# -*- coding: utf-8 -*-
"""Builds prototype/ui_preview.html: an offline preview of the SessionStats panel (Phase 14A, premium UI in 14C).

The page runs the real Gameface runtime files, assembled from src/gameface by tools/build_wotmod.py (the same assembly as
the package build and the harness), against a scripted stand-in for DGI. The data is
produced by the real Python read side (UIDataProvider over a temporary store with synthetic battles), so the payload
shapes, ratings, colour classes and finance values are exactly what the game would send. Nothing here is player data.

Run with Python 3 from the repository root:   python prototype\\build_ui_preview.py
Open prototype\\ui_preview.html in a browser. URL parameters for a fixed state:
    ?scenario=many|empty|one|negative|large &view=overview|vehicles|history|finance &period=current|6h|24h|7d
    &scale=0.85|1|1.25|1.5 &open=1 &carousel=single|double|none &fixedunit=1
Synthetic geometry (Phase 15C.8): the unit is scale x (window height / 1440) so a 1080p window behaves like a scaled 1440p
client; the carousel is 354 units (single row, the height measured natively at 2560x1440) or 456 units (double row, an
assumption). fixedunit=1 keeps the unit at the plain scale. Environment: DSS_PREVIEW_DIR (a folder holding an earlier
hangar.js and widget.css) and DSS_PREVIEW_OUT (output file) build the "before" preview.
The preview shows Chromium rendering, not Gameface. Vehicle filters, sorting and paging are applied by the preview
backend over the precomputed full lists; reset is simulated (data unchanged).
"""
import base64
import io
import json
import os
import random
import re
import shutil
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'src', 'python'))
sys.path.insert(0, os.path.join(ROOT, 'tests'))
sys.path.insert(0, os.path.join(ROOT, 'tools'))

import build_wotmod  # noqa: E402
from driftkings_sessionstats.view import dgi_ui
from driftkings_sessionstats.data import storage  # noqa: E402
from driftkings_sessionstats.core.collector import BattleCollector  # noqa: E402
from fixtures import record  # noqa: E402

NOW = 1796300000
HOUR = 3600
VEHICLES = [
    # id, name, tier, class, nation, expected damage (None: no WN8 reference, so no rating)
    ('101', 'Leopard 1', 10, 'mediumTank', 'germany', 1850),
    ('102', 'Object 140', 10, 'mediumTank', 'ussr', 1900),
    ('103', 'CS-63', 10, 'mediumTank', 'poland', 1760),
    ('104', u'Škoda T 56', 8, 'heavyTank', 'czech', 1340),
    ('105', 'AMX 13 105', 10, 'lightTank', 'france', 1460),
    ('106', 'E 75', 9, 'heavyTank', 'germany', 1510),
    ('107', u'Waffenträger auf Pz. IV — Winter Test Configuration', 9, 'AT-SPG', 'germany', None),
    ('108', 'M18 Hellcat', 6, 'AT-SPG', 'usa', 820),
    ('109', 'BT-5', 5, 'lightTank', 'ussr', 520),
]
MAPS = ['Prokhorovka', 'Himmelsdorf', 'Malinovka', 'Steppes', 'Redshire', 'Westfield', 'Murovanka', 'Ruinberg']


def lookup(key):
    for vehicle in VEHICLES:
        if vehicle[0] == key:
            return {'name': vehicle[1], 'tier': vehicle[2], 'class': vehicle[3], 'nation': vehicle[4]}
    return None


def battles_for(name):
    """Synthetic battles. Each scenario exercises specific states of the four views."""
    rng = random.Random({'many': 14, 'one': 3, 'negative': 8, 'large': 99, 'empty': 1}[name])
    if name == 'empty':
        return []
    if name == 'one':
        ages = [0.4]
    elif name == 'many':
        ages = [0.3 + i * 0.4 for i in range(7)] + [3.4 + i * 0.7 for i in range(6)] + \
               [8 + i * 1.9 for i in range(12)] + [34 + i * 9 for i in range(11)]
    elif name == 'negative':
        ages = [0.3 + i * 0.5 for i in range(6)] + [4 + i * 2.5 for i in range(8)] + [30 + i * 12 for i in range(6)]
    else:
        ages = [0.2 + i * 0.25 for i in range(16)] + [5 + i * 0.9 for i in range(30)] + \
               [30 + i * 2.1 for i in range(30)] + [110 + i * 1.4 for i in range(20)]
    rows = []
    for index, age in enumerate(ages):
        vehicle = VEHICLES[rng.randrange(len(VEHICLES))] if index else VEHICLES[0]
        win = rng.random() < (0.35 if name == 'negative' else 0.58)
        draw = not win and rng.random() < 0.05
        damage = rng.randrange(300, 4200 if name != 'large' else 6200)
        row = dict(arena_id=str(1796000000000000000 + index), vehicle_id=vehicle[0],
                   map_name=MAPS[rng.randrange(len(MAPS))], battle_started_at=NOW - int(age * HOUR),
                   result_received_at=NOW - int(age * HOUR) + 420,
                   result='draw' if draw else 'victory' if win else 'defeat', survived=win or rng.random() < 0.25,
                   damage_dealt=damage, damage_received=None if index % 13 == 5 else rng.randrange(0, 2600),
                   assistance_total=rng.randrange(0, 1900), kills=rng.randrange(0, 5), spotted=rng.randrange(0, 4),
                   shots=rng.randrange(12, 60), base_xp=None if index % 17 == 9 else rng.randrange(300, 1500),
                   battle_duration=rng.randrange(240, 660), lifetime=rng.randrange(120, 600))
        row['hits'] = int(row['shots'] * rng.uniform(.4, .9))
        row['penetrations'] = int(row['hits'] * rng.uniform(.5, 1.0))
        rows.append(row)
    return finance_for(name, rows, rng)


def finance_for(name, rows, rng):
    for index, row in enumerate(rows):
        scale = 9 if name == 'large' else 1
        gross = int(row['damage_dealt'] * rng.uniform(22, 36)) * scale + 12000 * scale
        repair = rng.randrange(400, 9000) * (6 if name == 'large' else 1)
        ammo = rng.choice([0, 0, 16200, 28800, 44000, 67200]) * (2 if name == 'large' else 1)
        supplies = rng.choice([0, 0, 0, 3900, 7800])
        if name == 'negative':
            ammo = rng.choice([90000, 120000, 160000, 210000])
        fields = dict(gross_credits=gross, repair_cost=repair, ammunition_cost=ammo, consumables_cost=supplies,
                      reserve_credits=gross // 10)
        if name == 'many' and index % 11 == 4:
            fields = dict(repair_cost=repair, ammunition_cost=ammo, consumables_cost=supplies)  # expenses only
        if name == 'many' and index % 19 == 7:
            fields = {}                                                                          # no financial data
        if fields.get('gross_credits') is not None and index % 8 == 2:
            fields['net_credits'] = fields['gross_credits'] - repair - ammo - supplies          # native, matching
        if name == 'many' and index == 3 and fields.get('gross_credits') is not None:
            fields['net_credits'] = fields['gross_credits'] - repair - ammo - supplies + 1500   # native mismatch
        row.update(fields)
    return rows


def import_wn8(provider, root):
    table = [dict(IDNum=int(v[0]), expDamage=float(v[5]), expFrag=1.3, expSpot=1.6, expDef=1.0, expWinRate=55.0)
             for v in VEHICLES if v[5] is not None]
    path = os.path.join(root, 'preview_wn8.json')
    with open(path, 'wb') as stream:
        stream.write(storage.encode({'data': table}))
    provider.cache.import_file('wn8', path, source='synthetic preview', table_date='2026-11-26',
                               version='2026-11-26', imported_on='2026-12-03')


def collect(name):
    root = tempfile.mkdtemp(prefix='dss-preview-')
    clock = [NOW - 3 * HOUR]           # the current session started three hours before the snapshot time
    collector = BattleCollector(root, None, None, None, lambda: False, lambda: clock[0])
    try:
        collector.owner = ('NA', '7')
        collector._store = storage.History(root, 'NA', '7')
        rows = battles_for(name)
        history = storage.History(root, 'NA', 7)
        if rows:
            history.upsert_many([record(account_id='7', **row) for row in rows])
        clock[0] = NOW
        ui = dgi_ui.HangarUI(collector, lookup)
        provider = ui.provider
        import_wn8(provider, root)
        resets = {}

        def ask(operation, **args):
            return provider.request(operation, args, resets)

        out = {'card': ask('card'), 'periods': {}}
        for period in ('current', '6h', '24h', '7d'):
            entry = {'overview': ask('overview', period=period)}
            vehicles = ask('vehicles', period=period, limit=50, sort='battles', descending=True)
            entry['vehicles'] = vehicles
            entry['vehicle'] = {}
            for item in vehicles['page']['items']:
                vehicle_id = item['vehicle']['vehicle_id']
                entry['vehicle'][vehicle_id] = ask('vehicle', period=period, vehicle_id=vehicle_id)
            entry['history'] = merged(ask, 'history_page', period)
            entry['finance'] = merged(ask, 'finance', period)
            out['periods'][period] = entry
        ui.close()
        return out
    finally:
        collector.close()
        shutil.rmtree(root, ignore_errors=True)


def merged(ask, operation, period):
    """Every page of a paged operation as one payload; the preview backend re-pages it in pages of eight."""
    first = ask(operation, period=period, limit=50)
    items = list(first['page']['items'])
    page = first['page']
    revision = first['revision']
    while page.get('next_offset') is not None:
        more = ask(operation, period=period, limit=50, offset=page['next_offset'], revision=revision)
        items.extend(more['page']['items'])
        page = more['page']
    first['page'] = {'total': len(items), 'offset': 0, 'next_offset': None, 'items': items}
    return first


TEMPLATE = u'''<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>SessionStats UI preview (Phase 14A)</title>
<style>
html { font-size: 1px }
* { box-sizing: border-box }
body { margin: 0; height: 100vh; overflow: hidden; color: #EAE6D8; font: 14rem Arial, sans-serif;
  background: radial-gradient(ellipse at 30% 40%, #4f5148, #25272a 50%, #0f1011 92%) }
#controls { position: fixed; left: 10px; top: 8px; z-index: 50; padding: 5px 9px; background: rgba(0,0,0,.65);
  border: 1px solid rgba(255,255,255,.18); font: 12px Arial, sans-serif; color: #cfcbbd }
#controls select, #controls button { font: 12px Arial; margin: 0 8px 0 3px }
#carousel { position: fixed; left: 0; right: 0; bottom: 0; height: 354rem; background: rgba(0,0,0,.55);
  border-top: 1px solid rgba(255,255,255,.12); color: #77776f; font: 12px Arial; padding: 8px 14px }
/* Synthetic mission column matched to the native 2560x1440 measurement: the SessionStats card (and the panel) top is 611, the panel's
   right edge 2185, so the column left is 2193 (8 units gap) and its bottom 603. The column's width and top are assumptions. */
#column { position: fixed; right: 67rem; top: 120rem; width: 300rem }
.card { height: 64rem; margin-bottom: 8rem; padding: 12rem; background: rgba(17,18,18,.35);
  border: 1px solid rgba(255,255,255,.16); font: 16rem Arial }
.card small { display: block; color: #a5a59b; font-size: 12rem }
#tank { position: fixed; left: 18%; top: 28%; width: 340px; height: 150px; border-radius: 8px;
  background: linear-gradient(180deg, rgba(120,125,110,.35), rgba(60,62,55,.2)); color: #77776f;
  font: 12px Arial; padding: 8px }
</style></head><body>
<div id="controls">
  Scenario <select id="scenario"><option value="many">Many battles</option><option value="one">One battle</option>
  <option value="empty">Empty session</option><option value="negative">Negative net</option>
  <option value="large">Large values</option></select>
  UI scale <select id="scale"><option>0.85</option><option selected>1</option><option>1.25</option><option>1.5</option></select>
  <span id="note">Chromium preview with synthetic data. Reset is simulated.</span>
</div>
<div id="tank">hangar vehicle (placeholder)</div>
<div id="column" class="HangarScreen_userMissions_preview">
  <div class="card">Daily Missions<small>2 / 3 completed</small></div>
  <div class="card">Bonus Mission<small>Earn base experience</small></div>
  <div class="card">Marks on Gun<small>Leopard 1 &middot; 92.38%</small></div>
  <div class="card" style="height:267rem;margin-bottom:0">Event progress<small>synthetic filler so the last member ends at 603</small></div>
</div>
<div id="carousel" data-test-id="vehicle-carousel">vehicle carousel (placeholder; synthetic height)</div>
<script id="data" type="application/json">__DATA__</script>
<script>
window.__dssCss = __CSS__;
window.__dssCssUrl = URL.createObjectURL(new Blob([window.__dssCss], {type: 'text/css'}));
</script>
<script type="module">
__HANGAR__
(async function () {
    var data = JSON.parse(document.getElementById('data').textContent);
    var params = new URLSearchParams(location.search);
    var scenarioName = params.get('scenario') || 'many';
    var revision = 1, snapshot = {present: true, resId: 1, payload: null, ack: null}, watcher = null;
    var instance = 'preview#1', PAGE = 8;
    function scenario() { return data[scenarioName]; }
    function copy(value) { return JSON.parse(JSON.stringify(value)); }
    function push(type, body) {
        snapshot = Object.assign({}, snapshot, {payload: JSON.stringify({v: 1, type: type, data: body})});
        if (watcher) { watcher(snapshot); }
    }
    function invalidate() {
        revision += 1;
        push('sessionstats.invalidate', {instance_id: instance, revision: String(revision), account_available: true});
    }
    function pageOf(payload, items, offset, limit) {
        var out = copy(payload);
        out.page = {total: items.length, offset: offset, next_offset: offset + limit < items.length ? offset + limit : null,
            items: items.slice(offset, offset + limit)};
        return out;
    }
    function sortValue(item, key) {
        var s = item.summary || {}, v = item.vehicle || {};
        if (key === 'name') { return String(v.name || '').toLowerCase(); }
        if (key === 'tier') { return v.tier; }
        if (key === 'wn8' || key === 'wnx') { return s[key] ? s[key].value : null; }
        return s[key];
    }
    function vehiclesFor(period, a) {
        var base = scenario().periods[period].vehicles, items = base.page.items.filter(function (item) {
            var v = item.vehicle || {};
            if (a.search && String(v.name || '').toLowerCase().indexOf(String(a.search).toLowerCase()) < 0) { return false; }
            if (a.tier !== undefined && v.tier !== a.tier) { return false; }
            if (a.vehicle_class && v.class !== a.vehicle_class) { return false; }
            return true;
        });
        var key = a.sort || 'battles', sign = a.descending === false ? -1 : 1;
        items.sort(function (x, y) {
            var l = sortValue(x, key), r = sortValue(y, key);
            if (l === null || l === undefined) { return (r === null || r === undefined) ? 0 : 1; }
            if (r === null || r === undefined) { return -1; }
            return l < r ? sign : l > r ? -sign : 0;
        });
        return pageOf(base, items, a.offset || 0, a.limit || PAGE);
    }
    function respond(request) {
        var a = request.args || {}, period = a.period || 'current', sc = scenario(), entry = sc.periods[period], value;
        if (request.operation === 'card') { value = copy(sc.card); }
        else if (request.operation === 'overview') { value = copy(entry.overview); }
        else if (request.operation === 'vehicles') { value = vehiclesFor(period, a); }
        else if (request.operation === 'vehicle') { value = copy(entry.vehicle[a.vehicle_id]); }
        else if (request.operation === 'history_page') {
            value = pageOf(entry.history, entry.history.page.items, a.offset || 0, a.limit || PAGE);
        } else if (request.operation === 'finance') {
            value = pageOf(entry.finance, entry.finance.page.items, a.offset || 0, a.limit || PAGE);
        } else if (request.operation === 'reset') {
            value = copy(sc.card);
        } else { value = {ok: false, error: 'invalid_request'}; }
        if (value && value.revision !== undefined) { value.revision = String(revision); }
        setTimeout(function () {
            push('hangar.response', {instance_id: instance, request_id: request.request_id, ok: true, value: value});
        }, 0);
    }
    var source = {
        command: function (name, argument) {
            if (name === 'onReady') {
                snapshot = Object.assign({}, snapshot, {ack: JSON.stringify({v: 1, ack: 'onReady',
                    component: 'driftkings_sessionstats', instance_id: instance})});
            } else if (name === 'onRequest') { respond(JSON.parse(argument.request)); }
            return true;
        },
        watch: function (callback) { watcher = callback; callback(snapshot); },
        read: function () { return snapshot; },
        dispose: function () {}
    };
    window.DGI = {engineModel: {createModelSource: function () { return source; }}};

    function setScale(value) {
        var base = params.get('fixedunit') === '1' ? 1 : window.innerHeight / 1440;
        document.documentElement.style.fontSize = (value * base) + 'px';
        window.dispatchEvent(new Event('resize'));
    }
    (function () {
        var mode = params.get('carousel'), box = document.getElementById('carousel');
        if (mode === 'none') { box.style.display = 'none'; }
        if (mode === 'double') { box.style.height = '456rem'; }
        window.addEventListener('resize', function () { if (params.get('fixedunit') !== '1') { setScaleQuiet(); } });
        function setScaleQuiet() {
            var next = (parseFloat(document.getElementById('scale').value) * window.innerHeight / 1440) + 'px';
            if (document.documentElement.style.fontSize !== next) { document.documentElement.style.fontSize = next; }
        }
    }());
    var scaleSelect = document.getElementById('scale'), scenarioSelect = document.getElementById('scenario');
    scaleSelect.value = params.get('scale') || '1';
    scenarioSelect.value = scenarioName;
    setScale(scaleSelect.value);
    scaleSelect.onchange = function () { setScale(scaleSelect.value); };
    scenarioSelect.onchange = function () { scenarioName = scenarioSelect.value; invalidate(); };

    var plugin = await window.__dssPlugin.plugin();
    await plugin.init();
    function byClass(name) { return Array.prototype.slice.call(document.querySelectorAll('.' + name)); }
    function click(node) { if (node) { node.dispatchEvent(new MouseEvent('click', {bubbles: true})); } }
    function later(ms, fn) { setTimeout(fn, ms); }
    if (params.get('open') === '1' || params.get('view')) {
        later(150, function () {
            click(document.querySelector('.dss-widget'));
            var view = params.get('view'), period = params.get('period');
            later(150, function () {
                if (period) {
                    var wanted = {current: 'Current Session', '6h': '6H', '24h': '24H', '7d': '7D'}[period];
                    click(byClass('dss-period').filter(function (n) { return n.textContent === wanted; })[0]);
                }
                if (view) {
                    var label = {overview: 'Overview', vehicles: 'Vehicles', history: 'History', finance: 'Finance'}[view];
                    later(150, function () {
                        click(byClass('dss-area').filter(function (n) { return n.textContent === label; })[0]);
                    });
                }
            });
        });
    }
}());
</script>
<script>
// Optional diagnostic (?measure=1): lists every clipped label, value, cell or tab as JSON in #dss-measure.
if (new URLSearchParams(location.search).get('measure')) {
    var report = function () {
        var out = [], nodes = document.querySelectorAll('.dss-panel .dss-cell, .dss-panel .dss-label, .dss-panel .dss-value, .dss-panel .dss-area, .dss-panel .dss-expense-label, .dss-panel .dss-hero-note, .dss-panel .dss-sort, .dss-panel .dss-vehicle, .dss-panel .dss-coverage-text');
        Array.prototype.forEach.call(nodes, function (node) {
            if (node.scrollWidth > node.clientWidth + 1) { out.push({cls: node.className, text: node.textContent, scroll: node.scrollWidth, client: node.clientWidth}); }
        });
        var pre = document.getElementById('dss-measure');
        if (!pre) {
            pre = document.createElement('pre');
            pre.id = 'dss-measure';
            pre.style.cssText = 'position:fixed;left:8px;bottom:90px;margin:0;padding:6px 10px;background:#000;color:#ff6;font:12px monospace;z-index:99;max-width:1100px;white-space:pre-wrap';
            document.body.appendChild(pre);
        }
        pre.textContent = 'MEASURE checked=' + nodes.length + ' clipped=' + out.length + String.fromCharCode(10) + out.map(function (item) {
            return item.text + '  [' + item.scroll + '>' + item.client + '] ' + item.cls;
        }).join(String.fromCharCode(10));
    };
    setInterval(report, 600);
}
// Optional (?geom=1): prints the synthetic panel geometry (Chromium rects, in pixels and units) as JSON in #dss-geom and in
// document.title, and draws it in the page. Synthetic preview geometry; not a native measurement.
if (new URLSearchParams(location.search).get('geom')) {
    var geom = function () {
        var rect = function (node) {
            if (!node || node.getBoundingClientRect().width === 0) { return null; }
            var r = node.getBoundingClientRect();
            return {l: Math.round(r.left), t: Math.round(r.top), r: Math.round(r.right), b: Math.round(r.bottom), w: Math.round(r.width), h: Math.round(r.height)};
        };
        var panel = document.querySelector('.dss-panel'), car = document.getElementById('carousel'), col = document.getElementById('column');
        var content = document.querySelector('.dss-content'), unit = parseFloat(getComputedStyle(document.documentElement).fontSize);
        var p = panel && getComputedStyle(panel).display !== 'none' ? rect(panel) : null, c = getComputedStyle(car).display === 'none' ? null : rect(car);
        var wide = null;
        if (content) { wide = Array.prototype.slice.call(content.querySelectorAll('.dss-list, .dss-row')).reduce(function (m, n) { return Math.max(m, n.scrollWidth - n.clientWidth); }, 0); }
        var out = {viewport: [innerWidth, innerHeight], unit: Math.round(unit * 1000) / 1000, panel: p, carousel: c, column: rect(col),
            panelUnits: p ? [Math.round(p.w / unit), Math.round(p.h / unit)] : null,
            carouselClearancePx: p && c ? c.t - p.b : null,
            missionClearancePx: p && rect(col) ? rect(col).l - p.r : null,
            contentOverflowY: content ? content.scrollHeight - content.clientHeight : null, contentOverflowX: wide,
            state: panel ? panel.getAttribute('data-dss-panel') : null, mode: panel ? panel.getAttribute('data-dss-geometry') : null};
        var pre = document.getElementById('dss-geom');
        if (!pre) {
            pre = document.createElement('pre');
            pre.id = 'dss-geom';
            pre.style.cssText = 'position:fixed;left:8px;top:44px;margin:0;padding:4px 8px;background:#000;color:#9f9;font:12px monospace;z-index:99;max-width:1200px;white-space:pre-wrap';
            document.body.appendChild(pre);
        }
        pre.textContent = JSON.stringify(out);
        document.title = JSON.stringify(out);
    };
    setInterval(geom, 500);
}
// Optional (?scroll=N): scrolls the panel content once the view has rendered, to show lower sections in a screenshot.
if (new URLSearchParams(location.search).get('scroll')) {
    setTimeout(function () {
        var box = document.querySelector('.dss-content');
        if (box) { box.scrollTop = parseInt(new URLSearchParams(location.search).get('scroll'), 10); }
    }, 2500);
}
</script></body></html>
'''


def inline_images(css):
    """Replaces every packaged image URL in the stylesheet with a data URI of the very same source PNG.

    The game loads these files from coui:// paths inside the package; the offline page has no such scheme, so the same bytes
    (build_wotmod.gui_asset_bytes) are embedded instead. Font URLs are left as they are (the preview falls back to a system
    font). Nothing is fetched from the network."""
    prefix = 'coui://' + build_wotmod.GAMEFACE_ARCHIVE

    def swap(match):
        rel = build_wotmod.GAMEFACE_ARCHIVE + match.group(1)
        if rel not in build_wotmod.GUI_IMAGES:
            raise SystemExit('stylesheet references an image that is not in the inventory: ' + rel)
        return "url('data:image/png;base64,%s')" % base64.b64encode(build_wotmod.gui_asset_bytes(rel)).decode('ascii')

    out = re.sub(r"url\('" + re.escape(prefix) + r"(assets/[^']+)'\)", swap, css)
    if prefix + 'assets/' in out:
        raise SystemExit('an image url was not inlined')
    return out


def build():
    scenarios = {}
    for name in ('many', 'one', 'empty', 'negative', 'large'):
        scenarios[name] = collect(name)
    # The same assembled runtime files as the package build and the harness (tools/build_wotmod.py).
    earlier = os.environ.get('DSS_PREVIEW_DIR')
    if earlier:
        with io.open(os.path.join(earlier, 'hangar.js'), encoding='utf-8', newline='') as stream:
            script = stream.read()
        with io.open(os.path.join(earlier, 'widget.css'), encoding='utf-8', newline='') as stream:
            css = inline_images(stream.read())
    else:
        script = build_wotmod.assemble_gameface(build_wotmod.GAMEFACE_ARCHIVE + 'hangar.js').decode('utf-8')
        css = inline_images(build_wotmod.assemble_gameface(build_wotmod.GAMEFACE_ARCHIVE + 'widget.css').decode('utf-8'))
    # The renderer is shipped as a module with `export default`; the preview needs the plugin object and a stylesheet
    # URL it can load outside the game, and nothing else is changed.
    assert script.count('export default {') == 1
    script = script.replace('export default {', 'window.__dssPlugin = {')
    marker = "var cssURL = 'coui://gui/gameface/mods/driftkings_sessionstats/widget.css';"
    assert script.count(marker) == 1
    script = script.replace(marker, 'var cssURL = window.__dssCssUrl;')
    payload = json.dumps(scenarios, separators=(',', ':'), ensure_ascii=False).replace('<', '\\u003c')
    page = (TEMPLATE.replace('__DATA__', payload).replace('__CSS__', json.dumps(css))
            .replace('__HANGAR__', script))
    target = os.environ.get('DSS_PREVIEW_OUT') or os.path.join(ROOT, 'prototype', 'ui_preview.html')
    with io.open(target, 'w', encoding='utf-8', newline='\n') as stream:
        stream.write(page)
    print('wrote %s (%d bytes)' % (target, os.path.getsize(target)))


if __name__ == '__main__':
    build()
