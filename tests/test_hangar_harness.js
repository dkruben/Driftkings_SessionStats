'use strict';

// Simulated Gameface tests: a minimal DOM and timer queue stand in for the client.
// They do not prove native Gameface behaviour; that requires the manual runtime procedure.

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

// The renderer under test is the assembled runtime file, produced by the same assembler as the package build
// (tools/build_wotmod.py assemble), never a second copy of the fragment order. Set DSS_PYTHON to choose the interpreter.
const os = require('node:os');
const childProcess = require('node:child_process');
function assembleGameface() {
    const out = fs.mkdtempSync(path.join(os.tmpdir(), 'dss-gameface-'));
    process.on('exit', () => { try { fs.rmSync(out, { recursive: true, force: true }); } catch (ignore) { /* best effort */ } });
    const tool = path.join(__dirname, '../tools/build_wotmod.py');
    const candidates = process.env.DSS_PYTHON ? [[process.env.DSS_PYTHON, []]]
        : [['python', []], ['py', ['-3']], ['python3', []], ['py', ['-2.7']]];
    let failure = 'no Python interpreter found';
    for (const [command, prefix] of candidates) {
        const run = childProcess.spawnSync(command, prefix.concat(['-B', tool, 'assemble', '--output-dir', out]), { encoding: 'utf8' });
        if (run.status === 0) {
            return { script: fs.readFileSync(path.join(out, 'hangar.js'), 'utf8'), css: fs.readFileSync(path.join(out, 'widget.css'), 'utf8') };
        }
        failure = command + ': ' + (run.error ? run.error.message : run.stderr || run.stdout);
    }
    throw new Error('could not assemble the Gameface sources (' + failure + ')');
}
const GAMEFACE = assembleGameface();
const SCRIPT = GAMEFACE.script;
const URL_MODULE = 'data:text/javascript;base64,' + Buffer.from(SCRIPT).toString('base64');
const MARKER = 'driftkings_sessionstats';
const COLUMN = 'HangarScreen_userMissions_fixture';
const INSTANCE = 'hangar#4';
const ELLIPSIS = '…';

class FakeElement {
    constructor(env, tag) {
        this.env = env;
        this.tagName = tag.toUpperCase();
        this.children = [];
        this.parentNode = null;
        this.style = {};
        this.attributes = {};
        this.listeners = {};
        this.className = '';
        this.textContent = '';
        this.title = '';
        this.box = null;
    }
    get firstChild() { return this.children[0] || null; }
    appendChild(child) {
        if (child.parentNode) { child.parentNode.removeChild(child); }
        child.parentNode = this;
        this.children.push(child);
        if (this.env.resourceTags.indexOf(child.tagName) >= 0) { this.env.loadResource(child); }
        return child;
    }
    removeChild(child) {
        const index = this.children.indexOf(child);
        if (index >= 0) { this.children.splice(index, 1); }
        child.parentNode = null;
        return child;
    }
    contains(node) {
        for (let current = node; current; current = current.parentNode) {
            if (current === this) { return true; }
        }
        return false;
    }
    setAttribute(name, value) { this.attributes[name] = String(value); }
    getAttribute(name) { return name in this.attributes ? this.attributes[name] : null; }
    addEventListener(type, callback) { (this.listeners[type] = this.listeners[type] || []).push(callback); }
    removeEventListener(type, callback) {
        const list = this.listeners[type] || [];
        const index = list.indexOf(callback);
        if (index >= 0) { list.splice(index, 1); }
    }
    getBoundingClientRect() { return this.box || { left: 0, top: 0, right: 0, bottom: 0, width: 0, height: 0 }; }
}

function box(left, top, width, height) {
    return { left, top, width, height, right: left + width, bottom: top + height };
}

function matchesSimple(element, selector) {
    let match = /^\[class\*="([^"]+)"\]$/.exec(selector);
    if (match) { return element.className.indexOf(match[1]) >= 0; }
    match = /^\.([\w-]+)$/.exec(selector);
    if (match) { return element.className.split(' ').indexOf(match[1]) >= 0; }
    match = /^\[([\w-]+)="([^"]+)"\]$/.exec(selector);
    if (match) { return element.getAttribute(match[1]) === match[2]; }   // Phase 15C.8: the carousel's semantic attributes
    throw new Error('unsupported selector: ' + selector);
}

function queryAll(root, selector) {
    const simples = selector.split(',').map(part => part.trim()), found = [];
    (function walk(node) {
        node.children.forEach(child => {
            if (simples.some(simple => matchesSimple(child, simple))) { found.push(child); }
            walk(child);
        });
    })(root);
    return found;
}

function createEnv() {
    const timers = [];
    let clock = 0, nextId = 1;
    const env = { timers, failing: [], resourceTags: ['LINK', 'SCRIPT'], logs: [], rootFontSize: '16px' };
    env.setTimeout = (callback, delay) => {
        const id = nextId++;
        timers.push({ id, due: clock + (delay || 0), callback });
        return id;
    };
    env.clearTimeout = id => {
        const index = timers.findIndex(timer => timer.id === id);
        if (index >= 0) { timers.splice(index, 1); }
    };
    env.advance = ms => {
        const target = clock + ms;
        for (;;) {
            let next = null;
            timers.forEach(timer => {
                if (timer.due <= target && (!next || timer.due < next.due ||
                        (timer.due === next.due && timer.id < next.id))) { next = timer; }
            });
            if (!next) { break; }
            timers.splice(timers.indexOf(next), 1);
            clock = next.due;
            next.callback();
        }
        clock = target;
    };
    env.loadResource = node => env.setTimeout(() => {
        const handler = env.failing.indexOf(node.tagName) >= 0 ? node.onerror : node.onload;
        if (handler) { handler(); }
    }, 0);

    const documentTarget = new FakeElement(env, 'document');
    const windowTarget = new FakeElement(env, 'window');
    const doc = {
        head: new FakeElement(env, 'head'),
        body: new FakeElement(env, 'body'),
        documentElement: new FakeElement(env, 'html')
    };
    doc.createElement = tag => new FakeElement(env, tag);
    doc.createElementNS = (namespace, tag) => {
        const node = new FakeElement(env, tag);
        node.namespaceURI = namespace;
        return node;
    };
    doc.querySelector = selector => queryAll(doc.body, selector)[0] || null;
    doc.querySelectorAll = selector => queryAll(doc.body, selector);
    doc.addEventListener = (type, callback) => documentTarget.addEventListener(type, callback);
    doc.removeEventListener = (type, callback) => documentTarget.removeEventListener(type, callback);
    env.document = doc;
    env.listeners = { window: windowTarget, document: documentTarget };
    env.window = {
        document: doc, innerWidth: 1920, innerHeight: 1080,
        console: { warn() {}, log(message) { env.logs.push(message); } },
        setTimeout: env.setTimeout, clearTimeout: env.clearTimeout,
        addEventListener: (type, callback) => windowTarget.addEventListener(type, callback),
        removeEventListener: (type, callback) => windowTarget.removeEventListener(type, callback),
        getComputedStyle(element) {
            const style = element.style;
            return {
                display: style.display || 'block', visibility: style.visibility || 'visible',
                opacity: style.opacity || '1', fontSize: element === doc.documentElement ? env.rootFontSize : ''
            };
        }
    };
    return env;
}

function addColumn(env, members, width) {
    const column = env.document.createElement('div');
    column.className = COLUMN;
    column.box = box(1500, 200, width, 600);
    env.document.body.appendChild(column);
    members.forEach(rect => {
        const member = env.document.createElement('div');
        member.box = rect;
        column.appendChild(member);
    });
    return column;
}

function addMarks(env, rect) {
    const marks = env.document.createElement('div');
    marks.className = 'dk-moe';
    marks.box = rect;
    env.document.body.appendChild(marks);
    return marks;
}

// Phase 15C.8: the native vehicle carousel as the placement code finds it (a semantic data-test-id on a wide lower strip).
function addCarousel(env, rect, attributes) {
    const carousel = env.document.createElement('div');
    carousel.className = 'Page_carousel_fixture';
    carousel.setAttribute('data-test-id', 'vehicle-carousel');
    Object.keys(attributes || {}).forEach(name => carousel.setAttribute(name, attributes[name]));
    carousel.box = rect;
    env.document.body.appendChild(carousel);
    return carousel;
}

async function mount(options) {
    const settings = options || {};
    const env = createEnv();
    const doc = env.document;
    const state = { instance: INSTANCE };
    const calls = [];
    let snapshot = { present: true, resId: 1, payload: null, ack: null };
    let watcher = null, disposals = 0;
    const source = {
        command(name, argument) {
            calls.push({ name, argument });
            if (name === 'onReady') {
                snapshot = Object.assign({}, snapshot, {
                    ack: JSON.stringify({ v: 1, ack: 'onReady', component: MARKER, instance_id: state.instance })
                });
            }
            return true;
        },
        watch(callback) { watcher = callback; callback(snapshot); },
        read() { return snapshot; },
        dispose() { disposals += 1; }
    };
    if (settings.dgi !== false) {
        env.window.DGI = { engineModel: { createModelSource() { return source; } } };
    } else {
        env.failing.push('SCRIPT');
    }
    if (settings.setup) { settings.setup(env); }
    // Every fixture has a carousel unless it opts out (carousel: false) or placed its own: the adaptive geometry needs one.
    if (settings.carousel !== false && !env.document.querySelector('[data-test-id="vehicle-carousel"]')) {
        addCarousel(env, box(0, 1000, 1920, 80));
    }
    global.window = env.window;
    const { default: plugin } = await import(URL_MODULE);
    const lifecycle = await plugin.plugin();
    const starting = lifecycle.init();
    env.advance(0);
    await starting;

    const part = name => doc.querySelector('.' + name);
    const requests = () => calls.filter(call => call.name === 'onRequest')
        .map(call => JSON.parse(call.argument.request));
    const push = (type, data) => {
        snapshot = Object.assign({}, snapshot, { payload: JSON.stringify({ v: 1, type, data }) });
        watcher(snapshot);
    };
    return {
        env, doc, calls, lifecycle, requests, part, push,
        disposals: () => disposals,
        status: () => part('dss-status').textContent,
        rating: () => part('dss-rating').textContent,
        label: () => part('dss-rating-label'),
        root: () => doc.querySelector('.dss-widget'),
        invalidate(revision, available) {
            push('sessionstats.invalidate', { instance_id: state.instance, revision: String(revision),
                account_available: available !== false });
        },
        respond(request, value, ok, instance) {
            push('hangar.response', { instance_id: instance || state.instance, request_id: request.request_id,
                ok: ok !== false, value: value });
        },
        click(name) {
            (part(name).listeners.click || []).slice().forEach(callback => callback({ stopPropagation() {} }));
        },
        changeInstance(id, resId) {
            state.instance = id;
            snapshot = Object.assign({}, snapshot, { resId });
            watcher(snapshot);
        }
    };
}

function summary(battles, winRate, wn8) {
    return { battles, win_rate: winRate, wn8 };
}

function card(overrides) {
    return Object.assign({
        revision: '1', as_of: 1700000000,
        session: { type: 'current', started_at: 1699990000, generated_at: 1699990000 },
        summary: summary(4, 25, { value: 1694.96, eligible_battles: 4, total_battles: 4, coverage: 1 }),
        ratings: { wn8: 'available', wnx: 'assistance_unavailable' },
        periods: ['current', '6h', '24h', '7d']
    }, overrides);
}

const tests = [];
function test(name, body) { tests.push({ name, body }); }

test('initial state is loading and requests the current card after the handshake', async () => {
    const h = await mount();
    assert.equal(h.status(), 'Loading' + ELLIPSIS);
    assert.equal(h.rating(), '—');
    assert.deepEqual(h.calls.map(call => call.name), ['onReady', 'onRequest']);
    const [request] = h.requests();
    assert.equal(request.operation, 'card');
    assert.equal(request.instance_id, INSTANCE);
    assert.deepEqual(request.args, { period: 'current' });
    assert.match(request.request_id, /^card-\d+$/);
});

test('valid card response renders battles, win rate and rounded WN8', async () => {
    const h = await mount({ setup: env => addColumn(env, [box(1500, 200, 300, 200)], 300) });
    h.respond(h.requests()[0], card());
    assert.equal(h.status(), '4 battles · 25.0% WR');
    assert.equal(h.rating(), '1695');
    assert.equal(h.label().textContent, 'WN8*');
    assert.equal(h.label().title, '');
    h.env.advance(0);
    assert.equal(h.env.timers.length, 0, 'no pending timer after a settled response and layout');
    assert.equal(h.root().style.display, 'flex');
});

test('empty current session shows no battles and no invented values', async () => {
    const h = await mount();
    h.respond(h.requests()[0], card({ summary: summary(0, null, { value: null, eligible_battles: 0,
        total_battles: 0, coverage: null }) }));
    assert.equal(h.status(), 'No battles this session');
    assert.equal(h.rating(), '—');
});

test('missing ratings keep WN8 unavailable', async () => {
    const h = await mount();
    h.respond(h.requests()[0], card({ summary: summary(4, 25, { value: null, eligible_battles: 0,
        total_battles: 4, coverage: 0 }) }));
    assert.equal(h.status(), '4 battles · 25.0% WR');
    assert.equal(h.rating(), '—');
    assert.equal(h.label().title, 'WN8 unavailable');
});

test('partial WN8 coverage shows eligible over total battles', async () => {
    const h = await mount();
    h.respond(h.requests()[0], card({ summary: summary(4, 25, { value: 1500.4, eligible_battles: 3,
        total_battles: 4, coverage: 0.75 }) }));
    assert.equal(h.rating(), '1500');
    assert.equal(h.label().textContent, 'WN8* 3/4');
});

test('error response shows a recoverable state and retry sends exactly one new request', async () => {
    const h = await mount();
    h.respond(h.requests()[0], null, false);
    assert.equal(h.status(), 'Data unavailable');
    assert.equal(h.part('dss-retry').style.display, 'block');
    assert.equal(h.requests().length, 1, 'no automatic polling after a failure');
    h.click('dss-retry');
    assert.equal(h.status(), 'Loading' + ELLIPSIS);
    assert.equal(h.requests().length, 2);
});

test('timeout shows a recoverable error and a late response is ignored', async () => {
    const h = await mount();
    const request = h.requests()[0];
    h.env.advance(4000);
    assert.equal(h.status(), 'Data unavailable');
    assert.equal(h.requests().length, 1);
    h.respond(request, card());
    assert.equal(h.status(), 'Data unavailable');
});

test('invalidation after a commit requests refreshed data and renders the new revision', async () => {
    const h = await mount();
    h.respond(h.requests()[0], card());
    h.invalidate(2);
    const requests = h.requests();
    assert.equal(requests.length, 2);
    assert.notEqual(requests[0].request_id, requests[1].request_id);
    h.respond(requests[1], card({ revision: '2', summary: summary(5, 40, { value: 1500, eligible_battles: 5,
        total_battles: 5, coverage: 1 }) }));
    assert.equal(h.status(), '5 battles · 40.0% WR');
    assert.equal(h.rating(), '1500');
});

test('invalidations during a pending request coalesce and stale responses are rejected', async () => {
    const h = await mount();
    h.invalidate(2);
    h.invalidate(3);
    h.invalidate(2);
    assert.equal(h.requests().length, 1, 'no second request while one is pending');
    h.respond(h.requests()[0], card({ revision: '1' }));
    assert.equal(h.requests().length, 2, 'latest revision is requested once the pending one settles');
    assert.equal(h.status(), 'Loading' + ELLIPSIS);
    h.respond(h.requests()[1], card({ revision: '2' }));
    assert.equal(h.requests().length, 3, 'a response older than revision 3 is superseded');
    assert.equal(h.status(), 'Loading' + ELLIPSIS);
    h.respond(h.requests()[2], card({ revision: '3', summary: summary(6, 50, null) }));
    assert.equal(h.status(), '6 battles · 50.0% WR');
    assert.equal(h.requests().length, 3);
});

test('invalidation from another account hides the widget without requesting data', async () => {
    const h = await mount({ setup: env => addColumn(env, [box(1500, 200, 300, 200)], 300) });
    h.env.advance(0);
    assert.equal(h.root().style.display, 'flex');
    h.invalidate(2, false);
    assert.equal(h.root().style.display, 'none');
    assert.equal(h.requests().length, 1);
});

test('instance recreation performs a new handshake and ignores responses from the old instance', async () => {
    const h = await mount();
    const oldRequest = h.requests()[0];
    h.changeInstance('hangar#9', 2);
    assert.deepEqual(h.calls.map(call => call.name), ['onReady', 'onRequest', 'onReady', 'onRequest']);
    const fresh = h.requests()[1];
    assert.equal(fresh.instance_id, 'hangar#9');
    h.respond(oldRequest, card(), true, INSTANCE);
    assert.equal(h.status(), 'Loading' + ELLIPSIS);
    h.respond(fresh, card());
    assert.equal(h.status(), '4 battles · 25.0% WR');
});

test('disposal removes DOM, listeners, timers and subscriptions and blocks later callbacks', async () => {
    const h = await mount();
    const search = h.part('dss-search');
    assert.equal(search.listeners.input.length, 1);
    const retry = h.part('dss-retry');
    assert.equal(retry.listeners.click.length, 1);
    assert.equal(h.env.listeners.window.listeners.resize.length, 1);
    await h.lifecycle.destroy();
    assert.equal(h.root(), null);
    assert.equal(search.listeners.input.length, 0, 'Phase 17.8: the search input listener is removed on disposal');
    assert.equal(retry.listeners.click.length, 0);
    assert.equal(h.env.listeners.window.listeners.resize.length, 0);
    assert.equal(h.env.listeners.document.listeners.transitionend.length, 0);
    assert.equal(h.env.timers.length, 0);
    assert.equal(h.disposals(), 1);
    const count = h.calls.length;
    h.invalidate(9);
    assert.equal(h.calls.length, count);
});

