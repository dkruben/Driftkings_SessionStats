    // ---- Widget wiring and lifecycle -----------------------------------------------------------
    function dispose() {
        if (stopped) { return; }
        stopped = true;
        disposeNativeImages();
        cancelInflight();
        cancelRetry();
        if (searchTimer !== null) { window.clearTimeout(searchTimer); searchTimer = null; }
        if (layout !== null) { window.clearTimeout(layout); layout = null; }
        if (observer) { observer.disconnect(); }
        if (sizeObserver) { sizeObserver.disconnect(); }
        retry.removeEventListener('click', retryCard);
        root.removeEventListener('click', onWidgetClick);
        searchInput.removeEventListener('input', onSearchInput);
        content.removeEventListener('wheel', onContentWheel);
        window.removeEventListener('resize', scheduleLayout);
        doc.removeEventListener('transitionend', scheduleLayout, true);
        source.dispose();
        if (root.parentNode) { root.parentNode.removeChild(root); }
        if (panel.parentNode) { panel.parentNode.removeChild(panel); }
        log('disposed');
    }

    try {
        render('Loading…', null, false);
        root.addEventListener('click', onWidgetClick);
        content.addEventListener('wheel', onContentWheel);
        window.addEventListener('resize', scheduleLayout);
        doc.addEventListener('transitionend', scheduleLayout, true);
        searchInput.addEventListener('input', onSearchInput);
        if (window.ResizeObserver) { sizeObserver = new window.ResizeObserver(scheduleLayout); }
        if (window.MutationObserver) {
            observer = new window.MutationObserver(function (changes) {
                for (var i = 0; i < changes.length; i++) {
                    if (!root.contains(changes[i].target) && !panel.contains(changes[i].target)) { scheduleLayout(); return; }
                }
            });
            observer.observe(doc.body, {subtree: true, childList: true, attributes: true,
                attributeFilter: ['style', 'class', 'hidden']});
        }
        log('mount observers resize=' + (sizeObserver ? 'yes' : 'no') + ' mutation=' + (observer ? 'yes' : 'no'));
        source.watch(inspect);
    } catch (error) { dispose(); throw error; }
    return dispose;
}

