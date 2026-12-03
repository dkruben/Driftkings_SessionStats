    // ---- Icons (Phase 14C). Every icon is a transparent PNG shipped in the package (assets/icons, assets/images) and
    // drawn as the CSS background of a fixed-size box (styles/icons.css), so no remote request, icon font or script
    // library is involved. A name that is not in ICON_NAMES draws nothing, so a typo never leaves an empty box.
    function icon(parent, name, className) {
        if (ICON_NAMES.indexOf(name) < 0) { return null; }
        var node = add(parent, 'span', 'dss-ico dss-ico-' + name + (className ? ' ' + className : ''));
        node.setAttribute('aria-hidden', 'true');
        return node;
    }

    function nativeStatIcon(label, fallback, key) {
        // Fixed allowlist from the NA native capability probe.
        var paths = {
            damage: 'library/efficiency/statsParameters/damageDealt',
            assistance: 'library/efficiency/statsParameters/damageAssisted',
            xp: 'library/currency/tankXP_24x24',
            credits: 'library/currency/credits_24x24'
        };
        if (!Object.prototype.hasOwnProperty.call(paths, key)) { return; }
        var slot = add(label, 'span', 'dss-native-stat-slot');
        slot.setAttribute('aria-hidden', 'true');
        showNativeImage(slot, nativeImageURLs(paths[key]), fallback, 'dss-native-stat-image dss-native-stat-' + key);
    }