test('Phase 17.8: repeated mount and disposal leaves no widget listener behind', async () => {
    for (let n = 0; n < 3; n++) {
        const h = await mount();
        const search = h.part('dss-search');
        assert.equal(search.listeners.input.length, 1);
        await h.lifecycle.destroy();
        assert.equal(search.listeners.input.length, 0);
        assert.equal(h.part('dss-retry'), null);
        assert.equal(h.env.listeners.window.listeners.resize.length, 0);
        assert.equal(h.env.timers.length, 0);
    }
});

test('recreated view after disposal mounts exactly one widget', async () => {
    const first = await mount();
    await first.lifecycle.destroy();
    const second = await mount();
    assert.equal(second.doc.body.children.filter(node => node.className === 'dss-widget').length, 1);
});

test('widget sits below the native mission column when no Marks on Gun is present', async () => {
    const h = await mount({ setup: env => addColumn(env, [box(1500, 200, 300, 200), box(1500, 400, 300, 100)], 300) });
    h.env.advance(0);
    assert.equal(h.root().style.display, 'flex');
    assert.equal(h.root().style.top, '508px');
    assert.equal(h.root().style.left, '1500px');
    assert.equal(h.root().style.width, '300px');
});

test('widget stacks below a visible Marks on Gun card and returns when it is hidden', async () => {
    let marks = null;
    const h = await mount({ setup: env => {
        addColumn(env, [box(1500, 200, 300, 200), box(1500, 400, 300, 100)], 300);
        marks = addMarks(env, box(1500, 510, 300, 64));
    } });
    h.env.advance(0);
    assert.equal(h.root().style.top, '582px');
    marks.style.display = 'none';
    h.env.listeners.window.listeners.resize.forEach(callback => callback());
    h.env.advance(0);
    assert.equal(h.root().style.top, '508px');
});

test('insufficient width or a missing native column hides the widget', async () => {
    const narrow = await mount({ setup: env => addColumn(env, [box(1500, 200, 300, 200)], 200) });
    narrow.env.advance(0);
    assert.equal(narrow.root().style.display, 'none');
    const missing = await mount();
    missing.env.advance(0);
    assert.equal(missing.root().style.display, 'none');
});

test('absent DGI leaves no widget and no stylesheet while the backend remains untouched', async () => {
    const h = await mount({ dgi: false });
    assert.equal(h.root(), null);
    assert.equal(h.doc.head.children.length, 0);
    assert.deepEqual(h.calls, []);
});

test('initial mount without an anchor is hidden with a reason, then recovers when the anchor appears', async () => {
    const h = await mount();
    h.env.advance(0);
    assert.equal(h.root().style.display, 'none');
    assert.equal(h.root().getAttribute('data-dss-reason'), 'anchor_missing');
    assert.equal(h.env.timers.length, 2, 'one bounded retry plus the card request timeout are pending');
    addColumn(h.env, [box(1500, 200, 300, 200)], 300);
    h.env.advance(250);
    assert.equal(h.root().style.display, 'flex');
    assert.equal(h.root().getAttribute('data-dss-reason'), 'placed');
});

test('an anchor with zero width recovers once the native layout settles', async () => {
    let column = null;
    const h = await mount({ setup: env => { column = addColumn(env, [box(1500, 200, 300, 200)], 0); } });
    h.env.advance(0);
    assert.equal(h.root().getAttribute('data-dss-reason'), 'anchor_not_visible');
    column.box = box(1500, 200, 300, 600);
    h.env.advance(250);
    assert.equal(h.root().style.display, 'flex');
});

test('temporarily hidden native members hide the widget and it returns when they are shown', async () => {
    let members = [];
    const h = await mount({ setup: env => {
        const column = addColumn(env, [box(1500, 200, 300, 200), box(1500, 400, 300, 100)], 300);
        members = column.children;
        members.forEach(member => { member.style.opacity = '0'; });
    } });
    h.env.advance(0);
    assert.equal(h.root().getAttribute('data-dss-reason'), 'anchor_not_visible');
    members.forEach(member => { member.style.opacity = '1'; });
    h.env.advance(250);
    assert.equal(h.root().style.top, '508px');
});

test('vertical space is measured against the viewport height (exact fit accepted, one unit short rejected)', async () => {
    const h = await mount({ setup: env => addColumn(env, [box(1500, 200, 300, 200), box(1500, 400, 300, 100)], 300) });
    h.env.window.innerHeight = 572;
    h.env.advance(0);
    h.env.listeners.window.listeners.resize.forEach(callback => callback());
    h.env.advance(0);
    assert.equal(h.root().style.display, 'flex');
    h.env.window.innerHeight = 571;
    h.env.listeners.window.listeners.resize.forEach(callback => callback());
    h.env.advance(0);
    assert.equal(h.root().getAttribute('data-dss-reason'), 'height_insufficient');
    assert.equal(h.root().style.display, 'none');
});

test('UI scale: a larger root font size raises the minimum width proportionally', async () => {
    const h = await mount({ setup: env => { env.rootFontSize = '24px'; addColumn(env, [box(1500, 200, 300, 200)], 300); } });
    h.env.advance(0);
    // unit 24 / 16 = 1.5, so the minimum width is 307.5 and the 300-wide column is too narrow.
    assert.equal(h.root().getAttribute('data-dss-reason'), 'width_insufficient');
    assert.equal(h.root().style.display, 'none');
});

test('width threshold boundary: exactly the minimum width is accepted, just below is rejected', async () => {
    const exact = await mount({ setup: env => addColumn(env, [box(1500, 200, 205, 200)], 205) });
    exact.env.advance(0);
    assert.equal(exact.root().getAttribute('data-dss-reason'), 'placed');
    const below = await mount({ setup: env => addColumn(env, [box(1500, 200, 204.9, 200)], 204.9) });
    below.env.advance(0);
    assert.equal(below.root().getAttribute('data-dss-reason'), 'width_insufficient');
});

test('the visibility reason is logged once per change and the retry budget is bounded', async () => {
    const h = await mount();
    h.env.advance(0);
    for (let i = 0; i < 50; i++) { h.env.advance(250); }
    const lines = h.env.logs.filter(line => line.indexOf('visibility=anchor_missing') >= 0);
    assert.equal(lines.length, 1, 'no log spam while the reason is unchanged');
    assert.equal(h.env.timers.length, 0, 'retries stop after the bounded budget');
    assert.equal(h.root().getAttribute('data-dss-reason'), 'anchor_missing');
});

test('disposal cancels a pending anchor retry', async () => {
    const h = await mount();
    h.env.advance(0);
    assert.equal(h.env.timers.length, 2, 'retry and request timeout');
    await h.lifecycle.destroy();
    assert.equal(h.env.timers.length, 0);
});

test('an empty Current Session does not hide a placed widget; account unavailability is a separate reason', async () => {
    const h = await mount({ setup: env => addColumn(env, [box(1500, 200, 300, 200)], 300) });
    h.env.advance(0);
    h.respond(h.requests()[0], card({ summary: summary(0, null, { value: null, eligible_battles: 0,
        total_battles: 0, coverage: null }) }));
    h.env.advance(0);
    assert.equal(h.root().style.display, 'flex');
    assert.equal(h.root().getAttribute('data-dss-reason'), 'placed');
    h.invalidate(5, false);
    assert.equal(h.root().getAttribute('data-dss-reason'), 'account_unavailable');
    assert.equal(h.root().style.display, 'none');
});

test('a rejected card response is logged with its reason and does not hide a placed widget', async () => {
    const h = await mount({ setup: env => addColumn(env, [box(1500, 200, 300, 200)], 300) });
    h.env.advance(0);
    h.respond(h.requests()[0], { summary: {} }, true);
    assert.ok(h.env.logs.some(line => line.indexOf('card rejected reason=invalid_response') >= 0));
    assert.equal(h.root().getAttribute('data-dss-reason'), 'placed');
});

// ---- Phase 4D: floating panel (simulated DOM; not Gameface measurements) ----------------------
function clickNode(node) {
    (node.listeners.click || []).slice().forEach(callback => callback({ stopPropagation() {} }));
}
function nodesWith(h, cls) { return queryAll(h.doc.body, '.' + cls); }
function nodeByText(h, cls, text) {
    const found = nodesWith(h, cls).filter(node => node.textContent === text);
    assert.ok(found.length > 0, 'no ' + cls + ' with text ' + text);
    return found[0];
}
function textOf(node) {
    let out = node.textContent || '';
    node.children.forEach(child => { out += ' ' + textOf(child); });
    return out;
}
function panelOf(h) { return h.doc.querySelector('.dss-panel'); }
function content(h) { return h.doc.querySelector('.dss-content'); }
function last(h) { const all = h.requests(); return all[all.length - 1]; }
function operations(h) { return h.requests().map(request => request.operation); }

function addColumnAt(env, left, width, members) {
    const column = env.document.createElement('div');
    column.className = COLUMN;
    column.box = box(left, 200, width, 600);
    env.document.body.appendChild(column);
    members.forEach(rect => {
        const member = env.document.createElement('div');
        member.box = rect;
        column.appendChild(member);
    });
    return column;
}

async function openHarness(setup) {
    const h = await mount({ setup: setup || (env => addColumn(env, [box(1500, 200, 300, 200), box(1500, 400, 300, 100)], 300)) });
    h.env.advance(0);
    h.respond(h.requests()[0], card());
    h.env.advance(0);
    return h;
}

function overviewValue(summary, revision) {
    return { revision: revision || '1', as_of: 1700000000,
        session: { type: 'current', started_at: 1699990000, generated_at: 1699990000 }, summary };
}
function pageValue(items, total, offset, nextOffset, revision) {
    return { revision: revision || '1', as_of: 1700000000,
        session: { type: 'current', started_at: 1699990000, generated_at: 1699990000 },
        page: { total, offset, next_offset: nextOffset, items } };
}
function vehicleItem(id, name, battles) {
    return { vehicle: { vehicle_id: id, name, tier: 3, class: 'lightTank', nation: 'ussr' },
        summary: { battles, win_rate: 50, average_damage_dealt: 1000, damage_ratio: 1.1,
            wn8: { value: 1500, eligible_battles: battles, total_battles: battles }, wnx: { value: null },
            average_base_xp: 500 } };
}
const FULL_SUMMARY = { battles: 4, victories: 1, draws: 0, defeats: 3, win_rate: 25,
    damage_dealt: 3070, damage_received: 1640, average_damage_dealt: 768, damage_ratio: 1.87,
    assistance_total: 800, combined_damage: 3870, kills: 3, average_kills: 0.75, kill_death_ratio: 0.75,
    survival_rate: 0, spotted: 2, average_spotted: 0.5, base_xp: 1380, average_base_xp: 345,
    hit_rate: 50, penetration_rate: 75,
    wn8: { value: 1694.96, eligible_battles: 4, total_battles: 4, coverage: 1 }, wnx: { value: null } };

test('widget click opens the panel to the left of the card; the close control hides it', async () => {
    const h = await openHarness();
    assert.equal(panelOf(h).style.display, 'none');
    clickNode(h.part('dss-widget'));
    const panel = panelOf(h);
    assert.equal(panel.style.display, 'flex');
    assert.equal(panel.style.width, '900px', 'preferred adaptive width');
    assert.equal(panel.style.left, '592px', 'right edge sits 8 units left of the card');
    assert.equal(panel.style.height, '600px', 'preferred adaptive height');
    assert.equal(panel.style.top, '388px', 'grew upward so the bottom keeps 12 units above the carousel (1000 - 12 - 600)');
    assert.equal(panel.getAttribute('data-dss-geometry'), 'adaptive');
    assert.equal(h.part('dss-widget').getAttribute('aria-expanded'), 'true');
    assert.equal(last(h).operation, 'overview');
    assert.deepEqual(last(h).args, { period: 'current' });
    clickNode(h.part('dss-close'));
    assert.equal(panelOf(h).style.display, 'none');
});

test('overview renders Python values and keeps unavailable values as unavailable', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue(FULL_SUMMARY));
    const text = textOf(content(h));
    assert.ok(text.indexOf('3 070') >= 0, 'total damage dealt');
    assert.ok(text.indexOf('25.0%') >= 0, 'win rate');
    assert.ok(text.indexOf('WNX unavailable') >= 0 || text.indexOf('—') >= 0);
    assert.ok(text.indexOf('WN8* covers 4/4 battles') < 0, 'coverage no longer repeated in the overview');
    assert.ok(textOf(h.doc.querySelector('.dss-footer')).indexOf('WN8* 4/4 battles') >= 0, 'one coverage indicator, in the footer');
});

test('an empty period shows the empty message and dashes, never zeros', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue({ battles: 0, victories: 0, draws: 0, defeats: 0, win_rate: null,
        wn8: { value: null, eligible_battles: 0, total_battles: 0, coverage: null }, wnx: { value: null } }));
    const text = textOf(content(h));
    assert.ok(text.indexOf('No battles in this period.') >= 0);
    assert.ok(text.indexOf('0.0%') < 0, 'a null win rate is not shown as zero');
});

test('tab navigation requests vehicles, then history, and renders history with string arena identifiers', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue(FULL_SUMMARY));
    clickNode(nodeByText(h, 'dss-area', 'Vehicles'));
    assert.equal(last(h).operation, 'vehicles');
    assert.deepEqual(last(h).args, { period: 'current', offset: 0, limit: 8, sort: 'battles', descending: true });
    h.respond(last(h), pageValue([vehicleItem('23041', 'BT-5', 2)], 1, 0, null));
    assert.ok(textOf(content(h)).indexOf('BT-5') >= 0);
    clickNode(nodeByText(h, 'dss-area', 'History'));
    assert.equal(last(h).operation, 'history_page');
    h.respond(last(h), pageValue([{ arena_id: '2316573449927845100', vehicle_id: '23041',
        battle_started_at: 1796007148, map_name: 'Ruinberg', result: 'victory', damage_dealt: 1255,
        assistance_total: 0, kills: 1, base_xp: 101, wn8: { value: 3000 }, wnx: { value: null },
        vehicle: { name: 'BT-5' } }], 1, 0, null));
    const text = textOf(content(h));
    assert.ok(text.indexOf('Victory') >= 0 && text.indexOf('Ruinberg') >= 0);
});

test('rapid navigation sends only the newest wanted query', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    clickNode(nodeByText(h, 'dss-area', 'Vehicles'));
    clickNode(nodeByText(h, 'dss-area', 'History'));
    assert.deepEqual(operations(h), ['card', 'overview'], 'one request in flight at a time');
    h.respond(h.requests()[1], overviewValue(FULL_SUMMARY));
    assert.deepEqual(operations(h), ['card', 'overview', 'history_page'], 'the obsolete vehicles query is never sent');
});

test('a late response to a timed-out panel request is ignored and retry sends a new request', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    const first = last(h);
    h.env.advance(4000);
    assert.ok(textOf(content(h)).indexOf('Request failed') >= 0);
    h.respond(first, overviewValue(FULL_SUMMARY));
    assert.ok(textOf(content(h)).indexOf('3 070') < 0, 'late response not rendered');
    clickNode(h.doc.querySelector('.dss-retry-action'));
    assert.equal(h.requests().length, 3);
    assert.equal(last(h).operation, 'overview');
});

test('search is debounced and sends the trimmed search argument', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue(FULL_SUMMARY));
    clickNode(nodeByText(h, 'dss-area', 'Vehicles'));
    h.respond(last(h), pageValue([], 0, 0, null));
    const input = h.doc.querySelector('.dss-search');
    input.value = '  lei ';
    input.listeners.input.forEach(callback => callback({}));
    h.env.advance(100);
    assert.equal(last(h).operation, 'vehicles', 'no search request during the debounce');
    const before = h.requests().length;
    h.env.advance(300);
    assert.equal(h.requests().length, before + 1);
    assert.equal(last(h).args.search, 'lei');
    assert.equal(last(h).args.offset, 0);
});

test('tier and class filters are sent to Python', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue(FULL_SUMMARY));
    clickNode(nodeByText(h, 'dss-area', 'Vehicles'));
    h.respond(last(h), pageValue([], 0, 0, null));
    clickNode(nodeByText(h, 'dss-filter', 'Tier: All'));
    assert.equal(last(h).args.tier, 1);
    h.respond(last(h), pageValue([], 0, 0, null));
    clickNode(nodeByText(h, 'dss-filter', 'Class: All'));
    assert.equal(last(h).args.vehicle_class, 'lightTank');
    assert.equal(last(h).args.tier, 1);
});

test('sorting toggles direction for the same column and is requested from Python', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue(FULL_SUMMARY));
    clickNode(nodeByText(h, 'dss-area', 'Vehicles'));
    h.respond(last(h), pageValue([vehicleItem('23041', 'BT-5', 2)], 1, 0, null));
    clickNode(nodeByText(h, 'dss-sort', 'Battles v'));
    assert.equal(last(h).args.sort, 'battles');
    assert.equal(last(h).args.descending, false);
    h.respond(last(h), pageValue([vehicleItem('23041', 'BT-5', 2)], 1, 0, null));
    clickNode(nodeByText(h, 'dss-sort', 'WR'));
    assert.equal(last(h).args.sort, 'win_rate');
    assert.equal(last(h).args.descending, true);
});

