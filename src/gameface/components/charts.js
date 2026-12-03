    // ---- Charts (Phase 14C). Small shapes built from plain boxes (no canvas, no SVG, no library) and drawn only from
    // real finite values: an unavailable value gets an unlit ring or no bar at all, never a placeholder trend.
    // Tick ring: RING_TICKS short bars rotated around the centre, clockwise from twelve o'clock. The lit ticks show the
    // percentage rounded to the nearest tick; the exact number is always printed beside it by the caller.
    function ring(parent, percent, color, label) {
        var node = add(parent, 'div', 'dss-ring'), real = finite(percent), i, tick, lit = 0;
        node.setAttribute('role', 'meter');
        node.setAttribute('aria-label', label);
        if (real) {
            lit = Math.round(Math.max(0, Math.min(100, percent)) * RING_TICKS / 100);
            node.setAttribute('aria-valuenow', percent.toFixed(1));
        } else {
            node.className += ' dss-ring-off';
        }
        for (i = 0; i < RING_TICKS; i++) {
            tick = add(node, 'i', i < lit ? 'dss-tick dss-tick-on' : 'dss-tick');
            tick.style.transform = 'rotate(' + (i * 360 / RING_TICKS).toFixed(1) + 'deg)';
            if (i < lit && color) { tick.style.background = color; }
        }
        return node;
    }
    // One bar split into parts that share the whole: parts are {value, className, label}. Only finite positive values
    // get a segment; with no positive total nothing is drawn.
    function shareBar(parent, parts) {
        var total = 0;
        parts.forEach(function (part) { if (finite(part.value) && part.value > 0) { total += part.value; } });
        if (total <= 0) { return null; }
        var track = add(parent, 'div', 'dss-share');
        parts.forEach(function (part) {
            if (!finite(part.value) || part.value <= 0) { return; }
            var segment = add(track, 'span', 'dss-share-seg ' + part.className);
            segment.style.width = (100 * part.value / total).toFixed(1) + '%';
            segment.title = part.label;
        });
        return track;
    }
