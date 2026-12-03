    // Tick ring for vehicle details and for Overview when SVG construction is unavailable.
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
    var svgRingUnavailable = false;

    function overviewRing(parent, percent, color) {
        if (!svgRingUnavailable && typeof doc.createElementNS === 'function') {
            try {
                var ns = 'http://www.w3.org/2000/svg';
                var wrapper = doc.createElement('div'), svg = doc.createElementNS(ns, 'svg');
                if (svg.namespaceURI && svg.namespaceURI !== ns) { throw new Error('Unsupported SVG namespace'); }
                wrapper.className = 'dss-ring dss-svg-ring';
                wrapper.setAttribute('role', 'meter');
                wrapper.setAttribute('aria-label', 'Win rate');
                if (percent !== null) { wrapper.setAttribute('aria-valuenow', percent.toFixed(1)); }
                else { wrapper.setAttribute('aria-valuetext', 'Unavailable'); }
                svg.setAttribute('viewBox', '0 0 70 70');
                svg.setAttribute('width', '70');
                svg.setAttribute('height', '70');
                svg.setAttribute('aria-hidden', 'true');
                var track = doc.createElementNS(ns, 'circle');
                track.setAttribute('cx', '35');
                track.setAttribute('cy', '35');
                track.setAttribute('r', '31');
                track.setAttribute('fill', 'none');
                track.setAttribute('stroke', percent === null ? '#2a2c2e' : '#34373a');
                track.setAttribute('stroke-width', '6');
                svg.appendChild(track);
                var geometry = winRateArc(percent);
                if (geometry) {
                    var progress = doc.createElementNS(ns, 'path');
                    progress.setAttribute('d', geometry);
                    progress.setAttribute('fill', 'none');
                    progress.setAttribute('stroke', color || '#779a51');
                    progress.setAttribute('stroke-width', '6');
                    progress.setAttribute('stroke-linecap', 'round');
                    svg.appendChild(progress);
                }
                wrapper.appendChild(svg);
                parent.appendChild(wrapper);
                return;
            } catch (error) {
                svgRingUnavailable = true;
            }
        }
        ring(parent, percent, color, 'Win rate');
    }

    function winRateArc(percent) {
        if (!finite(percent) || percent <= 0 || percent > 100) { return ''; }
        var full = 'M35 4 A31 31 0 1 1 35 66 A31 31 0 1 1 35 4';
        if (percent === 100) { return full; }
        var angle = percent * Math.PI / 50;
        var x = 35 + 31 * Math.sin(angle), y = 35 - 31 * Math.cos(angle);
        if (x === 35 && y === 4) { return percent > 50 ? full : ''; }
        return 'M35 4 A31 31 0 ' + (percent > 50 ? '1' : '0') + ' 1 ' + x + ' ' + y;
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
