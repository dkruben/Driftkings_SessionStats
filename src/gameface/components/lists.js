    function vehicleClassLabel(vehicle) { return vehicle && vehicle.class ? classLabel(vehicle.class) : DASH; }
    function tierText(value) { return finite(value) && value >= 1 && value <= 10 ? ROMAN[value - 1] : DASH; }
    function pager(parent, page, noun) {
        var bar = add(parent, 'div', 'dss-pager'), size = area === 'history' ? HISTORY_PAGE : PAGE;
        button(bar, page.offset > 0 ? 'dss-page' : 'dss-page dss-off', 'Previous', function () {
            if (page.offset > 0) { goOffset(Math.max(0, page.offset - size)); }
        });
        var pages = Math.max(1, Math.ceil(page.total / size)), current = Math.floor(page.offset / size) + 1;
        add(bar, 'span', 'dss-page-info', 'Page ' + current + ' of ' + pages + ' · ' +
            formatNumber(page.total) + ' ' + noun);
        var hasNext = page.next_offset !== null && page.next_offset !== undefined;
        button(bar, hasNext ? 'dss-page' : 'dss-page dss-off', 'Next', function () {
            if (hasNext) { goOffset(page.next_offset); }
        });
        return bar;
    }
