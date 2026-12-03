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