test('pagination passes the page revision; a stale page restarts at the first page', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue(FULL_SUMMARY));
    clickNode(nodeByText(h, 'dss-area', 'Vehicles'));
    h.respond(last(h), pageValue([vehicleItem('1', 'A', 1)], 12, 0, 8, '1'));
    clickNode(nodeByText(h, 'dss-page', 'Next'));
    assert.equal(last(h).args.offset, 8);
    assert.equal(last(h).args.revision, '1');
    h.respond(last(h), { ok: false, error: 'stale_revision' });
    assert.equal(last(h).args.offset, 0);
    assert.equal(last(h).args.revision, undefined);
});

test('vehicle details request the vehicle and show missing metadata gracefully', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue(FULL_SUMMARY));
    clickNode(nodeByText(h, 'dss-area', 'Vehicles'));
    h.respond(last(h), pageValue([vehicleItem('23041', 'BT-5', 2)], 1, 0, null));
    clickNode(nodeByText(h, 'dss-vehicle', 'BT-5'));
    assert.equal(last(h).operation, 'vehicle');
    assert.equal(last(h).args.vehicle_id, '23041');
    h.respond(last(h), { revision: '1', as_of: 1700000000,
        session: { type: 'current', started_at: 1, generated_at: 1 },
        vehicle: { vehicle_id: '23041', name: null, tier: null, class: null, nation: null },
        summary: { battles: 2, victories: 1, draws: 0, defeats: 1, win_rate: 50,
            wn8: { value: null, eligible_battles: 0, total_battles: 2 }, wnx: { value: null } } });
    const text = textOf(content(h));
    assert.ok(text.indexOf('Vehicle 23041') >= 0);
    assert.ok(text.indexOf('metadata unavailable') >= 0);
    clickNode(nodeByText(h, 'dss-back', 'Back to vehicles'));
    assert.equal(last(h).operation, 'vehicles');
});

test('reset requires explicit confirmation and retries reuse the same request id', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue(FULL_SUMMARY));
    const count = h.requests().length;
    clickNode(nodeByText(h, 'dss-reset', 'Reset current session'));
    assert.equal(h.requests().length, count, 'no reset without confirmation');
    assert.equal(h.doc.querySelector('.dss-confirm').style.display, 'flex');
    clickNode(nodeByText(h, 'dss-confirm-cancel', 'Cancel'));
    assert.equal(h.doc.querySelector('.dss-confirm').style.display, 'none');
    clickNode(nodeByText(h, 'dss-reset', 'Reset current session'));
    clickNode(nodeByText(h, 'dss-confirm-go', 'Reset session'));
    const sent = last(h);
    assert.equal(sent.operation, 'reset');
    assert.equal(sent.args.confirmed, true);
    assert.equal(sent.args.revision, '1');
    assert.ok(/^reset-/.test(sent.args.request_id));
    h.env.advance(4000);
    assert.ok(h.doc.querySelector('.dss-notice') !== null);
    clickNode(nodeByText(h, 'dss-retry-action', 'Retry reset'));
    assert.equal(last(h).operation, 'reset');
    assert.equal(last(h).args.request_id, sent.args.request_id, 'same id on retry');
});

test('a successful reset refreshes the panel and then the card', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue(FULL_SUMMARY));
    clickNode(nodeByText(h, 'dss-reset', 'Reset current session'));
    clickNode(nodeByText(h, 'dss-confirm-go', 'Reset session'));
    h.respond(last(h), { revision: '2', as_of: 1700000001,
        session: { type: 'current', started_at: 1700000001, generated_at: 1700000001 } });
    assert.equal(last(h).operation, 'overview');
    h.respond(last(h), overviewValue(Object.assign({}, FULL_SUMMARY, { battles: 0 }), '2'));
    assert.equal(last(h).operation, 'card');
});

test('an invalidation while the panel is open refetches the panel first, then the card', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue(FULL_SUMMARY));
    const count = h.requests().length;
    h.invalidate(5);
    assert.equal(h.requests().length, count + 1);
    assert.equal(last(h).operation, 'overview');
    h.respond(last(h), overviewValue(FULL_SUMMARY, '5'));
    assert.equal(last(h).operation, 'card');
});

test('disposal removes the panel and cancels pending work', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    await h.lifecycle.destroy();
    assert.equal(h.doc.querySelector('.dss-panel'), null);
    assert.equal(h.env.timers.length, 0);
    const count = h.calls.length;
    h.invalidate(9);
    assert.equal(h.calls.length, count);
});

test('a card too close to the left edge keeps the panel closed with an explicit reason', async () => {
    const h = await openHarness(env => addColumnAt(env, 400, 300, [box(400, 200, 300, 200)]));
    clickNode(h.part('dss-widget'));
    assert.equal(panelOf(h).style.display, 'none');
    assert.equal(panelOf(h).getAttribute('data-dss-panel'), 'space_insufficient');
});

test('Marks on Gun coexistence: the panel stays left of the card and clear of the Marks card', async () => {
    let marks = null;
    const h = await openHarness(env => {
        addColumn(env, [box(1500, 200, 300, 200), box(1500, 400, 300, 100)], 300);
        marks = addMarks(env, box(1500, 510, 300, 64));
    });
    clickNode(h.part('dss-widget'));
    const panel = panelOf(h);
    const panelRight = parseFloat(panel.style.left) + parseFloat(panel.style.width);
    assert.ok(panelRight < 1500, 'no horizontal overlap with the card column');
    assert.equal(panelRight, 1492, 'the 8 unit gap to the mission column is kept');
    assert.equal(h.part('dss-widget').style.top, '582px');
    assert.ok(marks.box.left >= panelRight);
});

test('viewport resize recalculates the panel height within the viewport', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.env.window.innerHeight = 400;
    h.env.listeners.window.listeners.resize.forEach(callback => callback());
    h.env.advance(0);
    assert.equal(panelOf(h).style.display, 'none', 'too little height: hidden, not squeezed');
    assert.equal(h.root().getAttribute('data-dss-reason'), 'height_insufficient', 'the card itself no longer fits');
    h.env.window.innerHeight = 600;
    h.env.listeners.window.listeners.resize.forEach(callback => callback());
    h.env.advance(0);
    assert.equal(panelOf(h).style.display, 'flex', 'the panel grows upward instead of being hidden');
    assert.equal(panelOf(h).style.top, '200px', 'never above the mission column top');
    assert.equal(panelOf(h).style.height, '392px', 'bounded by the viewport bottom margin (600 - 8) and the column top');
    h.env.window.innerHeight = 1080;
    h.env.listeners.window.listeners.resize.forEach(callback => callback());
    h.env.advance(0);
    assert.equal(panelOf(h).style.height, '600px', 'back to the preferred height');
});

test('the history empty state is explicit', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue(FULL_SUMMARY));
    clickNode(nodeByText(h, 'dss-area', 'History'));
    h.respond(last(h), pageValue([], 0, 0, null));
    assert.ok(textOf(content(h)).indexOf('No battles in this period.') >= 0);
});

// ---- Phase 4E: layout regression (static checks on the shipped CSS and renderer; not Gameface measurements)
function panelCss() {
    const css = GAMEFACE.css;
    return css.slice(css.indexOf('.dss-panel {'));
}
function ruleBody(css, selector) {
    const start = css.indexOf(selector);
    assert.ok(start >= 0, 'missing rule ' + selector);
    return css.slice(start, css.indexOf('}', start));
}
test('layout: the panel uses rem only, so em padding cannot compound inside sized controls', async () => {
    const css = panelCss();
    const offenders = css.match(/[0-9.]+em/g) || [];
    assert.deepEqual(offenders, [], 'em units found in the panel section');
});
test('layout: session and tab controls have explicit single-line heights and a nowrap row', async () => {
    const css = panelCss();
    const control = ruleBody(css, '.dss-period, .dss-area, .dss-reset');
    assert.ok(/height: 22rem/.test(control) && /white-space: nowrap/.test(control));
    const row = ruleBody(css, '.dss-periods, .dss-areas, .dss-toolbar {');
    assert.ok(/flex-wrap: nowrap/.test(row));
});
test('layout: the panel is a flex column; only the content region scrolls; no inline font-size', async () => {
    const css = panelCss();
    assert.ok(/flex-direction: column/.test(ruleBody(css, '.dss-panel {')));
    const scroll = ruleBody(css, '.dss-content {');
    assert.ok(/overflow-y: auto/.test(scroll) && /min-height: 0/.test(scroll) && /flex: 1 1 auto/.test(scroll));
    const script = SCRIPT;
    assert.ok(script.indexOf('panel.style.fontSize') < 0, 'renderer must not set panel font size');
    assert.ok(script.indexOf("panel.style.display = 'flex'") >= 0);
    assert.ok(script.indexOf('<table') < 0 && script.indexOf("'table'") < 0, 'no HTML table layout');
});


function countTag(node, tag) {
    let total = node.tagName === tag ? 1 : 0;
    node.children.forEach(child => { total += countTag(child, tag); });
    return total;
}

// ---- Phase 4E: native layout reconstruction. Simulated DOM checks; NOT Gameface measurements.
test('shared columns: each vehicle header cell and its row cells use the same width and count', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue(FULL_SUMMARY));
    clickNode(nodeByText(h, 'dss-area', 'Vehicles'));
    h.respond(last(h), pageValue([vehicleItem('23041', 'BT-5', 2), vehicleItem('7', 'Leopard 1', 3)], 2, 0, null));
    const list = h.doc.querySelector('.dss-list');
    const head = list.children[0];
    const rows = list.children.slice(1);
    assert.equal(rows.length, 2);
    rows.forEach(row => {
        assert.equal(row.children.length, head.children.length, 'same column count');
        row.children.forEach((node, index) => {
            assert.equal(node.style.width, head.children[index].style.width, 'column ' + index + ' width matches');
        });
    });
    assert.equal(textOf(head).indexOf('Vehicle') >= 0, true);
});

test('horizontal rows: vehicle and history lists are flex rows of cells, never table markup', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue(FULL_SUMMARY));
    clickNode(nodeByText(h, 'dss-area', 'History'));
    h.respond(last(h), pageValue([{ arena_id: '1', vehicle_id: '23041', battle_started_at: 1796007148,
        map_name: 'Ruinberg', result: 'defeat', damage_dealt: 300, assistance_total: 0, kills: 0, base_xp: 10,
        wn8: { value: 1500 }, wnx: { value: null }, vehicle: { name: 'BT-5' } }], 1, 0, null));
    const rows = queryAll(h.doc.body, '.dss-row');
    assert.ok(rows.length >= 2);
    rows.forEach(row => assert.ok(/dss-row/.test(row.className)));
    assert.equal(countTag(h.doc.body, 'TABLE'), 0);
    assert.equal(countTag(h.doc.body, 'TR'), 0);
    assert.equal(countTag(h.doc.body, 'TD'), 0);
});

test('overview groups: one headline row of four values, then four-cell statistic rows', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue(FULL_SUMMARY));
    const headline = queryAll(h.doc.body, '.dss-headline');
    assert.equal(headline.length, 1);
    assert.equal(headline[0].children.length, 4, 'Battles, Win rate, WN8, WNX on one row');
    const groups = queryAll(h.doc.body, '.dss-stats').filter(node => node.className.indexOf('dss-headline') < 0);
    assert.equal(groups.length, 4);
    groups.forEach(group => assert.equal(group.children.length, 4));
});

test('footer separation: pagination sits outside the scrolling content, above the footer', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue(FULL_SUMMARY));
    clickNode(nodeByText(h, 'dss-area', 'Vehicles'));
    h.respond(last(h), pageValue([vehicleItem('1', 'A', 1)], 12, 0, 8, '1'));
    const panel = panelOf(h);
    const pagerBar = h.doc.querySelector('.dss-pagerbar');
    const content = h.doc.querySelector('.dss-content');
    const footer = h.doc.querySelector('.dss-footer');
    assert.equal(pagerBar.parentNode, panel);
    assert.ok(!content.contains(pagerBar), 'pager never inside the scrolling region');
    assert.ok(panel.children.indexOf(pagerBar) < panel.children.indexOf(footer));
    assert.ok(panel.children.indexOf(content) < panel.children.indexOf(pagerBar));
});

test('bounded content height: the panel height is capped and never exceeds the viewport below the card', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    const height = parseFloat(panelOf(h).style.height), top = parseFloat(panelOf(h).style.top);
    assert.ok(top + height <= 1000 - 12, 'the panel ends above the carousel');
    assert.ok(top + height <= 1080 - 8 && top >= 8, 'the panel stays inside the viewport');
    assert.equal(panelOf(h).style.display, 'flex');
});

test('row interaction: clicking a vehicle row opens its detail, like the name control', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue(FULL_SUMMARY));
    clickNode(nodeByText(h, 'dss-area', 'Vehicles'));
    h.respond(last(h), pageValue([vehicleItem('23041', 'BT-5', 2)], 1, 0, null));
    const row = queryAll(h.doc.body, '.dss-row-body')[0];
    clickNode(row);
    assert.equal(last(h).operation, 'vehicle');
    assert.equal(last(h).args.vehicle_id, '23041');
});

test('missing values in rows render as dashes, not zeros', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue(FULL_SUMMARY));
    clickNode(nodeByText(h, 'dss-area', 'Vehicles'));
    h.respond(last(h), pageValue([{ vehicle: { vehicle_id: '5', name: null, tier: null },
        summary: { battles: 1, win_rate: null, average_damage_dealt: null, damage_ratio: null,
            wn8: { value: null }, wnx: { value: null }, average_base_xp: null } }], 1, 0, null));
    const text = textOf(h.doc.querySelector('.dss-list'));
    assert.ok(text.indexOf('\u2014') >= 0);
    assert.ok(text.indexOf('0.0%') < 0);
});


// ---- Phase 4E / ui.3: rating colours. Python classifies; the renderer only paints what it receives.
// Simulated DOM tests. The classes and palette below are fixtures shaped like the Python output.
const PALETTE = {results: {victory: '#91BD70', defeat: '#CE766B', draw: '#B4B2A7'},
    unavailable: '#77776F', interface: {accent: '#D98219'}};
function cls(label, color) { return {label, color}; }
const COLOURED_SUMMARY = Object.assign({}, FULL_SUMMARY, {
    battles: 8, victories: 2, draws: 0, defeats: 6, win_rate: 25.0, damage_ratio: 2.04, kill_death_ratio: 1.71,
    wn8: {value: 2009, eligible_battles: 8, total_battles: 8}, wnx: {value: null, eligible_battles: 0, total_battles: 8},
    classes: {wn8: cls('Great', '#3972C6'), wnx: cls(null, '#77776F'), win_rate: cls('Very Bad', '#930D0D'),
        damage_ratio: cls('Exceptional', '#D042F3'), kill_death_ratio: cls('Very Good', '#02C9B3')}
});
function withPalette(value) { return Object.assign({}, value, {colors: PALETTE}); }
function valueNodeAfter(h, label) {
    const stats = queryAll(h.doc.body, '.dss-stat');
    const found = stats.filter(stat => stat.children[0] && stat.children[0].textContent === label);
    assert.ok(found.length > 0, 'no statistic ' + label);
    return found[0].children[1];
}

test('colours: overview values use the classifications Python sent (7D fixture)', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), withPalette(overviewValue(COLOURED_SUMMARY)));
    assert.equal(valueNodeAfter(h, 'WN8*').style.color, '#3972C6');
    assert.equal(valueNodeAfter(h, 'Win rate').style.color, '#be6e6e');   // Phase 17.1: the dark classification #930D0D is lifted (same hue) for the ring label
    assert.equal(valueNodeAfter(h, 'Damage ratio').style.color, '#D042F3');
    assert.equal(valueNodeAfter(h, 'Kill/death').style.color, '#02C9B3');
    assert.equal(valueNodeAfter(h, 'WNX').style.color, '#77776F', 'WNX unavailable stays neutral');
});

test('colours: a genuine 0% win rate is the lowest band, while unavailable stays neutral', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), withPalette(overviewValue(Object.assign({}, COLOURED_SUMMARY, {battles: 3, win_rate: 0,
        classes: {win_rate: cls('Very Bad', '#930D0D'), wn8: cls(null, '#77776F'), wnx: cls(null, '#77776F'),
            damage_ratio: cls(null, '#77776F'), kill_death_ratio: cls(null, '#77776F')}}))));
    assert.equal(valueNodeAfter(h, 'Win rate').style.color, '#be6e6e');   // Phase 17.1: the dark classification #930D0D is lifted (same hue) for the ring label
    assert.equal(valueNodeAfter(h, 'Damage ratio').style.color, '#77776F');
});

test('colours: result colours come from the palette and the result bar; rows are not coloured as a whole', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), withPalette(overviewValue(COLOURED_SUMMARY)));
    const legend = queryAll(h.doc.body, '.dss-legend')[0];
    assert.equal(legend.children[0].style.color, '#91BD70');
    assert.equal(legend.children[2].style.color, '#CE766B');
    const segments = queryAll(h.doc.body, '.dss-seg-win');
    assert.equal(segments[0].style.background, '#91BD70');
    clickNode(nodeByText(h, 'dss-area', 'History'));
    h.respond(last(h), withPalette(pageValue([{ arena_id: '5', vehicle_id: '23041', battle_started_at: 1796007148,
        map_name: 'Ruinberg', result: 'victory', damage_dealt: 1255, assistance_total: 0, kills: 1, base_xp: 101,
        wn8: {value: 2999}, wnx: {value: null}, vehicle: {name: 'BT-5'},
        classes: {wn8: cls('Super Unicum', '#D042F3'), wnx: cls(null, '#77776F')} }], 1, 0, null)));
    const rows = queryAll(h.doc.body, '.dss-row-body');
    assert.equal(rows[0].style.color, undefined, 'the whole row is not coloured by WN8');
    assert.equal(rows[0].children[3].style.color, '#91BD70', 'victory colour is independent of the rating');
    assert.equal(rows[0].children[8].style.color, '#D042F3');
    assert.equal(rows[0].children[9].style.color, '#77776F');
});

