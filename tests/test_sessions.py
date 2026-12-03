import unittest

from driftkings_sessionstats.statistics.sessions import Sessions, WINDOWS
from fixtures import NOW, record


class SessionTests(unittest.TestCase):
    def test_inclusive_bounds_and_expiration(self):
        sessions = Sessions(NOW-3600)
        for period, seconds in WINDOWS.items():
            boundary = NOW - seconds
            records = [record(1, battle_started_at=boundary),
                       record(2, battle_started_at=boundary-1),
                       record(3, battle_started_at=NOW),
                       record(4, battle_started_at=NOW+1, result_received_at=NOW+1)]
            session, rows = sessions.select(records, period, NOW)
            self.assertEqual(session['started_at'], boundary)
            self.assertEqual([row['arena_id'] for row in rows], ['1','3'])
            self.assertEqual(len(sessions.select(records[:1], period, NOW+1)[1]), 0)

    def test_reset_and_late_result(self):
        sessions = Sessions(NOW-1000)
        late = record(1, result_received_at=NOW+60)
        after = record(2, battle_started_at=NOW, result_received_at=NOW+60)
        self.assertEqual(sessions.select([late], 'current', NOW)[1], [])
        self.assertEqual(sessions.select([late], 'current', NOW+61)[1], [late])
        sessions.reset(NOW)
        self.assertEqual(sessions.select([late,after], 'current', NOW+60)[1], [after])
        for period in WINDOWS:
            self.assertEqual(sessions.select([late,after], period, NOW+60)[1], [late,after])
        self.assertEqual(sessions.select([], 'current', NOW)[1], [])
        with self.assertRaises(ValueError):
            sessions.reset(NOW-1)
        with self.assertRaises(ValueError):
            sessions.select([], 'week', NOW)
        with self.assertRaises(ValueError):
            sessions.select([], [], NOW)
