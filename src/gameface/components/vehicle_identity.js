    // Installed client artwork only. Compact files are nation-qualified, while native
    // VehicleImage portraits use the normalized, nationless descriptor name. Portrait files normally replace '-' by '_'
    // (r06_t_28.png) but a few keep it (r174_bt-5.png), so both spellings are accepted and the client's own resource
    // table decides which one exists.
    var failedNativeURLs = [], nativeImageListeners = [], pendingNativeURLs = Object.create(null);

    function nativeImageURLs(path) {
        var archivePath = 'gui/maps/icons/' + path + '.png';
        var fallback = 'coui://' + archivePath, url;
        try {
            var keys = path.replace(/-/g, '_').split('/');
            var branch = window.R.images.gui.maps.icons, last = keys.length - 1;
            for (var i = 0; i < last; i++) { branch = branch[keys[i]]; }
            url = branch[keys[last]]();
        } catch (error) { /* The client may not expose this key. */ }
        return sameResource(url, archivePath) ? [url, fallback] : [fallback];
    }

    function sameResource(url, archivePath) {
        return typeof url === 'string' && url.indexOf('img://gui/maps/icons/') === 0 &&
            url.replace(/-/g, '_') === 'img://' + archivePath.replace(/-/g, '_');
    }

    function portraitURLs(key) {
        var variants = [key.replace(/-/g, '_')], urls = [];
        if (variants[0] !== key) { variants.push(key); }
        ['x190x152', 'x120x96'].forEach(function (size) {
            variants.forEach(function (variant) {
                nativeImageURLs('vehicle/' + size + '/' + variant).forEach(function (url) {
                    if (urls.indexOf(url) === -1) { urls.push(url); }
                });
            });
        });
        return urls;
    }

    function vehicleArtworkURLs(vehicle, detail) {
        var name = typeof vehicle.icon === 'string' &&
            /^([a-z][a-z0-9_]{0,23}):([A-Za-z0-9][A-Za-z0-9_-]{0,95})$/.exec(vehicle.icon);
        if (!name) { return []; }
        if (detail) {
            var key = name[2].toLowerCase();
            if (key === 'constructor' || key === 'prototype') { return []; }
            return portraitURLs(key);
        }
        var compact = name[1] + '-' + name[2];
        return nativeImageURLs('vehicle/contour/' + compact).concat(nativeImageURLs('vehicle/small/' + compact));
    }

    function disposeNativeImages() {
        while (nativeImageListeners.length) { nativeImageListeners.pop()(); }
        pendingNativeURLs = Object.create(null);
    }

    function showNativeImage(slot, urls, fallback, imageClass) {
        function tryImage() {
            var url;
            do { url = urls.shift(); } while (url && failedNativeURLs.indexOf(url) !== -1);
            if (!url || stopped) { return; }
            if (pendingNativeURLs[url]) {
                pendingNativeURLs[url].push(function (ok) {
                    if (ok) { attachImage(url, null); }
                    else { tryImage(); }
                });
                return;
            }
            var waiters = [];
            pendingNativeURLs[url] = waiters;
            attachImage(url, waiters);
        }
        function attachImage(url, waiters) {
            var image = add(slot, 'img', imageClass);
            var active = true;
            image.setAttribute('alt', '');
            image.style.opacity = '0';
            function detach() {
                active = false;
                image.removeEventListener('load', loaded);
                image.removeEventListener('error', failed);
            }
            function finish() {
                detach();
                var index = nativeImageListeners.indexOf(detach);
                if (index >= 0) { nativeImageListeners.splice(index, 1); }
                if (waiters) { delete pendingNativeURLs[url]; }
            }
            function notify(ok) {
                if (waiters) { waiters.forEach(function (waiter) { waiter(ok); }); }
            }
            function loaded() {
                if (!active) { return; }
                finish();
                if (stopped || !panel.contains(slot)) { return; }
                fallback.style.visibility = 'hidden';
                image.style.opacity = '1';
                notify(true);
            }
            function failed() {
                if (!active) { return; }
                finish();
                if (failedNativeURLs.indexOf(url) === -1) {
                    if (failedNativeURLs.length >= 128) { failedNativeURLs.shift(); }
                    failedNativeURLs.push(url);
                }
                if (image.parentNode === slot) { slot.removeChild(image); }
                if (!stopped && panel.contains(slot)) {
                    notify(false);
                    tryImage();
                }
            }
            nativeImageListeners.push(detach);
            image.addEventListener('load', loaded);
            image.addEventListener('error', failed);
            image.src = url;
        }
        tryImage();
    }

    function vehicleTierLabel(tier) {
        if (!finite(tier) || Math.floor(tier) !== tier) { return DASH; }
        return tier === 11 ? 'XI' : tierText(tier);
    }

    function vehicleIdentity(parent, vehicle, id, mode, open) {
        var detail = mode === 'detail', label = vehicleLabel(vehicle, id);
        var identity = add(parent, 'div', 'dss-vehicle-identity');
        var artwork = add(identity, 'span', 'dss-vehicle-art');
        icon(artwork, 'nav-vehicles', 'dss-vehicle-art-fallback');
        showNativeImage(artwork, vehicleArtworkURLs(vehicle, detail), artwork.firstChild, 'dss-native-vehicle-image');
        var copy = add(identity, 'div', 'dss-vehicle-copy');
        var info = add(copy, 'div', 'dss-vehicle-info');
        var classKey = vehicle.class;
        if (typeof classKey === 'string' && Object.prototype.hasOwnProperty.call(CLASS_CHIPS, classKey)) {
            var classSlot = add(info, 'span', 'dss-vehicle-class');
            classSlot.title = classLabel(classKey);
            classSlot.setAttribute('aria-label', classSlot.title);
            var chip = add(classSlot, 'span', 'dss-class', CLASS_CHIPS[classKey]);
            showNativeImage(classSlot, nativeImageURLs('vehicleTypes/gold/' + classKey), chip, 'dss-native-vehicle-image');
        }
        var name = open ? button(info, 'dss-vehicle', label, open) :
            add(info, 'span', detail ? 'dss-vehicle-detail-name' : 'dss-vehicle-name-text', label);
        name.title = label;
        if (open && !vehicle.name) { add(copy, 'span', 'dss-vehicle-missing', 'metadata unavailable'); }
        if (detail) {
            add(copy, 'span', 'dss-vehicle-detail-meta',
                vehicleTierLabel(vehicle.tier) + ' · ' + vehicleClassLabel(vehicle) + ' · ' + (vehicle.nation || DASH));
        } else if (mode === 'compact' && vehicleTierLabel(vehicle.tier) !== DASH) {
            add(copy, 'span', 'dss-vehicle-tier', 'Tier ' + vehicleTierLabel(vehicle.tier));
        }
        return identity;
    }
