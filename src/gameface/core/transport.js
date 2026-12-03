function parse(text) {
    try { return JSON.parse(text); } catch (ignore) { return null; }
}
function panelShapeOk(area, value) {
    if (!value || typeof value !== 'object') { return false; }
    if (area === 'overview') { return !!value.summary && typeof value.summary === 'object'; }
    if (area === 'vehicle') { return !!value.summary && !!value.vehicle; }
    if (area === 'finance') {
        return !!value.summary && typeof value.summary === 'object' && !!value.page &&
            Object.prototype.toString.call(value.page.items) === '[object Array]';
    }
    return !!value.page && Object.prototype.toString.call(value.page.items) === '[object Array]';
}

function loadAsset(doc, tag, url, parent) {
    var node = doc.createElement(tag), finish;
    var ready = new Promise(function (resolve) {
        finish = function (ok) { node.onload = node.onerror = null; resolve(ok); };
        node.onload = function () { finish(true); };
        node.onerror = function () { finish(false); };
        if (tag === 'link') { node.rel = 'stylesheet'; node.href = url; }
        else { node.src = url; }
        parent.appendChild(node);
    });
    return {ready: ready, remove: function () {
        finish(false);
        if (node.parentNode) { node.parentNode.removeChild(node); }
    }};
}

