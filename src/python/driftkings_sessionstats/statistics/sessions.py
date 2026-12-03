"""UTC session selection over normalized records."""
import time

from ..data.models import TEXT, time_value

WINDOWS = {'6h': 21600, '24h': 86400, '7d': 604800}


class Sessions(object):
    def __init__(self, started_at=None):
        self.started_at = self._now(started_at)

    @staticmethod
    def _now(now):
        return time_value(time.time() if now is None else now)

    def reset(self, now=None):
        now = self._now(now)
        if now < self.started_at:
            raise ValueError('reset precedes current session')
        self.started_at = now
        return now

    def bounds(self, period, now=None):
        """(session, start, now) for a period. The period is resolved before any record is read."""
        now = self._now(now)
        if not isinstance(period, TEXT):
            raise ValueError('unknown session period')
        if period == 'current':
            start = self.started_at
        elif period in WINDOWS:
            start = max(0, now - WINDOWS[period])
        else:
            raise ValueError('unknown session period')
        return {'type': period, 'started_at': start, 'generated_at': now}, start, now

    @staticmethod
    def filter(records, start, now):
        return [row for row in records if start <= row['battle_started_at'] <= now and
                row['result_received_at'] <= now]

    def select(self, records, period, now=None):
        session, start, now = self.bounds(period, now)
        return session, self.filter(records, start, now)