test('colours: vehicle metrics use the same classifications; the widget rating uses the card WN8 band', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), withPalette(overviewValue(COLOURED_SUMMARY)));
    clickNode(nodeByText(h, 'dss-area', 'Vehicles'));
    const item = vehicleItem('23041', 'BT-5', 8);
    item.summary.classes = {wn8: cls('Great', '#3972C6'), wnx: cls(null, '#77776F'),
        win_rate: cls('Very Bad', '#930D0D'), damage_ratio: cls('Exceptional', '#D042F3')};
    h.respond(last(h), withPalette(pageValue([item], 1, 0, null)));
    const row = queryAll(h.doc.body, '.dss-row-body')[0];
    // Phase 17.4: the Vehicles win-rate text is lifted toward white only while the classification colour is too dark to read
    // on the dark panel; the rating class itself (colour source and label) is not changed.
    assert.equal(row.children[3].style.color, '#be6e6e');
    assert.equal(item.summary.classes.win_rate.color, '#930D0D');
    assert.equal(row.children[5].style.color, '#D042F3');
    assert.equal(row.children[6].style.color, '#3972C6');
    clickNode(h.part('dss-widget'));
    assert.equal(h.part('dss-rating').style.color, undefined, 'card rating is painted only from the card response');
});

test('colours: without a palette or classes the interface still renders with neutral defaults', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue(FULL_SUMMARY));
    assert.equal(valueNodeAfter(h, 'WN8*').style.color, undefined);
    assert.ok(textOf(content(h)).indexOf('3 070') >= 0);
});

test('colours: a card response paints the rating from its WN8 class', async () => {
    const h = await mount({ setup: env => addColumn(env, [box(1500, 200, 300, 200)], 300) });
    h.env.advance(0);
    h.respond(h.requests()[0], withPalette(card({ summary: Object.assign(summary(8, 25,
        {value: 2009, eligible_battles: 8, total_battles: 8, coverage: 1}), {classes: {wn8: cls('Great', '#3972C6')}}) })));
    assert.equal(h.part('dss-rating').style.color, '#3972C6');
});

test('footer: one rating coverage indicator with WNX availability', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), withPalette(overviewValue(COLOURED_SUMMARY)));
    const footer = textOf(h.doc.querySelector('.dss-footer'));
    assert.ok(footer.indexOf('Rating coverage: WN8* 8/8 battles') >= 0);
    assert.ok(footer.indexOf('WNX unavailable') >= 0);
});

// ---- Finance tab (Phase 10D). Synthetic financial fixtures only; the real histories are never used here. ----
const FIN_PALETTE = {results: {victory: '#91BD70', defeat: '#CE766B', draw: '#B4B2A7'},
    unavailable: '#77776F', interface: {positive: '#91BD70', negative: '#CE766B', accent: '#D98219'}};
const FIN_SESSION = { type: 'current', started_at: 1699990000, generated_at: 1699990000 };
function finMetric(value, eligible, total) {
    return { value, eligible_battles: eligible, total_battles: total,
        coverage: total ? eligible / total : null };
}
function finSummary(overrides) {
    return Object.assign({
        battles: 3,
        gross: finMetric(19140, 1, 3),
        expenses: { repair: finMetric(669, 1, 3), ammunition: finMetric(48000, 1, 3), consumables: finMetric(0, 1, 3) },
        net: finMetric(-29529, 1, 3),
        reserve: finMetric(1914, 1, 3),
        profitable_battles: 0, loss_battles: 1, break_even_battles: 0, average_net: -29529,
        reconciliation: { match: 0, mismatch: 0, native_only: 0, derived_only: 1, unavailable: 2 },
        net_source: { native: 0, derived: 1 },
        matched: { battles: 1, coverage: 1 / 3, gross: 19140,
            expenses: { repair: 669, ammunition: 48000, consumables: 0 }, total_expenses: 48669,
            net: -29529, average_net: -29529 }
    }, overrides || {});
}
function finItem(overrides) {
    return Object.assign({ arena_id: '1', vehicle_id: '23041', battle_started_at: 1796007148, result: 'defeat',
        gross: 19140, repair: 669, ammunition: 48000, consumables: 0, total_expenses: 48669,
        calculated_net: -29529, authoritative_net: null, effective_net: -29529, net_source: 'derived',
        reconciliation: 'derived_only', reserve: 1914 }, overrides || {});
}
function finValue(summary, options) {
    const o = options || {};
    const items = o.items || [finItem()];
    return { revision: o.revision || '1', as_of: 1700000000, session: FIN_SESSION,
        summary: summary || finSummary(),
        vehicles: { total: o.vehiclesTotal !== undefined ? o.vehiclesTotal : 1,
            items: o.vehicles || [{ vehicle: { vehicle_id: '23041', name: 'BT-5', tier: 5, class: 'lightTank', nation: 'ussr' },
                summary: finSummary() }] },
        page: { total: o.total !== undefined ? o.total : items.length, offset: o.offset || 0,
            next_offset: o.nextOffset === undefined ? null : o.nextOffset, items },
        colors: o.palette ? FIN_PALETTE : undefined };
}
async function openFinance(value, setup) {
    const h = await openHarness(setup);
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue(FULL_SUMMARY));
    clickNode(nodeByText(h, 'dss-area', 'Finance'));
    if (value) { h.respond(last(h), value); }
    return h;
}
function finValueOf(h, label) { return valueNodeAfter(h, label); }
function allFills(h) { return queryAll(h.doc.body, '.dss-fin-fill').map(node => node.style.width); }

test('finance tab: activation requests the finance operation for the current session', async () => {
    const h = await openFinance(null);
    assert.equal(last(h).operation, 'finance');
    assert.deepEqual(last(h).args, { period: 'current', offset: 0, limit: 8 });
    assert.equal(nodesWith(h, 'dss-area').map(node => node.textContent).join('|'), 'Overview|Vehicles|Finance|History');
});

test('finance: period selection re-requests the finance operation with the chosen period', async () => {
    const h = await openFinance(finValue());
    clickNode(nodeByText(h, 'dss-period', '24H'));
    assert.equal(last(h).operation, 'finance');
    assert.equal(last(h).args.period, '24h');
});

test('finance: a populated response renders gross, matched expenses, net, reserve and expense breakdown', async () => {
    const h = await openFinance(finValue(null, { palette: true }));
    const text = textOf(content(h));
    assert.ok(text.indexOf('19 140') >= 0, 'gross');
    assert.ok(text.indexOf('48 669') >= 0, 'matched expenses');
    assert.ok(text.indexOf('-29 529') >= 0, 'net');
    assert.ok(text.indexOf('1 914') >= 0, 'reserve');
    assert.ok(text.indexOf('Reserve (not in net)') >= 0, 'reserve is labelled as separate from net');
    assert.equal(finValueOf(h, 'Net profit or loss').style.color, '#CE766B', 'negative net uses the negative colour');
    assert.equal(finValueOf(h, 'Gross income').style.color, '#91BD70', 'gross uses the positive colour');
    assert.ok(text.indexOf('Ammunition') >= 0 && text.indexOf('Repairs') >= 0 && text.indexOf('Consumables') >= 0);
});

test('finance: an empty session shows explicit empty states and never a fabricated value', async () => {
    const empty = finSummary({ battles: 0, gross: finMetric(null, 0, 0), net: finMetric(null, 0, 0),
        reserve: finMetric(null, 0, 0), average_net: null, profitable_battles: 0, loss_battles: 0,
        break_even_battles: 0, matched: { battles: 0, coverage: null, gross: null, expenses: null,
            total_expenses: null, net: null, average_net: null },
        expenses: { repair: finMetric(null, 0, 0), ammunition: finMetric(null, 0, 0), consumables: finMetric(null, 0, 0) },
        net_source: { native: 0, derived: 0 }, reconciliation: {} });
    const h = await openFinance(finValue(empty, { items: [], total: 0, vehiclesTotal: 0, vehicles: [] }));
    const text = textOf(content(h));
    assert.ok(text.indexOf('No battles in this period.') >= 0);
    assert.ok(text.indexOf('NaN') < 0 && text.indexOf('Infinity') < 0 && text.indexOf('undefined') < 0);
    assert.equal(finValueOf(h, 'Net profit or loss').textContent, '—');
    assert.equal(finValueOf(h, 'Profitable').textContent, '—', 'no count without an eligible net value');
});

test('finance: expense-only historical records keep known expenses and mark gross and net unavailable', async () => {
    const historical = finSummary({ gross: finMetric(null, 0, 10), net: finMetric(null, 0, 10),
        average_net: null, profitable_battles: 0, loss_battles: 0, break_even_battles: 0,
        expenses: { repair: finMetric(572, 10, 10), ammunition: finMetric(48000, 10, 10), consumables: finMetric(0, 10, 10) },
        battles: 10, reserve: finMetric(null, 0, 10), net_source: { native: 0, derived: 0 },
        matched: { battles: 0, coverage: 0, gross: null, expenses: null, total_expenses: null, net: null, average_net: null } });
    const h = await openFinance(finValue(historical, { items: [finItem({ gross: null, total_expenses: 48669,
        calculated_net: null, effective_net: null, net_source: null, reconciliation: 'unavailable', reserve: null })] }));
    assert.equal(finValueOf(h, 'Gross income').textContent, '—');
    assert.equal(finValueOf(h, 'Net profit or loss').textContent, '—');
    const text = textOf(content(h));
    assert.ok(text.indexOf('No eligible net values') >= 0, 'no profitability conclusion');
    assert.ok(text.indexOf('Partial coverage') >= 0, 'partial coverage is explicit');
    assert.ok(text.indexOf('Unavailable') >= 0, 'unavailable reconciliation is labelled');
    assert.ok(text.indexOf('NaN') < 0);
});

test('finance: negative, zero and positive net use the semantic colours and zero stays neutral', async () => {
    const cases = [[-1200, '-1 200', '#CE766B'], [0, '0', undefined], [500, '+500', '#91BD70']];
    for (const item of cases) {
        const value = finValue(finSummary({ net: finMetric(item[0], 1, 1), average_net: item[0] }),
            { palette: true, items: [finItem({ effective_net: item[0], calculated_net: item[0] })] });
        const h = await openFinance(value);
        const node = finValueOf(h, 'Net profit or loss');
        assert.equal(node.textContent, item[1]);
        assert.equal(node.style.color, item[2], 'colour for ' + item[0]);
    }
});

test('finance: expense bars scale to the largest verified expense; zero and missing never divide', async () => {
    // Bar order follows the breakdown: ammunition, repairs, consumables.
    const h = await openFinance(finValue(null, { palette: true }));
    const widths = allFills(h);
    assert.equal(widths.length, 3);
    assert.equal(widths[0], '100.0%', 'ammunition is the largest verified expense');
    assert.equal(widths[1], '1.4%', 'repairs relative to the largest expense');
    assert.equal(widths[2], '0.0%', 'a numeric zero is a zero-width bar, not a missing one');
    const allZero = finValue(finSummary({ expenses: { repair: finMetric(0, 1, 1), ammunition: finMetric(0, 1, 1),
        consumables: finMetric(0, 1, 1) } }));
    const zeroHarness = await openFinance(allZero);
    assert.deepEqual(allFills(zeroHarness), ['0%', '0%', '0%'], 'a zero total draws no bar and no division occurs');
    assert.equal(textOf(content(zeroHarness)).indexOf('NaN'), -1);
    const missing = finValue(finSummary({ expenses: { repair: finMetric(null, 0, 1), ammunition: finMetric(48000, 1, 1),
        consumables: finMetric(null, 0, 1) } }));
    const missingHarness = await openFinance(missing);
    assert.equal(allFills(missingHarness)[1], '0%', 'missing repair draws no bar');
    assert.equal(allFills(missingHarness)[2], '0%', 'missing consumables draws no bar');
    assert.ok(textOf(content(missingHarness)).indexOf('—') >= 0, 'missing repair is a dash');
});

test('finance: vehicle profitability states when the bounded list omits vehicles', async () => {
    const h = await openFinance(finValue(null, { vehiclesTotal: 25 }));
    const text = textOf(content(h));
    assert.ok(text.indexOf('Showing 1 of 25 vehicles') >= 0);
    assert.ok(text.indexOf('BT-5') >= 0 && text.indexOf('1 of 3') >= 0, 'matched coverage shown per vehicle');
});

test('finance: battle details paginate and send the next offset with the page revision', async () => {
    const h = await openFinance(finValue(null, { total: 20, nextOffset: 8 }));
    const next = nodesWith(h, 'dss-page').filter(node => node.textContent === 'Next')[0];
    assert.ok(next && next.className.indexOf('dss-off') < 0, 'next is enabled');
    clickNode(next);
    assert.equal(last(h).operation, 'finance');
    assert.equal(last(h).args.offset, 8);
    assert.equal(last(h).args.revision, '1');
});

test('finance: a reconciliation mismatch keeps the effective value and labels the disagreement', async () => {
    const value = finValue(null, { palette: true, items: [finItem({ effective_net: -1400, authoritative_net: -1400,
        calculated_net: -1500, net_source: 'native', reconciliation: 'mismatch' })] });
    const h = await openFinance(value);
    const text = textOf(content(h));
    assert.ok(text.indexOf('Mismatch') >= 0);
    assert.ok(text.indexOf('-1 400') >= 0);
    assert.ok(text.indexOf('Native only') < 0, 'mismatch is not reported as a single source');
});

test('finance: a late response for a previous tab is ignored', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue(FULL_SUMMARY));
    clickNode(nodeByText(h, 'dss-area', 'Finance'));
    const financeRequest = last(h);
    clickNode(nodeByText(h, 'dss-area', 'History'));
    h.respond(financeRequest, finValue());
    assert.equal(textOf(content(h)).indexOf('Gross income'), -1, 'the stale finance response is not rendered');
    h.respond(last(h), pageValue([], 0, 0, null));
    assert.ok(textOf(content(h)).indexOf('No battles in this period.') >= 0);
});

test('finance: a timed-out request shows a recoverable error and a late response is not rendered', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue(FULL_SUMMARY));
    clickNode(nodeByText(h, 'dss-area', 'Finance'));
    const pending = last(h);
    h.env.advance(4000);
    assert.ok(textOf(content(h)).indexOf('Request failed (request_timeout)') >= 0);
    h.respond(pending, finValue());
    assert.equal(textOf(content(h)).indexOf('Gross income'), -1);
});

test('finance: a commit invalidation refetches the finance panel before the card', async () => {
    const h = await openFinance(finValue());
    const count = h.requests().length;
    h.invalidate(5);
    assert.equal(h.requests().length, count + 1);
    assert.equal(last(h).operation, 'finance');
    h.respond(last(h), finValue(null, { revision: '5' }));
    assert.equal(last(h).operation, 'card');
});

test('finance: layout rules use rem only and keep the bars inside their row', async () => {
    const css = panelCss();
    for (const selector of ['.dss-expense', '.dss-expense-label', '.dss-expense-value', '.dss-fin-track', '.dss-fin-fill']) {
        const body = ruleBody(css, selector);
        assert.ok(body.length > 0, selector + ' has a rule');
        assert.ok(body.indexOf('px') < 0, selector + ' sizes in rem only');
        assert.ok(body.indexOf('%') < 0 || selector === '.dss-fin-fill' ? true : false, selector + ' has no fixed percentage');
    }
    assert.ok(ruleBody(css, '.dss-fin-track').indexOf('flex: 1 1 0') >= 0, 'the bar fills the remaining row width');
});

test('finance: switching back to Overview keeps the overview request shape', async () => {
    const h = await openFinance(finValue());
    clickNode(nodeByText(h, 'dss-area', 'Overview'));
    assert.equal(last(h).operation, 'overview');
    assert.deepEqual(last(h).args, { period: 'current' });
});

// ---- Phase 14A: modern presentation. These cover structure and classes only; Python values and requests are
// exercised above and must not change.
function statCard(h, label) {
    const found = queryAll(h.doc.body, '.dss-stat').filter(stat => stat.children[0] && stat.children[0].textContent === label);
    assert.ok(found.length > 0, 'no statistic ' + label);
    return found[0];
}
function hasClass(node, name) { return (' ' + node.className + ' ').indexOf(' ' + name + ' ') >= 0; }

test('modern chrome: brand mark in the header and a glyph in every area tab without changing the tab labels', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    assert.equal(nodesWith(h, 'dss-mark').length, 1, 'one brand mark');
    assert.ok(hasClass(nodesWith(h, 'dss-mark')[0], 'dss-ico-brand-emblem'), 'the mark is the emblem image (Phase 14C)');
    assert.equal(nodesWith(h, 'dss-mark-bar').length, 0, 'no CSS-drawn bars any more (Phase 14C)');
    const areas = nodesWith(h, 'dss-area');
    assert.deepEqual(areas.map(node => node.textContent), ['Overview', 'Vehicles', 'Finance', 'History']);   // Phase 14C refinement: the owner's tab order
    areas.forEach(node => assert.equal(node.children.filter(child => hasClass(child, 'dss-glyph')).length, 1, node.textContent + ' glyph'));
});

