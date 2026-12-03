    // ---- Icons (Phase 14C). Every icon is a transparent PNG shipped in the package (assets/icons, assets/images) and
    // drawn as the CSS background of a fixed-size box (styles/icons.css), so no remote request, icon font or script
    // library is involved. A name that is not in ICON_NAMES draws nothing, so a typo never leaves an empty box.
    function icon(parent, name, className) {
        if (ICON_NAMES.indexOf(name) < 0) { return null; }
        var node = add(parent, 'span', 'dss-ico dss-ico-' + name + (className ? ' ' + className : ''));
        node.setAttribute('aria-hidden', 'true');
        return node;
    }
