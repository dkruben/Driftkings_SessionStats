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
    // Victory, draw and defeat keep a CSS fallback class, so the semantic colour survives a missing palette.
    function paintResult(node, result) {
        if (palette && palette.results && palette.results[result]) { node.style.color = palette.results[result]; }
    }
    function resultClass(result) {
        return result === 'victory' ? 'dss-good' : result === 'defeat' ? 'dss-bad' : result === 'draw' ? 'dss-draw' : '';
    }