test('modern overview: meters and the damage comparison are drawn only from finite values and stay in range', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue(FULL_SUMMARY));
    const fills = nodesWith(h, 'dss-meter-fill').map(node => node.style.width);
    assert.ok(fills.length >= 1, 'at least the win-rate meter');
    fills.forEach(width => { const n = parseFloat(width); assert.ok(n >= 0 && n <= 100, 'meter width ' + width); });
    assert.ok(nodesWith(h, 'dss-ring').some(node => node.getAttribute('aria-valuenow') === '25.0'),
        'win rate 25 is drawn by the ring (Phase 14C), no longer by a meter');
    assert.equal(nodesWith(h, 'dss-compare').length, 1, 'damage comparison present with both totals');
    assert.ok(nodesWith(h, 'dss-section-title').length >= 2, 'overview is grouped into titled sections');
});

test('modern overview: missing percentages draw no meter and no comparison, never an empty bar', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue(Object.assign({}, FULL_SUMMARY, { win_rate: null, survival_rate: null,
        hit_rate: null, penetration_rate: null, damage_dealt: null, damage_received: null })));
    assert.equal(nodesWith(h, 'dss-meter-fill').length, 0);
    assert.equal(nodesWith(h, 'dss-compare').length, 0);
    const text = textOf(content(h));
    assert.ok(text.indexOf('NaN') < 0 && text.indexOf('undefined') < 0);
});

test('modern lists: vehicle and history rows alternate, and history rows carry the result class and a result pill', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue(FULL_SUMMARY));
    clickNode(nodeByText(h, 'dss-area', 'Vehicles'));
    h.respond(last(h), pageValue([vehicleItem('1', 'A', 1), vehicleItem('2', 'B', 1), vehicleItem('3', 'C', 1)], 3, 0, null));
    const bodies = nodesWith(h, 'dss-row-body');
    assert.equal(bodies.length, 3);
    assert.deepEqual(bodies.map(node => hasClass(node, 'dss-row-alt')), [false, true, false]);
    clickNode(nodeByText(h, 'dss-area', 'History'));
    const item = result => ({ arena_id: result, vehicle_id: '1', battle_started_at: 1796007148, map_name: 'Ruinberg',
        result, damage_dealt: 1, assistance_total: 0, kills: 0, base_xp: 1, wn8: { value: null }, wnx: { value: null },
        vehicle: { name: 'LongVehicleNameThatDoesNotFit' } });
    h.respond(last(h), pageValue([item('victory'), item('defeat'), item('draw'), item('unexpected')], 4, 0, null));
    const rows = nodesWith(h, 'dss-row-body');
    assert.deepEqual(rows.map(node => hasClass(node, 'dss-res-victory') || hasClass(node, 'dss-res-defeat') || hasClass(node, 'dss-res-draw')),
        [true, true, true, false], 'an unknown result gets no stripe class');
    assert.equal(nodesWith(h, 'dss-pill').length, 4, 'each row has a result pill');
});

test('modern finance: the net card is tinted only for a finite non-zero net, and unavailable is never tinted', async () => {
    const cases = [[-1200, 'dss-stat-net-down'], [500, 'dss-stat-net-up'], [0, null], [null, null]];
    for (const item of cases) {
        const net = item[0];
        const value = finValue(finSummary({ net: finMetric(net, net === null ? 0 : 1, 1), average_net: net }),
            { palette: true, items: [finItem({ effective_net: net, calculated_net: net })] });
        const h = await openFinance(value);
        const card = statCard(h, 'Net profit or loss');
        ['dss-stat-net-down', 'dss-stat-net-up'].forEach(name =>
            assert.equal(hasClass(card, name), name === item[1], 'net ' + net + ' class ' + name));
    }
});

test('modern finance: reserve is a visually separate card and partial coverage is shown as a matched meter', async () => {
    const h = await openFinance(finValue(null, { palette: true }));
    assert.ok(hasClass(statCard(h, 'Reserve (not in net)'), 'dss-stat-reserve'));
    assert.ok(nodesWith(h, 'dss-section-title').some(node => node.textContent === 'Coverage'));
    const fills = nodesWith(h, 'dss-coverage-fill');
    assert.equal(fills.length, 1, 'matched coverage bar');
    const width = parseFloat(fills[0].style.width);
    assert.ok(width >= 0 && width <= 100, 'coverage bar stays within its track: ' + fills[0].style.width);
});

test('modern layout: the paging band is hidden where there is no paging, and the css keeps the identity tokens', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue(FULL_SUMMARY));
    assert.equal(h.doc.querySelector('.dss-pagerbar').style.display, 'none', 'overview has no paging band');
    clickNode(nodeByText(h, 'dss-area', 'Vehicles'));
    h.respond(last(h), pageValue([vehicleItem('1', 'A', 1)], 1, 0, null));
    assert.equal(h.doc.querySelector('.dss-pagerbar').style.display, 'flex', 'a list shows its paging band');
    const css = panelCss();
    ['.dss-stat', '.dss-meter', '.dss-pill', '.dss-section-title', '.dss-row-alt', '.dss-glyph'].forEach(selector =>
        assert.ok(ruleBody(css, selector).length > 0, selector + ' has a rule'));
    ['.dss-meter', '.dss-pill', '.dss-section-title'].forEach(selector =>
        assert.ok(ruleBody(css, selector).indexOf('px') < 0, selector + ' sizes in rem only'));
});

// ---- Phase 14C: premium presentation. Structure, classes and assets only; Python values are unchanged.
function allIconClasses(h) {
    const found = new Set();
    (function walk(node) {
        node.children.forEach(child => {
            (child.className || '').split(' ').forEach(name => { if (/^dss-ico-/.test(name)) { found.add(name.slice(8)); } });
            walk(child);
        });
    })(h.doc.body);
    return found;
}
function iconNamesInScript() {
    const match = /var ICON_NAMES = \[([^\]]*)\]/.exec(SCRIPT);
    return match[1].split(',').map(item => item.trim().replace(/^'|'$/g, ''));
}
function ticks(ring) { return ring.children.filter(node => hasClass(node, 'dss-tick-on')).length; }

test('premium icons: the table, the stylesheet rules and the rendered icons agree, and every url is a local coui path', async () => {
    const names = iconNamesInScript();
    assert.equal(new Set(names).size, names.length, 'no duplicate icon names');
    names.forEach(name => assert.ok(GAMEFACE.css.indexOf('.dss-ico-' + name + ' {') >= 0, 'rule for ' + name));
    const urls = GAMEFACE.css.match(/url\('[^']*'\)/g) || [];
    assert.ok(urls.length >= names.length);
    urls.forEach(url => assert.ok(/^url\('coui:\/\/gui\/gameface\//.test(url), 'local path only: ' + url));
    assert.ok(!/https?:|@import|\/\/cdn/i.test(GAMEFACE.css), 'no remote reference in the stylesheet');
    assert.ok(!/https?:\/\//.test(SCRIPT.replace(/\/\*[\s\S]*?\*\//g, '').replace('http://www.w3.org/2000/svg', '')),
        'no remote request in the renderer');
    const h = await openFinance(finValue(null, { palette: true }));
    const rendered = allIconClasses(h);
    rendered.forEach(name => assert.ok(names.indexOf(name) >= 0, 'rendered icon is in the table: ' + name));
    ['nav-overview', 'nav-vehicles', 'nav-history', 'nav-finance-active', 'brand-emblem', 'fin-credits', 'fin-expenses',
        'fin-loss', 'fin-profit', 'fin-reserve', 'fin-coverage', 'fin-ammunition', 'fin-repairs', 'fin-consumables', 'stat-draw']
        .forEach(name => assert.ok(rendered.has(name), 'the finance view renders ' + name));
});

test('premium navigation: the active tab uses the orange icon variant and the others the muted one', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue(FULL_SUMMARY));
    const glyphs = () => nodesWith(h, 'dss-glyph').map(node => (node.className.match(/dss-ico-(nav-[a-z]+(-active)?)/) || [])[1]);
    assert.deepEqual(glyphs(), ['nav-overview-active', 'nav-vehicles', 'nav-finance', 'nav-history']);
    clickNode(nodeByText(h, 'dss-area', 'History'));
    assert.deepEqual(glyphs(), ['nav-overview', 'nav-vehicles', 'nav-finance', 'nav-history-active']);
});

test('Overview SVG ring renders bounded arc geometry and an independent numeric value', async () => {
    const rates = [null, 0, 12.5, 25, 50, 75, 99.9, 100, -1, 101, '25', NaN, Infinity];
    for (const rate of rates) {
        const h = await openHarness();
        clickNode(h.part('dss-widget'));
        h.respond(last(h), overviewValue(Object.assign({}, FULL_SUMMARY, {win_rate: rate})));
        const ring = h.part('dss-svg-ring');
        const svg = ring.children[0];
        const valid = Number.isFinite(rate) && rate >= 0 && rate <= 100;
        assert.equal(svg.namespaceURI, 'http://www.w3.org/2000/svg');
        assert.equal(svg.getAttribute('viewBox'), '0 0 70 70');
        assert.equal(svg.children[0].tagName, 'CIRCLE');
        assert.equal(svg.children.length, valid && rate > 0 ? 2 : 1);
        assert.equal(ring.getAttribute('aria-valuenow'), valid ? rate.toFixed(1) : null);
        const label = statCard(h, 'Win rate').children[1];
        assert.equal(label.textContent, valid ? rate.toFixed(1) + '%' : '—');
        assert.ok(!svg.contains(label));
        if (valid && rate > 0) {
            const path = svg.children[1].getAttribute('d');
            assert.match(path, /^M35 4 A31 31 0 [01] 1 /);
            assert.doesNotMatch(path, /NaN|Infinity|undefined/);
            assert.equal((path.match(/ A/g) || []).length, rate === 100 ? 2 : 1);
            if (rate < 100) {
                assert.equal(path.startsWith('M35 4 A31 31 0 1 1 '), rate > 50);
                const coordinates = path.split(' ').slice(-2).map(Number);
                assert.ok(Math.abs(Math.hypot(coordinates[0] - 35, coordinates[1] - 35) - 31) < 1e-8);
            }
        }
        await h.lifecycle.destroy();
    }
});

test('Overview SVG ring falls back to ticks when namespace creation fails', async () => {
    const cases = [[25, 25], [0, 0], [100, 100], [62.5, 63], [null, 0]];   // 100 ticks: a continuous ring
    for (const item of cases) {
        const h = await openHarness(env => {
            addColumn(env, [box(1500, 200, 300, 200)], 300);
            const createNS = env.document.createElementNS;
            env.document.createElementNS = (ns, tag) => {
                if (tag === 'circle') { throw new Error('Unsupported SVG'); }
                return createNS(ns, tag);
            };
        });
        clickNode(h.part('dss-widget'));
        h.respond(last(h), overviewValue(Object.assign({}, FULL_SUMMARY, { win_rate: item[0] })));
        const ring = nodesWith(h, 'dss-ring')[0];
        assert.equal(ring.children.length, 100, 'one hundred ticks');
        assert.equal(ticks(ring), item[1], 'win rate ' + item[0]);
        assert.equal(hasClass(ring, 'dss-ring-off'), item[0] === null);
        assert.equal(ring.getAttribute('aria-valuenow'), item[0] === null ? null : item[0].toFixed(1));
        ring.children.forEach(tick => assert.ok(/^rotate\(\d+(\.\d)?deg\)$/.test(tick.style.transform), tick.style.transform));
        assert.equal(h.part('dss-svg-ring'), null);
        await h.lifecycle.destroy();
    }
});

test('Overview SVG ring keeps the victory palette separate from classification and survives redraw and resize', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), withPalette(overviewValue(COLOURED_SUMMARY)));
    const first = h.part('dss-svg-ring');
    assert.equal(first.children[0].children[1].getAttribute('stroke'), '#91BD70');
    assert.equal(statCard(h, 'Win rate').children[1].style.color, '#be6e6e');   // Phase 17.1: lifted from COLOURED_SUMMARY.classes.win_rate.color (#930D0D); the ring keeps the victory palette
    h.env.rootFontSize = '1.1px';
    h.env.listeners.window.listeners.resize.forEach(callback => callback());
    h.env.advance(0);
    assert.equal(h.part('dss-svg-ring'), first);
    clickNode(nodeByText(h, 'dss-period', '7D'));
    h.respond(last(h), withPalette(overviewValue(Object.assign({}, COLOURED_SUMMARY, {win_rate: 75}))));
    assert.equal(nodesWith(h, 'dss-ring').length, 1);
    assert.notEqual(h.part('dss-svg-ring'), first);
    assert.equal(first.parentNode.parentNode.parentNode.parentNode, null, 'old overview subtree is detached');
    await h.lifecycle.destroy();
    assert.equal(h.part('dss-svg-ring'), null);
});

test('premium overview: WN8 gets its own card with the class label and coverage, and WNX stays disabled', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), withPalette(overviewValue(COLOURED_SUMMARY)));
    const wn8 = statCard(h, 'WN8*');
    assert.ok(hasClass(wn8, 'dss-hero-wn8'));
    const chip = wn8.children.filter(node => hasClass(node, 'dss-chip'))[0];
    assert.equal(chip.textContent, 'Great');
    assert.equal(chip.style.color, '#3972C6');
    assert.ok(textOf(wn8).indexOf('Based on 8 of 8 battles') >= 0);
    const wnx = statCard(h, 'WNX');
    assert.equal(wnx.children[1].textContent, '\u2014');
    assert.ok(textOf(wnx).indexOf('Not available') >= 0, 'WNX is shown as not available');
    assert.equal(wnx.children.filter(node => hasClass(node, 'dss-chip')).length, 0, 'no class chip without a value');
});

test('premium overview: results are one bar and three legend lines inside the Battles card', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue(FULL_SUMMARY));
    const card = statCard(h, 'Battles');
    assert.ok(hasClass(card, 'dss-hero-battles'));
    assert.equal(card.children.filter(node => hasClass(node, 'dss-bar-track')).length, 1);
    const legend = card.children.filter(node => hasClass(node, 'dss-legend'))[0];
    assert.deepEqual(legend.children.map(node => node.textContent), ['1 Victories', '0 Draws', '3 Defeats']);
    legend.children.forEach(item => assert.equal(item.children.filter(node => hasClass(node, 'dss-legend-ico')).length, 1));
});

test('premium overview: missing metrics stay dashes, draw no chart, no chip and no result bar', async () => {
    const blank = { battles: 0, victories: 0, draws: 0, defeats: 0, win_rate: null, damage_dealt: null, damage_received: null,
        average_damage_dealt: null, damage_ratio: null, assistance_total: null, combined_damage: null, kills: null,
        average_kills: null, spotted: null, average_spotted: null, survival_rate: null, kill_death_ratio: null, hit_rate: null,
        penetration_rate: null, base_xp: null, average_base_xp: null, wn8: { value: null }, wnx: { value: null } };
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue(blank));
    const text = textOf(content(h));
    assert.ok(text.indexOf('NaN') < 0 && text.indexOf('undefined') < 0 && text.indexOf('null') < 0);
    assert.equal(ticks(nodesWith(h, 'dss-ring')[0]), 0);
    assert.equal(nodesWith(h, 'dss-chip').length, 0);
    assert.equal(nodesWith(h, 'dss-bar-track').length, 0, 'no result bar without battles');
    assert.equal(nodesWith(h, 'dss-meter-fill').length, 0);
    assert.equal(nodesWith(h, 'dss-compare').length, 0);
    const empty = nodesWith(h, 'dss-empty')[0];
    assert.ok(empty.children.some(node => hasClass(node, 'dss-ico-brand-emblem')), 'the empty state carries the emblem');
    assert.equal(statCard(h, 'Win rate').children[1].textContent, '\u2014');
});

test('premium overview: every statistic card carries an icon inside its label and the label text is unchanged', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue(FULL_SUMMARY));
    const cards = nodesWith(h, 'dss-stat');
    assert.equal(cards.length, 4 + 16);
    cards.forEach(card => {
        const label = card.children[0];
        assert.ok(hasClass(label, 'dss-label'));
        assert.equal(label.children.filter(node => hasClass(node, 'dss-ico')).length, 1, label.textContent + ' icon');
    });
});

test('Overview native icon allowlist keeps packaged artwork on delay or error', async () => {
    const path = 'gui/maps/icons/library/efficiency/statsParameters/damageDealt.png';
    const h = await openHarness(env => {
        addColumn(env, [box(1500, 200, 300, 200)], 300);
        env.window.R = { images: { gui: { maps: { icons: {
            library: { efficiency: { statsParameters: { damageDealt: () => 'img://' + path } } }
        } } } } };
    });
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue(FULL_SUMMARY));
    const node = label => statCard(h, label).children[0];
    const damage = node('Total damage dealt');
    const fallback = damage.children[0];
    const img = label => node(label).children[1].children[0];
    assert.equal(img('Total damage dealt').src, 'img://' + path);
    assert.equal(img('Total damage dealt').style.opacity, '0', 'unconfirmed IMG is hidden');
    assert.equal(fallback.style.visibility, undefined, 'fallback remains visible while loading');
    img('Total damage dealt').listeners.error[0]();
    assert.equal(img('Average damage').src, 'coui://' + path, 'the shared smaller queue retries once with coui');
    img('Average damage').listeners.error[0]();
    assert.equal(damage.children[1].children.length, 0);
    assert.equal(fallback.style.visibility, undefined);
    assert.equal(node('Total damage received').children.length, 1);
    assert.equal(node('Combined damage').children.length, 1);
    const assist = img('Assistance');
    assert.match(assist.src, /damageAssisted\.png$/);
    assist.listeners.load[0]();
    assert.equal(assist.style.opacity, '1');
    assert.equal(node('Assistance').children[0].style.visibility, 'hidden');
    const xp = img('Base XP');
    assert.match(xp.src, /tankXP_24x24\.png$/);
    const late = xp.listeners.load[0];
    await h.lifecycle.destroy();
    late();
    assert.equal(xp.style.opacity, '0');
    assert.equal(xp.listeners.error.length, 0);
});

