    function render(message, summary, failed) {
        var wn8 = summary && summary.wn8;
        var value = ratingValue(wn8);
        status.textContent = message;
        rating.textContent = value === null ? DASH : String(Math.round(value));
        ratingLabel.textContent = wn8 && wn8.total_battles > 0 && wn8.eligible_battles < wn8.total_battles && value !== null ?
            'WN8* ' + wn8.eligible_battles + '/' + wn8.total_battles : 'WN8*';
        ratingLabel.title = wn8 && value === null && summary.battles > 0 ? 'WN8 unavailable' : '';
        retry.style.display = failed ? 'block' : 'none';
        caret.style.display = failed ? 'none' : 'block';
        scheduleLayout();
    }

    // Paints a value with the classification Python produced. Unavailable values use the unavailable colour.
    // Only an explicit classification colour is applied. A value without one keeps the neutral text colour:
    // unavailable values arrive from Python already classified as unavailable.
    function paint(node, classification) {
        if (classification && classification.color) { node.style.color = classification.color; }
    }
    // Same classification colour, lifted toward white only when it is too dark to read on the dark panel. The hue is kept,
    // so the rating semantics stay; colours that are already readable are returned unchanged.
    function relativeLuminance(r, g, b) {
        function channel(v) { v = v / 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }
        return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b);
    }
    function readableColor(color) {
        var m = typeof color === 'string' && /^#([0-9a-fA-F]{6})$/.exec(color), r, g, b, t;
        if (!m) { return color; }
        r = parseInt(m[1].substr(0, 2), 16); g = parseInt(m[1].substr(2, 2), 16); b = parseInt(m[1].substr(4, 2), 16);
        for (t = 0; t <= 1; t += 0.1) {
            if (relativeLuminance(r + (255 - r) * t, g + (255 - g) * t, b + (255 - b) * t) >= 0.22) { break; }
        }
        t = Math.min(t, 1);
        function hex(v) { v = Math.round(v + (255 - v) * t); return (v < 16 ? '0' : '') + v.toString(16); }
        return '#' + hex(r) + hex(g) + hex(b);
    }
    function paintReadable(node, classification) {
        if (classification && classification.color) { node.style.color = readableColor(classification.color); }
    }
    // Victory, draw and defeat keep a CSS fallback class, so the semantic colour survives a missing palette.
    function paintResult(node, result) {
        if (palette && palette.results && palette.results[result]) { node.style.color = palette.results[result]; }
    }
    function resultClass(result) {
        return result === 'victory' ? 'dss-good' : result === 'defeat' ? 'dss-bad' : result === 'draw' ? 'dss-draw' : '';
    }

