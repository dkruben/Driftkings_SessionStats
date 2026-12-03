"""Reproduce the Phase 2 timings with generated data in temporary directories."""
from __future__ import print_function

import os
import platform
import shutil
import tempfile
import time

from driftkings_sessionstats.view import contract
from driftkings_sessionstats.statistics import ratings, sessions, metrics as statistics
from driftkings_sessionstats.data import storage
from fixtures import NOW, WN8, WNX, record

SIZES = (0, 1, 100, 1000, 10000, 50000)
clock = getattr(time, 'perf_counter', None) or time.clock


def timed(function, *args, **kwargs):
    started = clock()
    result = function(*args, **kwargs)
    return 1000 * (clock() - started), result


def benchmark(size):
    root = tempfile.mkdtemp(prefix='dss-bench-')
    try:
        history = storage.History(root, 'NA', 7)
        # Spread records over seven days and 128 vehicles. Every record has ratings inputs.
        records = [record(i+1, vehicle_id=1+i%128, battle_started_at=NOW-(i*37)%604800)
                   for i in range(size)]
        tables = {
            'wn8': dict((str(i), WN8[str(i%2+1)]) for i in range(1,129)),
            'wnx': dict((str(i), WNX[str(i%2+1)]) for i in range(1,129)),
        }
        if not size:
            with storage.writer(history.path):
                write, _ = timed(storage.write_json, history.path,
                                 {'schema_version':1, 'battles':[]})
        else:
            write, _ = timed(history.upsert_many, records)
        load, saved = timed(history.load)
        duplicate, state = timed(history.upsert, records[-1]) if size else (None, None)
        if size:
            assert state == 'duplicate'
        logical = sessions.Sessions(NOW-3600)
        windows = [timed(logical.select, saved, period, NOW)[0]
                   for period in ('current','6h','24h','7d')]
        overview, _ = timed(statistics.aggregate, saved)
        vehicles, _ = timed(statistics.by_vehicle, saved, tables)
        wn8, _ = timed(ratings.calculate, 'wn8', saved, tables['wn8'])
        wnx, _ = timed(ratings.calculate, 'wnx', saved, tables['wnx'])
        api = contract.SessionData(history, logical, tables)
        payloads = [api.card('7d', NOW), api.overview('7d', NOW),
                    api.vehicles('7d', NOW), api.history_page('7d', NOW)]
        lengths = [len(contract.serialize(payload)) for payload in payloads]
        assert len(saved) == size and payloads[1]['summary']['battles'] == size
        values = [write, load, duplicate] + windows + [overview, vehicles, wn8, wnx]
        return [str(size)] + ['%.2f' % x if x is not None else '-' for x in values] + [
            str(os.path.getsize(history.path))] + [str(x) for x in lengths]
    finally:
        shutil.rmtree(root)


if __name__ == '__main__':
    print(platform.python_version(), platform.platform(), platform.processor())
    print('N | Write | Load | Duplicate | Current | 6h | 24h | 7d | Overview | Vehicles | WN8 | WNX | File | Card | Overview JSON | Vehicles JSON | History JSON')
    for size in SIZES:
        print(' | '.join(benchmark(size)))