test('premium lists: history rows show a result icon only for known results and keep ten cells', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue(FULL_SUMMARY));
    clickNode(nodeByText(h, 'dss-area', 'History'));
    const item = result => ({ arena_id: result, vehicle_id: '1', battle_started_at: 1796007148, map_name: 'Ruinberg',
        result, damage_dealt: 1, assistance_total: 0, kills: 0, base_xp: 1, wn8: { value: null }, wnx: { value: null },
        vehicle: { name: 'BT-5' } });
    h.respond(last(h), pageValue([item('victory'), item('defeat'), item('draw'), item('unexpected')], 4, 0, null));
    const rows = nodesWith(h, 'dss-row-body');
    rows.forEach(row => assert.equal(row.children.length, 10, 'ten cells per history row'));
    assert.deepEqual(rows.map(row => row.children[3].children.map(node => node.className.replace(/^dss-ico /, '')).join('|')),
        ['dss-ico-stat-victory dss-res-ico', 'dss-ico-stat-defeat dss-res-ico', 'dss-ico-stat-draw dss-res-ico', '']);
    assert.deepEqual(rows.map(row => row.children[3].textContent), ['Victory', 'Defeat', 'Draw', 'unexpected']);
});

test('History shares native identity at compact width and drops artwork callbacks across pages and periods', async () => {
    const path = 'gui/maps/icons/vehicle/contour/germany-G04_PzVI_Tiger_I.png';
    const h = await openHarness(env => {
        env.window.innerWidth = 920;
        addColumnAt(env, 590, 300, [box(590, 120, 300, 225)]);
        env.window.R = { images: { gui: { maps: { icons: {
            vehicle: { contour: { germany_G04_PzVI_Tiger_I: () => 'img://' + path } }
        } } } } };
    });
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue(FULL_SUMMARY));
    clickNode(nodeByText(h, 'dss-area', 'History'));
    const longName = 'Tiger I — außergewöhnlich langer Fahrzeugname';
    const longMap = 'Wadi an der Grenze — außergewöhnlich langer Kartenname';
    const battle = { arena_id: '10', vehicle_id: '70', battle_started_at: 1796007148,
        map_name: longMap, result: 'victory', damage_dealt: 1255, assistance_total: 501, kills: 1,
        base_xp: 678, wn8: {value: 3000}, wnx: {value: null},
        classes: {wn8: {label: 'Unicum', color: '#9900cc'}},
        vehicle: {name: longName, icon: 'germany:G04_PzVI_Tiger_I', tier: 11, class: 'heavyTank'} };
    const unknown = {...battle, arena_id: '11', vehicle_id: '71', vehicle: {icon: 'usa:../invalid'}, result: 'draw'};
    h.respond(last(h), pageValue([battle, unknown], 9, 0, 8));
    assert.ok(parseFloat(panelOf(h).style.width) < 670);
    assert.equal(h.part('dss-history-list').getAttribute('tabindex'), '0');
    assert.equal(h.part('dss-vehicle-name-text').title, longName);
    assert.equal(h.part('dss-history-map').title, longMap);
    assert.equal(h.part('dss-vehicle-tier').textContent, 'Tier XI');
    assert.equal(nodesWith(h, 'dss-vehicle-tier').length, 1);
    assert.equal(nodesWith(h, 'dss-vehicle-class').length, 1);
    assert.ok(textOf(content(h)).includes('Vehicle 71'));
    assert.ok(h.part('dss-history-day').textContent.match(/^[0-9.]+$/));
    assert.ok(h.part('dss-history-time').textContent.match(/^\d\d:\d\d$/));
    assert.equal(h.part('dss-history-wn8').title, 'Unicum');
    // Phase 16B: damage and the other battle statistics carry presentation hooks so the stylesheet can rank them.
    assert.ok(h.part('dss-history-damage'), 'damage hook');
    assert.ok(h.part('dss-history-stat'), 'secondary statistic hook');
    assert.equal(h.part('dss-history-wn8').style.color, '#9900cc');
    const image = h.part('dss-native-vehicle-image');
    assert.equal(image.src, 'img://' + path);
    const fallback = h.part('dss-vehicle-art-fallback');
    assert.equal(image.style.opacity, '0', 'delayed IMG keeps the fallback visible');
    const staleLoad = image.listeners.load[0];
    image.listeners.error[0]();
    const retry = h.part('dss-native-vehicle-image');
    assert.equal(retry.src, 'coui://' + path);
    clickNode(nodeByText(h, 'dss-page', 'Next'));
    const pending = last(h);
    assert.equal(pending.args.offset, 8);
    assert.equal(retry.listeners.load.length, 0);
    staleLoad();
    assert.equal(fallback.style.visibility, undefined, 'late load cannot hide the fallback');
    clickNode(nodeByText(h, 'dss-period', '7D'));
    h.respond(pending, pageValue([{...battle, map_name: 'Stale map'}], 9, 8, null));
    assert.ok(!textOf(content(h)).includes('Stale map'));
    assert.deepEqual(last(h).args, {period: '7d', offset: 0, limit: 11});   // Phase 17.7: History page capacity
    h.respond(last(h), pageValue([battle], 1, 0, null));
    const liveImage = h.part('dss-native-vehicle-image');
    assert.equal(liveImage.src, 'coui://' + path, 'known failure is skipped in the new period');
    const lateError = liveImage.listeners.error[0];
    await h.lifecycle.destroy();
    lateError();
    assert.equal(liveImage.listeners.error.length, 0);
    assert.equal(h.part('dss-history-list'), null);
});

test('premium lists: vehicle rows carry a class chip with the full class name on hover', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue(FULL_SUMMARY));
    clickNode(nodeByText(h, 'dss-area', 'Vehicles'));
    const withClass = (id, cls) => { const v = vehicleItem(id, 'V' + id, 1); v.vehicle.class = cls; return v; };
    h.respond(last(h), pageValue([withClass('1', 'heavyTank'), withClass('2', 'AT-SPG'), withClass('3', null)], 3, 0, null));
    const chips = nodesWith(h, 'dss-class');
    assert.equal(chips[0].textContent, 'HT');
    assert.equal(chips[0].parentNode.title, 'Heavy');
    assert.equal(chips[1].textContent, 'TD');
    assert.equal(chips[2], undefined, 'no chip without a class');
    assert.equal(nodesWith(h, 'dss-vehicle').length, 3);
});

test('Vehicles native artwork validates descriptor paths, retries failures and detaches listeners', async () => {
    const root = 'gui/maps/icons/';
    const contour = root + 'vehicle/contour/germany-G04_PzVI_Tiger_I_IGR.png';
    const h = await openHarness(function (env) {
        env.window.R = { images: { gui: { maps: { icons: {
            vehicle: { contour: { germany_G04_PzVI_Tiger_I_IGR: () => 'img://' + contour } },
            vehicleTypes: { gold: { heavyTank: () => 'https://example.invalid/icon.png' } }
        } } } } };
    });
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue(FULL_SUMMARY));
    clickNode(nodeByText(h, 'dss-area', 'Vehicles'));
    const tiger = vehicleItem('23041', 'Langer Fahrzeugname — Tiger I IGR', 2);
    Object.assign(tiger.vehicle, { icon: 'germany:G04_PzVI_Tiger_I_IGR', class: 'heavyTank', tier: 11 });
    const unknown = vehicleItem('5', null, 1);
    unknown.vehicle.icon = 'usa:../forbidden';
    unknown.vehicle.class = null;
    const sameClass = vehicleItem('6', 'Archived heavy vehicle', 1);
    sameClass.vehicle.class = 'heavyTank';
    const items = pageValue([tiger, unknown, sameClass], 3, 0, null);
    h.respond(last(h), items);
    const art = () => h.part('dss-vehicle-art');
    const images = () => nodesWith(h, 'dss-native-vehicle-image');
    const event = (image, name) => image.listeners[name][0]();
    assert.equal(images().length, 2, 'invalid path is skipped and the shared class waits for its first load');
    assert.equal(images()[0].src, 'img://' + contour);
    assert.equal(images()[1].src, 'coui://' + root + 'vehicleTypes/gold/heavyTank.png');
    assert.ok(textOf(content(h)).includes('XI'));
    assert.ok(textOf(content(h)).includes('Vehicle 5'));
    event(art().children[1], 'error');
    assert.equal(art().children[1].src, 'coui://' + contour);
    event(art().children[1], 'error');
    assert.equal(art().children[1].src, 'coui://' + root + 'vehicle/small/germany-G04_PzVI_Tiger_I_IGR.png');
    event(art().children[1], 'error');
    assert.equal(art().children.length, 1);
    event(images()[0], 'load');
    assert.equal(h.part('dss-class').style.visibility, 'hidden');
    assert.equal(images().length, 2, 'second class image is tried after first load succeeds');
    assert.equal(h.part('dss-vehicle').title, tiger.vehicle.name);
    clickNode(h.part('dss-vehicle'));
    assert.equal(last(h).operation, 'vehicle');
    h.respond(last(h), { revision: '1', as_of: 1700000000,
        session: { type: 'current', started_at: 1, generated_at: 1 },
        vehicle: tiger.vehicle, summary: tiger.summary });
    assert.equal(art().children[1].src, 'coui://' + root + 'vehicle/x190x152/g04_pzvi_tiger_i_igr.png');
    event(art().children[1], 'error');
    assert.equal(art().children[1].src, 'coui://' + root + 'vehicle/x120x96/g04_pzvi_tiger_i_igr.png');
    const pending = art().children[1];
    clickNode(h.part('dss-back'));
    assert.equal(pending.listeners.error.length, 0);
    h.respond(last(h), items);
    assert.equal(art().children.length, 1, 'cached failures are skipped after navigation');
    const glyph = images()[0];
    await h.lifecycle.destroy();
    assert.equal(glyph.listeners.load.length, 0);
    assert.equal(glyph.listeners.error.length, 0);
});

test('Vehicle detail portraits accept both dash spellings of the native file name', async () => {
    const root = 'gui/maps/icons/vehicle/';
    const table = size => name => () => 'img://' + root + size + '/' + name + '.png';
    const cases = [
        // [descriptor, native table (none = client table missing), first URL, URLs tried after successive failures]
        ['ussr:R06_T-28', { r06_t_28: table('x190x152')('r06_t_28') }, 'img://' + root + 'x190x152/r06_t_28.png', []],
        ['ussr:R174_BT-5', { r174_bt_5: table('x190x152')('r174_bt-5') }, 'img://' + root + 'x190x152/r174_bt-5.png', []],
        ['usa:A03_M3_Stuart', { a03_m3_stuart: table('x190x152')('a03_m3_stuart') }, 'img://' + root + 'x190x152/a03_m3_stuart.png', []],
        ['ussr:R06_T-28', null, 'coui://' + root + 'x190x152/r06_t_28.png',
            ['coui://' + root + 'x190x152/r06_t-28.png', 'coui://' + root + 'x120x96/r06_t_28.png', 'coui://' + root + 'x120x96/r06_t-28.png']],
        ['usa:A03_M3_Stuart', null, 'coui://' + root + 'x190x152/a03_m3_stuart.png', ['coui://' + root + 'x120x96/a03_m3_stuart.png']]
    ];
    for (const item of cases) {
        const h = await openHarness(function (env) {
            if (item[1]) { env.window.R = { images: { gui: { maps: { icons: { vehicle: { x190x152: item[1] } } } } } }; }
        });
        clickNode(h.part('dss-widget'));
        h.respond(last(h), overviewValue(FULL_SUMMARY));
        clickNode(nodeByText(h, 'dss-area', 'Vehicles'));
        const entry = vehicleItem('7', 'Portrait vehicle', 1);
        entry.vehicle.icon = item[0];
        h.respond(last(h), pageValue([entry], 1, 0, null));
        clickNode(h.part('dss-vehicle'));
        h.respond(last(h), { revision: '1', as_of: 1700000000,
            session: { type: 'current', started_at: 1, generated_at: 1 },
            vehicle: entry.vehicle, summary: entry.summary });
        const art = () => h.part('dss-vehicle-art');
        assert.equal(art().children[1].src, item[2], item[0] + ' first candidate');
        item[3].forEach(next => {
            art().children[1].listeners.error[0]();
            assert.equal(art().children[1].src, next, item[0] + ' retry');
        });
        if (!item[1]) {
            art().children[1].listeners.error[0]();
            assert.equal(art().children.length, 1, item[0] + ' falls back to the generic image');
        }
        await h.lifecycle.destroy();
    }
});

test('premium finance: prominent cards carry money icons and the net icon follows the sign', async () => {
    const cases = [[-1200, 'fin-loss'], [500, 'fin-profit'], [0, 'fin-credits'], [null, 'fin-credits']];
    for (const item of cases) {
        const value = finValue(finSummary({ net: finMetric(item[0], item[0] === null ? 0 : 1, 1), average_net: item[0] }),
            { palette: true, items: [finItem({ effective_net: item[0], calculated_net: item[0] })] });
        const h = await openFinance(value);
        const icons = card => card.children[0].children.filter(node => hasClass(node, 'dss-ico'))
            .map(node => node.className.replace(/^dss-ico dss-ico-/, ''));
        assert.deepEqual(icons(statCard(h, 'Gross income')), ['fin-credits']);
        assert.deepEqual(icons(statCard(h, 'Expenses (matched)')), ['fin-expenses']);
        assert.deepEqual(icons(statCard(h, 'Net profit or loss')), [item[1]], 'net ' + item[0]);
        assert.ok(hasClass(statCard(h, 'Net profit or loss'), 'dss-fin-main'), 'net is the main card');
        assert.deepEqual(icons(statCard(h, 'Reserve (not in net)')), ['fin-reserve']);
        assert.equal(statCard(h, 'Reserve (not in net)').children[1].textContent, creditsOf(1914));
    }
});
function creditsOf(value) { return String(value).replace(/\B(?=(\d{3})+(?!\d))/g, ' '); }

test('premium finance: the expense distribution is drawn only for known categories on the same battles', async () => {
    const same = await openFinance(finValue(null, { palette: true }));
    const bar = nodesWith(same, 'dss-share');
    assert.equal(bar.length, 1);
    const widths = bar[0].children.map(node => parseFloat(node.style.width));
    assert.equal(widths.length, 2, 'the zero category draws no segment');
    assert.ok(Math.abs(widths[0] + widths[1] - 100) < 0.2, 'segments fill the bar: ' + widths);
    assert.ok(Math.abs(widths[0] - 100 * 48000 / 48669) < 0.1);
    const labels = nodesWith(same, 'dss-share-item').map(node => node.textContent);
    assert.deepEqual(labels, ['Ammunition 99%', 'Repairs 1%', 'Consumables 0%']);

    const differing = await openFinance(finValue(finSummary({ expenses: {
        repair: finMetric(669, 1, 3), ammunition: finMetric(48000, 2, 3), consumables: finMetric(0, 1, 3) } }), { palette: true }));
    assert.equal(nodesWith(differing, 'dss-share').length, 0, 'different coverage: no shared bar');
    assert.ok(textOf(content(differing)).indexOf('Distribution not drawn') >= 0);

    const unknown = await openFinance(finValue(finSummary({ expenses: {
        repair: finMetric(null, 0, 3), ammunition: finMetric(null, 0, 3), consumables: finMetric(null, 0, 3) } }), { palette: true }));
    assert.equal(nodesWith(unknown, 'dss-share').length, 0);
    assert.equal(nodesWith(unknown, 'dss-share-item').length, 0, 'unavailable expenses draw nothing');
});

test('premium finance: expense rows keep their bars and gain a category icon inside the label', async () => {
    const h = await openFinance(finValue(null, { palette: true }));
    const rows = nodesWith(h, 'dss-expense');
    assert.equal(rows.length, 3);
    assert.deepEqual(rows.map(row => row.children[0].children.map(node => node.className.replace(/^dss-ico dss-ico-/, '')).join()),
        ['fin-ammunition', 'fin-repairs', 'fin-consumables']);
    assert.deepEqual(rows.map(row => row.children[0].textContent), ['Ammunition', 'Repairs', 'Consumables']);
    assert.equal(nodesWith(h, 'dss-coverage-text')[0].children.length, 1, 'coverage icon');
});

test('premium finance: partial coverage keeps reserve and coverage as separate, labelled elements', async () => {
    const h = await openFinance(finValue(null, { palette: true }));
    const text = textOf(content(h));
    assert.ok(text.indexOf('Partial coverage') >= 0);
    assert.ok(hasClass(statCard(h, 'Reserve (not in net)'), 'dss-stat-reserve'));
    assert.ok(!hasClass(statCard(h, 'Net profit or loss'), 'dss-stat-reserve'));
    assert.ok(nodesWith(h, 'dss-section-title').some(node => node.textContent === 'Coverage'));
});

test('premium finance: battle rows mark the reconciliation state and keep eight cells', async () => {
    const items = ['match', 'mismatch', 'native_only', 'unavailable'].map(state => finItem({ reconciliation: state }));
    const h = await openFinance(finValue(null, { palette: true, items }));
    const rows = nodesWith(h, 'dss-row-body').filter(row => row.children.length === 8);
    assert.equal(rows.length, 4);
    assert.deepEqual(rows.map(row => row.children[7].className.replace(/^.*dss-recon-/, '')),
        ['match', 'mismatch', 'native_only', 'unavailable']);
});

