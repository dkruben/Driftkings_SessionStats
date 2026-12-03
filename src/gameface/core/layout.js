function finite(value) { return typeof value === 'number' && isFinite(value); }

// Same unit rule as the Marks on Gun card: the native scaled rem, with browser defaults reduced.
function unitOf(window) {
    var unit = parseFloat(window.getComputedStyle(window.document.documentElement).fontSize) || 1;
    if (unit >= 4) { unit /= 16; }
    return unit;
}

function shown(window, element) {
    var style = window.getComputedStyle(element);
    return style.display !== 'none' && style.visibility !== 'hidden' && !(parseFloat(style.opacity) < 0.05);
}

// The vehicle carousel, found the way the native 15C.3 probe did: a node that is either marked semantically
// (data-test-id or aria-label) or has the carousel controls beside it, spanning at least half the viewport in its lower half.
// Returns {state: 'found', node, left, right, top, bottom} for one reliable strip, {state: 'hidden'} when the only corroborated
// candidate takes no space, and {state: 'unknown'} for no candidate, an ambiguous pair or an invalid rectangle. Never guesses.
function carouselState(window, doc) {
    var nodes = doc.querySelectorAll(carouselSelector), found = null, hidden = 0, i, node, box, parent, semantic, controls;
    for (i = 0; i < nodes.length; i++) {
        node = nodes[i];
        parent = node.parentNode;
        semantic = node.getAttribute('data-test-id') === 'vehicle-carousel' || node.getAttribute('aria-label') === 'Vehicle carousel';
        controls = parent && parent.querySelector ? parent.querySelector(carouselControlsSelector) : null;
        if (!semantic && !controls) { continue; }
        box = node.getBoundingClientRect();
        if (!box || !finite(box.top) || !finite(box.left) || !finite(box.right) || !finite(box.bottom)) { return {state: 'unknown'}; }
        if (box.right - box.left <= 0 || box.bottom - box.top <= 0 || !shown(window, node)) { hidden++; continue; }
        if (box.top < window.innerHeight / 2 || box.right - box.left < window.innerWidth / 2) { continue; }
        if (found) { return {state: 'unknown'}; }
        found = {state: 'found', node: node, left: box.left, right: box.right, top: box.top, bottom: box.bottom};
    }
    if (found) { return found; }
    return {state: hidden ? 'hidden' : 'unknown'};
}

// The panel rectangle, from measured rectangles only (pure: no DOM access, so it is tested directly).
//   unit: px per logical unit; left/top: the SessionStats card (its left is the mission column's left edge, its top is below the
//   last visible mission member); viewport: {width, height}; columnTop: the mission column's top edge or null; carousel:
//   the carouselState result.
// The right edge is the card's left minus GAP_UNITS, so the panel never touches the mission column. The bottom is the viewport
// bottom minus the margin and, when a reliable carousel overlaps the panel's span, the carousel top minus
// CAROUSEL_CLEARANCE_UNITS. If the panel is too tall for the room under the card it grows upward, never above the mission
// column's top (nor the viewport margin). Without a reliable carousel it keeps the Phase 14C size, starts at the card and stops
// FALLBACK_RESERVE_UNITS above the viewport bottom ('fallback'). A hidden carousel leaves only the viewport bottom ('adaptive').
// state is 'open', 'space_insufficient' or 'height_insufficient'; nothing is forced below the minimum sizes.
function panelGeometry(g) {
    var u = g.unit, gap = GAP_UNITS * u, margin = MARGIN_UNITS * u, view = g.viewport;
    var out = {state: 'open', mode: 'adaptive', left: 0, top: 0, width: 0, height: 0, bottom: 0, clearance: null};
    var right = g.left - gap, room = right - margin;
    if (!(u > 0) || !finite(right) || !finite(g.top) || !finite(view.width) || !finite(view.height)) {
        out.state = 'space_insufficient';
        return out;
    }
    var car = g.carousel || {state: 'unknown'}, reliable = car.state === 'found' || car.state === 'hidden';
    var preferW = (reliable ? PANEL_UNITS : PANEL_BASE_UNITS) * u, preferH = (reliable ? PANEL_HEIGHT_UNITS : PANEL_BASE_HEIGHT_UNITS) * u;
    var width = Math.min(preferW, room), left = right - width, bottom = view.height - margin, topLimit = g.top, height;
    if (room < PANEL_MIN_UNITS * u) { out.state = 'space_insufficient'; return out; }
    if (car.state === 'found' && car.right > left && car.left < right) {
        bottom = Math.min(bottom, car.top - CAROUSEL_CLEARANCE_UNITS * u);
    } else if (!reliable) {
        out.mode = 'fallback';
        bottom = Math.min(bottom, view.height - FALLBACK_RESERVE_UNITS * u);
    }
    if (reliable && finite(g.columnTop) && g.columnTop <= g.top) { topLimit = Math.max(margin, g.columnTop); }
    height = Math.min(preferH, bottom - topLimit);
    if (!(height >= PANEL_MIN_HEIGHT_UNITS * u)) { out.state = 'height_insufficient'; return out; }
    out.left = left; out.width = width; out.height = height;
    out.top = Math.min(g.top, bottom - height);
    out.bottom = out.top + height;
    out.clearance = car.state === 'found' && car.right > left && car.left < right ? car.top - out.bottom : null;
    return out;
}

