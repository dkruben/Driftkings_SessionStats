function formatNumber(value) {
    if (!finite(value)) { return DASH; }
    return String(Math.round(value)).replace(/\B(?=(\d{3})+(?!\d))/g, ' ');
}
function formatPercent(value) { return finite(value) ? value.toFixed(1) + '%' : DASH; }
function formatDecimal(value) { return finite(value) ? value.toFixed(2) : DASH; }
function ratingValue(rating) { var value = rating ? rating.value : null; return finite(value) ? value : null; }
function pad(number) { return number < 10 ? '0' + number : String(number); }
function formatTime(seconds) {
    if (!finite(seconds)) { return DASH; }
    var date = new Date(seconds * 1000);
    return pad(date.getDate()) + '.' + pad(date.getMonth() + 1) + '.' + date.getFullYear() + ' ' +
        pad(date.getHours()) + ':' + pad(date.getMinutes());
}
function resultLabel(result) {
    return result === 'victory' ? 'Victory' : result === 'defeat' ? 'Defeat' : result === 'draw' ? 'Draw' : (result || DASH);
}
function vehicleLabel(vehicle, id) { return vehicle && vehicle.name ? vehicle.name : 'Vehicle ' + id; }
function periodLabel(period) {
    for (var i = 0; i < PERIODS.length; i++) { if (PERIODS[i][0] === period) { return PERIODS[i][1]; } }
    return DASH;
}
function classLabel(value) {
    for (var i = 0; i < CLASSES.length; i++) { if (CLASSES[i][0] === value) { return CLASSES[i][1]; } }
    return 'All';
}
function percentOf(part, whole) { return whole ? (100 * part / whole).toFixed(2) + '%' : '0%'; }