test('Finance shows independent eligibility, matched total, provenance and reserve without deriving net in the view', async () => {
    const mismatch = finItem({authoritative_net: 900, calculated_net: 800, effective_net: 900,
        net_source: 'native', reconciliation: 'mismatch'});
    const summary = finSummary({battles: 4, gross: finMetric(12000, 4, 4), net: finMetric(1800, 3, 4),
        matched: {battles: 2, total_expenses: 3300}, average_net: 600, reserve: finMetric(850, 1, 4),
        net_source: {native: 2, derived: 1}, reconciliation: {match: 1, mismatch: 1, derived_only: 1, unavailable: 1}});
    const h = await openFinance(finValue(summary, {items: [mismatch]}));
    const caption = label => statCard(h, label).children[2].textContent;
    assert.equal(caption('Net profit or loss'), 'on 3 of 4 battles');
    assert.equal(caption('Gross income'), 'on 4 of 4 battles');
    assert.equal(caption('Expenses (matched)'), 'on 2 of 4 battles');
    assert.equal(caption('Reserve (not in net)'), 'on 1 of 4 battles');
    assert.equal(finValueOf(h, 'Net profit or loss').textContent, '+1 800');
    assert.equal(finValueOf(h, 'Average net').textContent, '+600');
    assert.equal(finValueOf(h, 'Reserve (not in net)').textContent, '850');
    assert.ok(textOf(h.part('dss-fin-expense-total')).includes('3 300'));
    assert.ok(textOf(content(h)).includes('Net source: native 2 · derived 1'));
    assert.ok(textOf(content(h)).includes('Reconciliation: Match 1 · Mismatch 1 · Derived only 1 · Unavailable 1'));
    assert.equal(h.part('dss-recon-mismatch').title, 'Native +900 · Derived +800');
    assert.deepEqual(h.part('dss-recon-mismatch').children.map(node => node.textContent), ['Native +900', 'Derived +800']);
    const complete = await openFinance(finValue(finSummary({battles: 1,
        gross: finMetric(19140, 1, 1), net: finMetric(-29529, 1, 1), matched: {battles: 1, total_expenses: 48669}})));
    assert.equal(complete.part('dss-coverage-fill').style.width, '100.0%');
    assert.ok(!textOf(content(complete)).includes('Partial coverage'));
    await h.lifecycle.destroy();
    await complete.lifecycle.destroy();
});

test('Finance reuses native credits and vehicle identity, including unknown battle vehicles and disposal', async () => {
    const credits = 'gui/maps/icons/library/currency/credits_24x24.png';
    const vehicle = {vehicle_id: '23041', name: 'Tiger I mit langem Namen', tier: 11,
        class: 'heavyTank', icon: 'germany:G04_PzVI_Tiger_I'};
    const h = await openFinance(finValue(null, {
        vehicles: [{vehicle, summary: finSummary()}], items: [finItem(), finItem({arena_id: '2', vehicle_id: '88'})]
    }), env => {
        env.window.innerWidth = 920;
        addColumnAt(env, 590, 300, [box(590, 120, 300, 225)]);
        env.window.R = { images: { gui: { maps: { icons: {
            library: { currency: { credits_24x24: () => 'img://' + credits } }
        } } } } };
    });
    assert.ok(parseFloat(panelOf(h).style.width) < 670);
    nodesWith(h, 'dss-fin-table').forEach(node => assert.equal(node.getAttribute('tabindex'), '0'));
    assert.equal(nodesWith(h, 'dss-vehicle-identity').length, 3);
    assert.equal(nodesWith(h, 'dss-vehicle-tier').length, 2);
    assert.ok(textOf(h.part('dss-fin-battles')).includes('Vehicle 88'));
    assert.equal(h.part('dss-vehicle-name-text').title, vehicle.name);
    assert.match(h.part('dss-native-vehicle-image').src, /vehicle\/contour\/germany-G04_PzVI_Tiger_I\.png$/);
    assert.equal(h.part('dss-native-stat-credits').src, 'img://' + credits);
    const average = statCard(h, 'Average net').children[0].children[0];
    assert.equal(average.style.visibility, undefined);
    h.part('dss-native-stat-credits').listeners.error[0]();
    const retry = h.part('dss-native-stat-credits');
    assert.equal(retry.src, 'coui://' + credits);
    retry.listeners.load[0]();
    assert.equal(retry.style.opacity, '1');
    const awaiting = nodesWith(h, 'dss-native-stat-credits').find(image => image !== retry);
    awaiting.listeners.error[0]();
    assert.ok(nodesWith(h, 'dss-ico-fin-credits').some(icon => icon.style.visibility !== 'hidden'));
    const contour = h.part('dss-native-vehicle-image');
    const stale = contour.listeners.load[0];
    await h.lifecycle.destroy();
    stale();
    assert.equal(contour.style.opacity, '0');
    assert.equal(contour.listeners.load.length, 0);
    assert.equal(h.part('dss-finance'), null);
});

test('premium theme: the new assembled rules use rem only and keep the panel inside the existing safety guards', async () => {
    const css = GAMEFACE.css;
    const theme = css.slice(css.indexOf('/* Phase 14C premium theme'));
    assert.ok(theme.length > 1000);
    assert.deepEqual(theme.match(/[0-9.]+em\b/g) || [], [], 'no em units');
    assert.ok(theme.indexOf('px') < 0 || !/[0-9]px/.test(theme.replace(/1px solid/g, '')), 'borders only use 1px');
    assert.ok(/PANEL_MIN_UNITS = 420/.test(SCRIPT) && /PANEL_MIN_HEIGHT_UNITS = 240/.test(SCRIPT), 'placement guards are unchanged');
    assert.ok(!/(^|[^-])animation\s*:|@keyframes|transition\s*:/.test(css), 'no animation');
});

test('refinement: the header chip states the scope and the period summary carries the real battle count', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    assert.equal(nodesWith(h, 'dss-period-summary')[0].textContent, '', 'no count before the overview loads');
    h.respond(last(h), overviewValue(FULL_SUMMARY));
    assert.equal(nodesWith(h, 'dss-period-summary')[0].textContent, '4 battles');
    const chip = nodesWith(h, 'dss-state')[0];
    assert.equal(chip.textContent, 'Current');
    assert.notEqual(chip.style.display, 'none', 'shown for the current session');
    assert.ok(!/live/i.test(chip.textContent + chip.title), 'it never claims live updates');
    assert.equal(nodesWith(h, 'dss-head-period').length, 0, 'the redundant period pill is gone');
    const periods = nodesWith(h, 'dss-period');
    assert.ok(hasClass(periods[0], 'dss-period-first') && hasClass(periods[3], 'dss-period-last'), 'grouped selector');
    clickNode(nodeByText(h, 'dss-period', '24H'));
    assert.equal(chip.style.display, 'none', 'hidden for a rolling period');
    assert.equal(nodesWith(h, 'dss-period-summary')[0].textContent, 'Battles in the last 24 hours', 'a stale count is not reused');
    clickNode(nodeByText(h, 'dss-period', 'Current Session'));
    assert.equal(chip.style.display, 'block', 'Phase 16H.2: returning to the current session shows the chip again');
});

test('Gameface compatibility: no display:inline-block and no max-width:none in the assembled resources (Phase 16H.2)', () => {
    assert.ok(!/inline-block/.test(SCRIPT) && !/inline-block/.test(GAMEFACE.css), 'the client rejects display:inline-block');
    assert.ok(!/max-width\s*:\s*none/.test(GAMEFACE.css), 'the client rejects max-width:none');
    assert.ok(!/dashed/.test(GAMEFACE.css), 'the client rejects dashed border styles (Phase 16H.3)');
    assert.ok(!/@font-face|DSSWarhelios|Arial|sans-serif/.test(GAMEFACE.css), 'no own font registration or unregistered fallback families (Phase 16H.5)');
    const families = GAMEFACE.css.match(/font-family\s*:[^;]+/g) || [];
    assert.ok(families.length === 6 && families.every(f => /font-family\s*:\s*Warhelios$/.test(f)), 'the native Warhelios family only: ' + families.join(' | '));
    assert.ok(/\.dss-chip \{\s*align-self: flex-start;/.test(GAMEFACE.css), 'the WN8 badge sizes to its text outside Overview too (Phase 16H.3)');
    const values = (SCRIPT.match(/style\.display\s*=\s*[^;]+/g) || []).join(' ');
    assert.ok(!/inline/.test(values), 'only block, flex and none are assigned to style.display');
});

test('refinement: finance headline cards state how many battles each value covers', async () => {
    const h = await openFinance(finValue(null, { palette: true }));
    const caption = label => statCard(h, label).children.filter(node => hasClass(node, 'dss-caption')).map(node => node.textContent);
    ['Gross income', 'Expenses (matched)', 'Net profit or loss'].forEach(label => {
        assert.equal(caption(label).length, 1, label);
        assert.ok(/^on \d+ of \d+ battles$|^coverage unavailable$/.test(caption(label)[0]), caption(label)[0]);
    });
    assert.equal(statCard(h, 'Gross income').children[0].textContent, 'Gross income', 'label stays first');
});

test('summary freshness: the period summary and footer never show a count from an older revision, instance or account', async () => {
    const summaryText = h => nodesWith(h, 'dss-period-summary')[0].textContent;
    const footer = h => nodesWith(h, 'dss-footer-text')[0].textContent;
    // A newer revision drops the cached count until the refetched overview replaces it.
    let h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue(FULL_SUMMARY));
    assert.equal(summaryText(h), '4 battles');
    h.invalidate(5);
    assert.equal(summaryText(h), '', 'the old count is not shown while the new revision loads');
    assert.equal(footer(h), 'WNX unavailable');
    h.respond(last(h), overviewValue(Object.assign({}, FULL_SUMMARY, { battles: 9 }), '5'));
    assert.equal(summaryText(h), '9 battles');
    // A new instance (the view was recreated) starts with no count.
    h.changeInstance('hangar#7', 2);
    assert.equal(summaryText(h), '', 'a new instance never inherits the previous count');
    assert.equal(footer(h), 'WNX unavailable');
    // An account that becomes unavailable drops the count and keeps it dropped.
    h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue(FULL_SUMMARY));
    h.invalidate(6, false);
    assert.equal(summaryText(h), '');
    assert.equal(footer(h), 'WNX unavailable');
    // An account_unavailable response to a later request does the same.
    h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue(FULL_SUMMARY));
    clickNode(nodeByText(h, 'dss-area', 'Vehicles'));
    h.respond(last(h), { ok: false, error: 'account_unavailable' });
    assert.equal(summaryText(h), '');
    // A reset drops the count of the previous session; a period change never reuses another period's count.
    h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue(FULL_SUMMARY));
    clickNode(nodeByText(h, 'dss-reset', 'Reset current session'));
    clickNode(nodeByText(h, 'dss-confirm-go', 'Reset session'));
    h.respond(last(h), { revision: '2', as_of: 1700000001,
        session: { type: 'current', started_at: 1700000001, generated_at: 1700000001 } });
    assert.equal(summaryText(h), '', 'the pre-reset count is gone until the refreshed overview arrives');
    h.respond(last(h), overviewValue(Object.assign({}, FULL_SUMMARY, { battles: 0 }), '2'));
    assert.equal(summaryText(h), '0 battles');
    clickNode(nodeByText(h, 'dss-period', '7D'));
    assert.equal(summaryText(h), 'Battles in the last 7 days');
});

// ---- Phase 15C.8: adaptive panel geometry (synthetic rectangles; not a native measurement) -------------------------------
const DEFAULT_COLUMN = env => addColumn(env, [box(1500, 200, 300, 200), box(1500, 400, 300, 100)], 300);
function resizeNow(h) {
    h.env.listeners.window.listeners.resize.forEach(callback => callback());
    h.env.advance(0);
}
function geometry(h) {
    const panel = panelOf(h), left = parseFloat(panel.style.left), top = parseFloat(panel.style.top);
    return { state: panel.getAttribute('data-dss-panel'), mode: panel.getAttribute('data-dss-geometry'), left, top,
        width: parseFloat(panel.style.width), height: parseFloat(panel.style.height),
        right: left + parseFloat(panel.style.width), bottom: top + parseFloat(panel.style.height) };
}

test('adaptive layout: a single-row carousel keeps a positive clearance and the panel grows upward', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    const g = geometry(h);
    assert.deepEqual([g.width, g.height, g.mode], [900, 600, 'adaptive']);
    assert.equal(1000 - g.bottom, 12, 'twelve units above the carousel');
    assert.ok(g.top < 508, 'started above the card top (grew upward)');
    assert.ok(g.top >= 200, 'never above the mission column top');
    assert.equal(1500 - g.right, 8, 'eight units from the mission column');
});

test('adaptive layout: a double-row or resized carousel is followed on the next layout pass', async () => {
    let carousel = null;
    const h = await openHarness(env => { DEFAULT_COLUMN(env); carousel = addCarousel(env, box(0, 1000, 1920, 80)); });
    clickNode(h.part('dss-widget'));
    assert.equal(geometry(h).bottom, 988);
    carousel.box = box(0, 900, 1920, 180);   // a second carousel row
    resizeNow(h);
    let g = geometry(h);
    assert.equal(g.bottom, 888, 'bottom follows the measured carousel top minus the clearance');
    assert.equal(g.height, 600);
    assert.equal(g.top, 288);
    carousel.box = box(0, 760, 1920, 320);   // a much taller one: the panel shrinks to the room above the card, never overlaps
    resizeNow(h);
    g = geometry(h);
    assert.equal(g.bottom, 748);
    assert.equal(g.top, 200, 'stopped at the column top');
    assert.equal(g.height, 548);
    carousel.box = box(0, 560, 1920, 520);   // the highest strip still taken for the carousel (lower half of the viewport)
    resizeNow(h);
    g = geometry(h);
    assert.deepEqual([g.top, g.bottom, g.height], [200, 548, 348]);
    carousel.box = box(0, 440, 1920, 640);   // in the upper half it is no longer taken for the carousel: conservative fallback
    resizeNow(h);
    assert.equal(panelOf(h).style.display, 'none', 'the fallback reserve leaves 212 units here, below the minimum');
    assert.equal(panelOf(h).getAttribute('data-dss-panel'), 'height_insufficient');
});

test('adaptive layout: a hidden carousel leaves only the viewport margin', async () => {
    const h = await openHarness(env => { DEFAULT_COLUMN(env); addCarousel(env, box(0, 1000, 0, 0)); });
    clickNode(h.part('dss-widget'));
    const g = geometry(h);
    assert.deepEqual([g.mode, g.height, g.bottom], ['adaptive', 600, 1072]);
    assert.equal(g.top, 472, 'grew upward only as far as needed');
});

test('adaptive layout: an unmeasurable carousel falls back to the conservative Phase 14C size', async () => {
    const cases = {
        'none found': () => ({ carousel: false }),
        'ambiguous pair': () => ({ extra: env => { addCarousel(env, box(0, 1000, 1920, 80)); addCarousel(env, box(0, 1010, 1920, 70)); } }),
        'invalid rectangle': () => ({ extra: env => { addCarousel(env, { left: 0, top: NaN, right: 1920, bottom: 1080, width: 1920, height: 80 }); } })
    };
    for (const name of Object.keys(cases)) {
        const spec = cases[name]();
        const h = await mount({ carousel: spec.carousel, setup: env => { DEFAULT_COLUMN(env); if (spec.extra) { spec.extra(env); } } });
        h.env.window.innerHeight = 1440;
        h.env.advance(0);
        h.respond(h.requests()[0], card());
        h.env.advance(0);
        resizeNow(h);
        clickNode(h.part('dss-widget'));
        const g = geometry(h);
        assert.equal(g.mode, 'fallback', name);
        assert.deepEqual([g.width, g.height, g.top], [760, 480, 508], name);
        assert.ok(g.bottom <= 1440 - 360, name + ': the reserve for an unmeasured carousel is kept');
    }
});

test('adaptive layout: a fallback panel that cannot keep the reserve is hidden, not forced', async () => {
    const h = await mount({ carousel: false, setup: DEFAULT_COLUMN });
    h.env.advance(0);
    h.respond(h.requests()[0], card());
    h.env.advance(0);
    clickNode(h.part('dss-widget'));   // 1080 high: 1080 - 360 - 508 = 212 units, below the 240 minimum
    assert.equal(panelOf(h).style.display, 'none');
    assert.equal(panelOf(h).getAttribute('data-dss-panel'), 'height_insufficient');
});

test('adaptive layout: the logical unit scales every dimension and the room caps the width', async () => {
    const h = await mount({ setup: env => addColumnAt(env, 1400, 400, [box(1400, 150, 400, 200), box(1400, 350, 400, 100)]) });
    h.env.rootFontSize = '24px';   // unit 1.5
    h.env.advance(0);
    h.respond(h.requests()[0], card());
    h.env.advance(0);
    resizeNow(h);
    clickNode(h.part('dss-widget'));
    const g = geometry(h);
    assert.equal(h.part('dss-widget').style.fontSize, '1.5px');
    assert.equal(1400 - g.right, 12, 'eight units = 12 px: ' + JSON.stringify(g));
    assert.equal(g.width, 1350, '900 units');
    assert.equal(1000 - g.bottom, 18, 'twelve units of clearance');
    assert.ok(g.top >= 150);
});

