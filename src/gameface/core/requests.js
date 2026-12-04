    function finish(job) {
        inflight = null;
        if (job.timer !== null) { window.clearTimeout(job.timer); job.timer = null; }
    }
    function cancelInflight() { if (inflight) { finish(inflight); } }

    function onFailure(job, reason) {
        if (job.kind === 'card') {
            log('card rejected reason=' + reason);
            render('Data unavailable', null, true);
        } else if (job.kind === 'panel') {
            panelError = reason;
        } else if (resetDesire) {
            resetDesire.paused = true;
            resetNotice = reason;
        }
        renderPanel();
    }

    // Single-flight transport: one request in flight per view, the newest wanted query is sent next.
    function sendRequest(kind, key, operation, args, id, jobArea) {
        var job = {id: id, kind: kind, key: key, area: jobArea, timer: null};
        inflight = job;
        job.timer = window.setTimeout(function () {
            if (inflight === job) { finish(job); onFailure(job, 'request_timeout'); }
        }, REQUEST_TIMEOUT_MS);
        var payload = {request_id: id, instance_id: instance, operation: operation, args: args};
        if (!source.command('onRequest', {request: JSON.stringify(payload)})) {
            finish(job);
            onFailure(job, 'transport_unavailable');
            return;
        }
        if (inflight === job) { inspect(source.read()); }
    }

    function wantedQuery() {
        if (!panelOpen) { return null; }
        var base = {period: period}, operation = 'overview';
        if (area === 'vehicle') {
            operation = 'vehicle';
            base.vehicle_id = vehicleId;
        } else if (area === 'vehicles') {
            operation = 'vehicles';
            base.offset = offset; base.limit = PAGE; base.sort = sort; base.descending = descending;
            if (searchText) { base.search = searchText; }
            if (tier !== null) { base.tier = tier; }
            if (vehicleClass) { base.vehicle_class = vehicleClass; }
        } else if (area === 'history') {
            operation = 'history_page';
            base.offset = offset; base.limit = HISTORY_PAGE;
        } else if (area === 'finance') {
            operation = 'finance';
            base.offset = offset; base.limit = PAGE;
        }
        if (base.offset > 0 && !panelResult) { base.offset = 0; }
        var key = operation + ' ' + JSON.stringify(base);
        var args = {};
        Object.keys(base).forEach(function (name) { args[name] = base[name]; });
        if (args.offset > 0) { args.revision = panelResult.revision; }
        return {operation: operation, args: args, key: key, area: area};
    }

    function pump() {
        if (stopped || inflight || !instance || !available) { return; }
        if (resetDesire && !resetDesire.paused) {
            sendRequest('reset', 'reset', 'reset', {period: 'current', confirmed: true,
                request_id: resetDesire.id, revision: resetDesire.revision}, resetDesire.id, null);
            return;
        }
        var wanted = wantedQuery();
        if (wanted && (!panelResult || panelResult.key !== wanted.key || panelDirty)) {
            panelDirty = false;
            panelError = null;
            sendRequest('panel', wanted.key, wanted.operation, wanted.args, 'panel-' + (++serial), wanted.area);
            return;
        }
        if (dirty) {
            dirty = false;
            sendRequest('card', 'card', 'card', {period: 'current'}, 'card-' + (++serial), null);
        }
    }

    function retryCard(event) {
        if (event && event.stopPropagation) { event.stopPropagation(); }
        render('Loading…', null, false);
        dirty = true;
        pump();
    }

    function handleCard(value, err) {
        if (err === 'stale_revision') { dirty = true; log('card rejected reason=stale_revision'); return; }
        var summary = value && value.summary;
        if (err || !summary || typeof summary.battles !== 'number' || !value.session ||
                value.session.type !== 'current' || typeof value.revision !== 'string' ||
                typeof value.as_of !== 'number') {
            log('card rejected reason=' + (err || 'invalid_response'));
            if (!dirty) { render('Data unavailable', null, true); }
            return;
        }
        if (Number(value.revision) < latest) {
            // Superseded by a newer invalidation: request again instead of rendering it.
            log('card rejected reason=stale_revision');
            dirty = true;
            return;
        }
        if (dirty) { return; }
        latest = Number(value.revision);
        var count = summary.battles, rate = summary.win_rate;
        var text = count === 0 ? 'No battles this session' :
            count + (count === 1 ? ' battle' : ' battles') + ' · ' +
            (finite(rate) ? rate.toFixed(1) + '%' : DASH) + ' WR';
        log('card accepted revision=' + value.revision + ' battles=' + count);
        render(text, summary, false);
        paint(rating, summary.classes ? summary.classes.wn8 : null);
        log('rendered');
    }

    function handlePanel(job, value, err) {
        var wanted = wantedQuery();
        if (!wanted || job.key !== wanted.key) { return; }   // superseded by navigation: discard
        if (err === 'stale_revision') {
            log('panel rejected reason=stale_revision');
            if (offset > 0) { offset = 0; }
            panelResult = null;
            panelDirty = true;
            return;
        }
        if (err) { panelError = err; return; }
        var revision = value && value.revision;
        if (typeof revision !== 'string' || typeof value.as_of !== 'number' || !panelShapeOk(job.area, value)) {
            panelError = 'invalid_response';
            return;
        }
        if (Number(revision) < latest) { panelDirty = true; return; }
        latest = Math.max(latest, Number(revision));
        panelResult = {key: job.key, value: value, revision: revision};
        panelDirty = false;
        panelError = null;
        if (job.area === 'overview') { footerSummary = value.summary; footerPeriod = period; }
    }

    function handleReset(value, err) {
        if (!resetDesire) { return; }
        if (err === 'stale_revision') {
            resetDesire = null;
            resetNotice = 'stale';
            dirty = true;
            panelDirty = true;
            return;
        }
        if (err) { resetDesire = null; resetNotice = err; return; }
        var revision = value && value.revision;
        if (typeof revision !== 'string' || !value.session) {
            resetDesire = null;
            resetNotice = 'invalid_response';
            return;
        }
        resetDesire = null;
        confirming = false;
        resetNotice = 'done';
        forgetSummary();   // the session was reset: the previous count no longer applies
        latest = Math.max(latest, Number(revision));
        dirty = true;
        panelDirty = true;
        log('reset accepted revision=' + revision);
    }

    function handleResponse(job, data) {
        var value = data.value, err = null;
        if (value && typeof value === 'object' && value.colors) { palette = value.colors; }
        if (!data.ok) { err = 'request_failed'; }
        else if (value && (value.ok === false || value.error)) { err = value.error || 'request_failed'; }
        if (err === 'account_unavailable') {
            available = false; dirty = false; panelResult = null; resetDesire = null; confirming = false; forgetSummary();
            render('Loading…', null, false);
            hide('account_unavailable');
            return;
        }
        if (job.kind === 'card') { handleCard(value, err); }
        else if (job.kind === 'panel') { handlePanel(job, value, err); }
        else { handleReset(value, err); }
        renderPanel();
    }