// Passive measurement only. The column is the layout anchor; its own opacity is not tested, but only
// members that are shown count towards the bottom edge (same rule as the Marks card).
function measure(window, doc) {
    var unit = unitOf(window), columns = doc.querySelectorAll(columnSelector);
    var m = {reason: null, matches: columns.length, visible: 0, unit: unit,
        minWidth: MIN_WIDTH_UNITS * unit, height: HEIGHT_UNITS * unit, gap: GAP_UNITS * unit,
        viewport: {width: window.innerWidth, height: window.innerHeight},
        bounds: null, left: 0, top: 0, width: 0};
    if (!columns.length) { m.reason = 'anchor_missing'; return m; }
    var column = columns[0], box = column.getBoundingClientRect();
    if (!finite(box.width) || !finite(box.height) || box.width <= 0) { m.reason = 'anchor_not_visible'; return m; }
    if (!finite(box.left) || !finite(box.right) || !finite(box.bottom)) { m.reason = 'invalid_bounds'; return m; }
    m.bounds = {left: box.left, right: box.right, top: box.top, bottom: box.bottom, width: box.width};
    var bottom = null, i, child, childBox;
    for (i = 0; i < column.children.length; i++) {
        child = column.children[i];
        childBox = child.getBoundingClientRect();
        if (childBox.height > 0 && shown(window, child)) {
            m.visible++;
            bottom = bottom === null ? childBox.bottom : Math.max(bottom, childBox.bottom);
        }
    }
    if (m.visible === 0) { m.reason = 'anchor_not_visible'; return m; }
    var neighbors = doc.querySelectorAll(neighborSelector);
    for (i = 0; i < neighbors.length; i++) {
        childBox = neighbors[i].getBoundingClientRect();
        if (childBox.height > 0 && shown(window, neighbors[i]) &&
                childBox.right > box.left && childBox.left < box.right) {
            bottom = Math.max(bottom, childBox.bottom);
        }
    }
    m.left = box.left; m.width = box.width; m.top = bottom + m.gap;
    if (box.width < m.minWidth) { m.reason = 'width_insufficient'; }
    else if (box.left < 0 || box.right > window.innerWidth) { m.reason = 'invalid_bounds'; }
    else if (m.top < 0 || m.top + m.height > window.innerHeight) { m.reason = 'height_insufficient'; }
    else { m.reason = 'placed'; }
    return m;
}