test('adaptive layout: narrow room reduces the width, then hides the panel below the minimum', async () => {
    const h = await mount({ setup: env => addColumnAt(env, 700, 300, [box(700, 200, 300, 200), box(700, 400, 300, 100)]) });
    h.env.advance(0);
    h.respond(h.requests()[0], card());
    h.env.advance(0);
    clickNode(h.part('dss-widget'));
    const g = geometry(h);
    assert.equal(g.width, 700 - 8 - 8, 'the room between the viewport margin and the 8 unit gap');
    assert.equal(g.right, 692);
    assert.ok(g.left >= 8);
    const tight = await mount({ setup: env => addColumnAt(env, 430, 300, [box(430, 200, 300, 200), box(430, 400, 300, 100)]) });
    tight.env.advance(0);
    tight.respond(tight.requests()[0], card());
    tight.env.advance(0);
    clickNode(tight.part('dss-widget'));
    assert.equal(panelOf(tight).style.display, 'none');
    assert.equal(panelOf(tight).getAttribute('data-dss-panel'), 'space_insufficient');
});

test('adaptive layout: wide panels get the roomy text class and a weighted share of extra list width', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue(FULL_SUMMARY));
    assert.ok(hasClass(panelOf(h), 'dss-roomy'));
    clickNode(nodeByText(h, 'dss-area', 'History'));
    h.respond(last(h), pageValue([{ arena_unique_id: '1', battle_started_at: 1700000000, map_name: 'Ruinberg', result: 'victory',
        damage_dealt: 1000, assistance_total: 10, kills: 1, base_xp: 100, vehicle_id: '23041' }], 1, 0, null));
    const head = queryAll(h.doc.body, '.dss-row-head')[0];
    const widths = head.children.map(node => parseFloat(node.style.width));
    // widthExtra = 900 - 760 = 140 units, shared by weight (floor of each share): the text columns take the most.
    assert.deepEqual(widths.slice(0, 4), [83 + 8, 191 + 56, 115 + 35, 76], 'time, vehicle and map grow; the result column does not');
    assert.equal(widths[4], 54 + 9);
    const grown = widths.reduce((sum, width) => sum + width, 0) - [83, 191, 115, 76, 54, 50, 39, 51, 55, 44].reduce((sum, width) => sum + width, 0);
    assert.ok(grown <= 140 && grown >= 140 - 10, 'the extra is shared out, never exceeded: ' + grown);
    // A narrower room keeps the design widths.
    const narrow = await mount({ setup: env => addColumnAt(env, 760, 300, [box(760, 200, 300, 200), box(760, 400, 300, 100)]) });
    narrow.env.advance(0);
    narrow.respond(narrow.requests()[0], card());
    narrow.env.advance(0);
    clickNode(narrow.part('dss-widget'));
    narrow.respond(last(narrow), overviewValue(FULL_SUMMARY));
    assert.ok(!hasClass(panelOf(narrow), 'dss-roomy'));
});

test('adaptive layout: repeated open and close and disposal leave no listeners or timers, and the geometry is logged once per change', async () => {
    const h = await openHarness();
    for (let i = 0; i < 4; i++) {
        clickNode(h.part('dss-widget'));
        assert.equal(panelOf(h).style.display, 'flex');
        clickNode(h.part('dss-close'));
        assert.equal(panelOf(h).style.display, 'none');
    }
    clickNode(h.part('dss-widget'));
    resizeNow(h);
    resizeNow(h);
    const lines = h.env.logs.filter(line => line.indexOf('panel adaptive') >= 0);
    assert.equal(lines.length, 1, 'one line for an unchanged geometry: ' + lines.join(' | '));
    await h.lifecycle.destroy();
    assert.equal(h.env.timers.length, 0);
    assert.equal(h.env.listeners.window.listeners.resize.length, 0);
    assert.equal(h.doc.querySelector('.dss-panel'), null);
});

test('Phase 17.1: the win-rate label is lifted only when its colour is too dark, keeps its hue and the rating semantics', async () => {
    const lum = hex => { const c = [1, 3, 5].map(i => parseInt(hex.substr(i, 2), 16) / 255).map(v => v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4)); return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]; };
    const colours = ['#930D0D', '#CD3333', '#D042F3', '#F8F5E0', '#779a51'];
    for (const colour of colours) {
        for (const rate of [0, 42.9, 50, 100]) {
            const h = await openHarness();
            clickNode(h.part('dss-widget'));
            h.respond(last(h), overviewValue(Object.assign({}, FULL_SUMMARY, { win_rate: rate, classes: Object.assign({}, FULL_SUMMARY.classes, { win_rate: cls('x', colour) }) })));
            const label = statCard(h, 'Win rate').children[1];
            assert.equal(label.textContent, rate.toFixed(1) + '%');
            const shown = label.style.color;
            assert.match(shown, /^#[0-9a-f]{6}$/i);
            assert.ok(lum(shown) >= 0.22 || lum(shown) >= lum(colour), colour + ' -> ' + shown);
            if (lum(colour) >= 0.22) { assert.equal(shown.toLowerCase(), colour.toLowerCase(), 'readable colours are unchanged'); }
            else { assert.ok(lum(shown) > lum(colour), 'a dark colour is lifted'); }
        }
    }
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue(Object.assign({}, FULL_SUMMARY, { win_rate: null })));
    assert.equal(statCard(h, 'Win rate').children[1].textContent, '—');
});

test('Phase 17.1: ring label box shares the ring axis; History date/time and Finance value/coverage use flex columns; portrait scale is explicit', async () => {
    const css = GAMEFACE.css;
    assert.match(css, /\.dss-overview \.dss-hero-rate \.dss-value \{[^}]*left: 50%;[^}]*width: 70rem;[^}]*margin-left: -35rem;[^}]*text-align: center;/);
    assert.match(css, /\.dss-svg-ring svg \{ width: 100%; height: 100%; \}/);
    assert.match(css, /\.dss-history-list \.dss-history-date \{ display: flex; flex-direction: column;/);
    assert.match(css, /\.dss-fin-table \.dss-fin-stack \{ display: flex; flex-direction: column; align-items: flex-end;/);
    assert.match(css, /\.dss-vehicle-detail \.dss-vehicle-art \.dss-native-vehicle-image \{\s*width: 126\.7%;\s*height: 152%;\s*left: -12%;\s*top: -34%;/);
    assert.ok(!/display: inline-block|display: table/.test(css));
    const h = await openFinance(finValue(null, { palette: true }));
    const stacked = queryAll(h.doc.body, '.dss-fin-stack');
    assert.equal(stacked.length, 2, 'gross and net cells of the profitability row');
    stacked.forEach(node => {
        assert.equal(node.children.length, 2);
        assert.ok(hasClass(node.children[0], 'dss-fin-table-value') && hasClass(node.children[1], 'dss-fin-table-caption'));
    });
});

test('Phase 17.4: Vehicles and Vehicle detail win-rate text is readable; the detail ring label fits its ring', async () => {
    const lum = hex => { const c = [1, 3, 5].map(i => parseInt(hex.substr(i, 2), 16) / 255).map(v => v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4)); return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]; };
    for (const rate of [0, 42.9, 50, 100, null]) {
        for (const colour of ['#930D0D', '#CD3333', '#779a51']) {
            const h = await openHarness();
            clickNode(h.part('dss-widget'));
            h.respond(last(h), withPalette(overviewValue(COLOURED_SUMMARY)));
            clickNode(nodeByText(h, 'dss-area', 'Vehicles'));
            const item = vehicleItem('23041', 'BT-5', 8);
            item.summary.win_rate = rate;
            item.summary.classes = {win_rate: cls('x', colour)};
            h.respond(last(h), withPalette(pageValue([item], 1, 0, null)));
            const cell = queryAll(h.doc.body, '.dss-row-body')[0].children[3];
            assert.equal(cell.textContent, rate === null ? '—' : rate.toFixed(1) + '%');
            const shown = cell.style.color;
            assert.match(shown, /^#[0-9a-f]{6}$/i);
            if (lum(colour) >= 0.22) { assert.equal(shown.toLowerCase(), colour.toLowerCase()); }
            else { assert.ok(lum(shown) >= 0.22 || lum(shown) > lum(colour), colour + ' -> ' + shown); }
            await h.lifecycle.destroy();
        }
    }
    // Vehicle detail uses the same readable lift and the smaller label of the tick ring.
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), withPalette(overviewValue(COLOURED_SUMMARY)));
    clickNode(nodeByText(h, 'dss-area', 'Vehicles'));
    const entry = vehicleItem('7', 'BT-5', 8);
    entry.summary.win_rate = 42.9;
    entry.summary.classes = Object.assign({}, entry.summary.classes, {win_rate: cls('Very Bad', '#930D0D')});
    h.respond(last(h), withPalette(pageValue([entry], 1, 0, null)));
    clickNode(h.part('dss-vehicle'));
    h.respond(last(h), withPalette({ revision: '1', as_of: 1700000000,
        session: { type: 'current', started_at: 1, generated_at: 1 }, vehicle: entry.vehicle, summary: entry.summary }));
    const label = statCard(h, 'Win rate').children[1];
    assert.equal(label.textContent, '42.9%');
    assert.equal(label.style.color, '#be6e6e');
    const css = GAMEFACE.css;
    assert.match(css, /\.dss-hero-rate \.dss-value \{[^}]*font-size: 14rem;/);
    assert.match(css, /\.dss-roomy \.dss-hero-rate \.dss-value \{ font-size: 14rem;/);
    assert.match(css, /\.dss-roomy \.dss-overview \.dss-hero-rate \.dss-value \{ font-size: 16rem;/);
    assert.ok(!/display: inline-block|max-width: none|dashed/.test(css));
});

test('Phase 17.6: mouse wheel moves the panel content in the native direction, within bounds, once per event', async () => {
    const h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue(FULL_SUMMARY));
    const content = h.part('dss-content');
    assert.equal((content.listeners.wheel || []).length, 1, 'exactly one wheel subscription');
    const wheel = (props) => {
        const event = Object.assign({ defaultPrevented: false, prevented: 0, stopped: 0,
            preventDefault() { this.prevented += 1; }, stopPropagation() { this.stopped += 1; } }, props);
        content.listeners.wheel.forEach(listener => listener(event));
        return event;
    };
    content.scrollHeight = 1000; content.clientHeight = 300; content.scrollTop = 400;
    // Native Gameface: positive deltaY is wheel-up, which must move toward the top.
    let event = wheel({ deltaY: 100 });
    assert.ok(content.scrollTop < 400, 'wheel up decreases scrollTop');
    assert.equal(event.prevented, 1); assert.equal(event.stopped, 1);
    const afterUp = content.scrollTop;
    assert.ok(400 - afterUp > 0 && 400 - afterUp <= 120 * 4, 'one fixed step per event: ' + (400 - afterUp));
    event = wheel({ deltaY: -100 });
    assert.equal(content.scrollTop, 400, 'wheel down moves the same step toward the end');
    // Legacy wheelDelta: positive is wheel-up.
    wheel({ wheelDelta: 120 });
    assert.equal(content.scrollTop, afterUp);
    wheel({ wheelDelta: -120 });
    assert.equal(content.scrollTop, 400);
    // Zero delta, horizontal-only delta and an already handled event do not move or consume anything.
    for (const props of [{ deltaY: 0 }, { deltaX: 80, deltaY: 0 }, {}, { deltaY: 100, defaultPrevented: true }]) {
        event = wheel(props);
        assert.equal(content.scrollTop, 400, JSON.stringify(props));
        assert.equal(event.prevented, 0);
    }
    // Bounds: clamped at both ends; nothing is consumed once there is no movement left.
    content.scrollTop = 20; wheel({ deltaY: 5000 });
    assert.equal(content.scrollTop, 0);
    event = wheel({ deltaY: 100 });
    assert.equal(content.scrollTop, 0); assert.equal(event.prevented, 0, 'at the top the event is left alone');
    content.scrollTop = 690; wheel({ deltaY: -5000 });
    assert.equal(content.scrollTop, 700);
    event = wheel({ deltaY: -100 });
    assert.equal(content.scrollTop, 700); assert.equal(event.prevented, 0, 'at the bottom the event is left alone');
    // Content that does not overflow never moves.
    content.scrollHeight = 300; content.scrollTop = 0;
    wheel({ deltaY: -100 }); assert.equal(content.scrollTop, 0);
    // The same single node serves every tab (Vehicles, History, Finance, detail), so switching tabs adds no subscription.
    clickNode(nodeByText(h, 'dss-area', 'Vehicles'));
    assert.equal(h.part('dss-content'), content);
    assert.equal(content.listeners.wheel.length, 1);
    // Disposal removes the listener.
    await h.lifecycle.destroy();
    assert.equal(content.listeners.wheel.length, 0);
});

test('Phase 17.7: History pages carry eleven battles; Vehicles and Finance keep eight; pager states and offsets stay consistent', async () => {
    const battle = n => ({ arena_id: String(1000 + n), vehicle_id: '23041', battle_started_at: 1796007148 - n * 60,
        map_name: 'M' + (100 + n), result: n % 2 ? 'victory' : 'defeat', damage_dealt: 1000 + n, assistance_total: 0, kills: 1, base_xp: 100,
        wn8: { value: 3000 }, wnx: { value: null }, vehicle: { name: 'BT-5' } });
    const openHistory = async total => {
        const h = await openHarness();
        clickNode(h.part('dss-widget'));
        h.respond(last(h), overviewValue(FULL_SUMMARY));
        clickNode(nodeByText(h, 'dss-area', 'History'));
        return h;
    };
    const rows = h => queryAll(h.doc.body, '.dss-row-body').length;
    const info = h => textOf(h.part('dss-pager'));
    const nav = (h, label) => nodeByText(h, 'dss-page', label);
    // Fifteen battles: 11 + 4, no gap and no duplicate between the pages, newest first.
    let h = await openHistory();
    assert.equal(last(h).operation, 'history_page');
    assert.deepEqual(last(h).args, { period: 'current', offset: 0, limit: 11 });
    const all = Array.from({ length: 15 }, (_, i) => battle(i));
    h.respond(last(h), pageValue(all.slice(0, 11), 15, 0, 11));
    assert.equal(rows(h), 11);
    assert.ok(info(h).includes('Page 1 of 2') && info(h).includes('15 battles'), info(h));
    assert.ok(hasClass(nav(h, 'Previous'), 'dss-off') && !hasClass(nav(h, 'Next'), 'dss-off'));
    clickNode(nav(h, 'Next'));
    assert.deepEqual(last(h).args, { period: 'current', offset: 11, limit: 11, revision: '1' });
    h.respond(last(h), pageValue(all.slice(11), 15, 11, null));
    assert.equal(rows(h), 4, 'final page holds the remaining records');
    assert.ok(info(h).includes('Page 2 of 2'), info(h));
    assert.ok(!hasClass(nav(h, 'Previous'), 'dss-off') && hasClass(nav(h, 'Next'), 'dss-off'));
    const shown = textOf(content(h));
    all.slice(11).forEach(item => assert.ok(shown.includes(item.map_name)));
    all.slice(0, 11).forEach(item => assert.ok(!shown.includes(item.map_name), item.map_name + ' must not repeat on page 2'));
    clickNode(nav(h, 'Previous'));
    assert.equal(last(h).args.offset, 0, 'Previous returns to the first page (offset − 11, clamped at 0)');
    await h.lifecycle.destroy();
    // Boundary sizes: empty, one record, exactly one full page, one beyond a full page.
    for (const [total, expectRows, expectPages] of [[0, 0, 1], [1, 1, 1], [11, 11, 1], [12, 11, 2]]) {
        h = await openHistory();
        h.respond(last(h), pageValue(Array.from({ length: Math.min(total, 11) }, (_, i) => battle(i)), total, 0, total > 11 ? 11 : null));
        assert.equal(rows(h), expectRows, 'rows for ' + total);
        if (total > 0) { assert.ok(info(h).includes('Page 1 of ' + expectPages), info(h)); }
        if (total > 0) {
            assert.equal(hasClass(nav(h, 'Next'), 'dss-off'), total <= 11);
            assert.ok(hasClass(nav(h, 'Previous'), 'dss-off'));
        } else {
            assert.ok(textOf(content(h)).length > 0, 'the empty state is explicit');
        }
        await h.lifecycle.destroy();
    }
    // A period change goes back to the first page with the same capacity.
    h = await openHistory();
    h.respond(last(h), pageValue(all.slice(0, 11), 15, 0, 11));
    clickNode(nav(h, 'Next'));
    h.respond(last(h), pageValue(all.slice(11), 15, 11, null));
    clickNode(nodeByText(h, 'dss-period', '7D'));
    assert.deepEqual(last(h).args, { period: '7d', offset: 0, limit: 11 });
    await h.lifecycle.destroy();
    // Vehicles and Finance are unchanged.
    h = await openHarness();
    clickNode(h.part('dss-widget'));
    h.respond(last(h), overviewValue(FULL_SUMMARY));
    clickNode(nodeByText(h, 'dss-area', 'Vehicles'));
    assert.equal(last(h).args.limit, 8);
    h.respond(last(h), pageValue([vehicleItem('1', 'BT-5', 2)], 1, 0, null));
    clickNode(nodeByText(h, 'dss-area', 'Finance'));
    assert.equal(last(h).operation, 'finance');
    assert.equal(last(h).args.limit, 8);
    await h.lifecycle.destroy();
});

async function run() {
    let failures = 0;
    for (const item of tests) {
        try {
            await item.body();
            console.log('ok - ' + item.name);
        } catch (error) {
            failures += 1;
            console.log('not ok - ' + item.name + '\n' + (error && error.stack ? error.stack : error));
        }
    }
    console.log(tests.length - failures + ' of ' + tests.length + ' harness tests passed');
    if (failures) { process.exitCode = 1; }
}

run();
