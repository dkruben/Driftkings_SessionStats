    function inspect(snapshot) {
        if (stopped) { return; }
        if (!snapshot.present || resId !== snapshot.resId) {
            cancelInflight();
            ready = false; instance = null; latest = -1; available = true; dirty = false;
            panelResult = null; panelDirty = false; panelError = null; resetDesire = null; resetNotice = null;
            confirming = false; offset = 0; forgetSummary();
            resId = snapshot.resId;
            if (!snapshot.present) { present = false; hide('view_absent'); return; }
        }
        present = true;
        if (!ready) {
            ready = true;
            if (!source.command('onReady')) { ready = false; return; }
            snapshot = source.read();
        }
        var ack = parse(snapshot.ack);
        if (!ack || ack.v !== 1 || ack.ack !== 'onReady' || ack.component !== marker ||
                typeof ack.instance_id !== 'string') { return; }
        if (instance !== ack.instance_id) {
            cancelInflight();
            instance = ack.instance_id; latest = -1; available = true; dirty = true;
            panelResult = null; panelDirty = false; forgetSummary();
            log('mounted instance=' + instance);
            render('Loading…', null, false);
        }

        var envelope = parse(snapshot.payload), data = envelope && envelope.data;
        if (envelope && envelope.v === 1 && data && data.instance_id === instance) {
            if (envelope.type === 'sessionstats.invalidate' && Number(data.revision) > latest) {
                latest = Number(data.revision);
                forgetSummary();   // newer data exists (or the account is gone): the cached count belongs to an older revision
                available = data.account_available === true;
                dirty = available;
                panelDirty = available;
                if (!available) {
                    cancelInflight();
                    panelResult = null; resetDesire = null; confirming = false;
                    render('Loading…', null, false);
                    hide('account_unavailable');
                    renderPanel();
                    return;
                }
            } else if (envelope.type === 'hangar.response' && inflight && data.request_id === inflight.id) {
                var job = inflight;
                finish(job);
                handleResponse(job, data);
            }
        }
        pump();
    }

    // ---- Mouse wheel -----------------------------------------------------------------------------
    // Native Gameface reports a positive deltaY for wheel-up (the browser convention is the opposite) and a positive legacy
    // wheelDelta for wheel-up everywhere. The proven SettingsLab scroll areas apply fixed wheel steps themselves, so the same
    // rule is used here: wheel-up moves toward the top, wheel-down toward the end, and only movement that happens is consumed.
    function wheelDirection(event) {
        var delta = Number(event.deltaY), legacy;
        if (isFinite(delta) && delta !== 0) { return delta > 0 ? 1 : -1; }
        legacy = Number(event.wheelDelta);
        return legacy > 0 ? 1 : legacy < 0 ? -1 : 0;
    }
    function onContentWheel(event) {
        if (stopped || event.defaultPrevented) { return; }
        var direction = wheelDirection(event);
        if (direction === 0) { return; }
        var max = Math.max(0, content.scrollHeight - content.clientHeight);
        var step = 60 * (anchor && finite(anchor.unit) && anchor.unit > 0 ? anchor.unit : 1);
        var next = Math.max(0, Math.min(max, content.scrollTop - direction * step));
        if (Math.abs(next - content.scrollTop) < 0.5) { return; }
        content.scrollTop = next;
        if (event.preventDefault) { event.preventDefault(); }
        if (event.stopPropagation) { event.stopPropagation(); }
        if (typeof viewEnv !== 'undefined' && viewEnv && viewEnv.setEventHandled) { viewEnv.setEventHandled(); }
    }

    // ---- Panel actions -------------------------------------------------------------------------
    function onWidgetClick() {
        if (stopped) { return; }
        panelOpen = !panelOpen;
        if (!panelOpen) { confirming = false; }
        renderPanel();
        pump();
    }
    function onClose() {
        if (stopped) { return; }
        panelOpen = false;
        confirming = false;
        renderPanel();
    }
    function choosePeriod(value) {
        if (stopped) { return; }
        period = value; offset = 0;
        renderPanel(); pump();
    }
    function chooseArea(value) {
        if (stopped) { return; }
        area = value; offset = 0;
        renderPanel(); pump();
    }
    function chooseSort(column) {
        if (stopped) { return; }
        if (sort === column) { descending = !descending; }
        else { sort = column; descending = column !== 'name'; }
        offset = 0;
        renderPanel(); pump();
    }
    function openVehicle(id) {
        if (stopped) { return; }
        area = 'vehicle'; vehicleId = id; offset = 0;
        renderPanel(); pump();
    }
    function goOffset(value) {
        if (stopped) { return; }
        offset = value;
        renderPanel(); pump();
    }
    function onSearchInput() {
        if (searchTimer !== null) { window.clearTimeout(searchTimer); }
        searchTimer = window.setTimeout(function () {
            searchTimer = null;
            var text = searchInput.value ? String(searchInput.value).trim() : '';
            if (text === searchText || stopped) { return; }
            searchText = text; offset = 0;
            renderPanel(); pump();
        }, SEARCH_DELAY_MS);
    }
    function cycleTier() {
        if (stopped) { return; }
        tier = tier === null ? 1 : (tier >= 11 ? null : tier + 1);
        offset = 0;
        renderPanel(); pump();
    }
    function cycleClass() {
        if (stopped) { return; }
        var index = -1, i;
        for (i = 0; i < CLASSES.length; i++) { if (CLASSES[i][0] === vehicleClass) { index = i; } }
        vehicleClass = index + 1 < CLASSES.length ? CLASSES[index + 1][0] : null;
        offset = 0;
        renderPanel(); pump();
    }
    function askReset() {
        if (stopped) { return; }
        if (latest < 0) { resetNotice = 'not_ready'; } else { confirming = true; resetNotice = null; }
        renderPanel();
    }
    function cancelReset() {
        if (stopped) { return; }
        confirming = false;
        renderPanel();
    }
    function confirmReset() {
        if (stopped || latest < 0 || resetDesire) { return; }
        resetDesire = {id: 'reset-' + (++serial) + '-' + Math.floor(Math.random() * 1000000),
            revision: String(latest), paused: false};
        confirming = false;
        resetNotice = 'sending';
        renderPanel(); pump();
    }
    function retryReset() {
        if (stopped || !resetDesire) { return; }
        resetDesire.paused = false;
        resetNotice = 'sending';
        renderPanel(); pump();
    }
    function retryPanel() {
        if (stopped) { return; }
        panelError = null;
        renderPanel(); pump();
    }

