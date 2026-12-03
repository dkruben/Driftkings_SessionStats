"""Merge rules for one battle identity, shared by every history schema (Python 2.7 and 3)."""
from . import models


class ResultConflict(ValueError):
    """Two payloads disagree about a known battle field."""

    def __init__(self, arena_id, field):
        self.arena_id = arena_id
        self.field = field
        self.index = None
        ValueError.__init__(self, 'arena %s: conflict in %s' % (arena_id, field))


def merge(old, incoming, correction):
    """Return (status, merged) for an incoming normalized row against the stored row (or None).

    status is one of 'inserted', 'enriched', 'corrected' or 'duplicate'. Raises ResultConflict when a known or
    unknown field with a different non-null value would be overwritten without an explicit correction, or when an
    immutable identity field would change. Unknown fields follow the same rules as known fields."""
    if old is None:
        return 'inserted', incoming
    merged = dict(old)
    fields = set(models.FIELDS) | set(key for key in old if key not in models.FIELDS)
    fields |= set(key for key in incoming if key not in models.FIELDS)
    for field in fields:
        value = incoming.get(field)
        if field == 'result_received_at' or value is None or value == old.get(field):
            continue
        if old.get(field) is not None and (not correction or field in models.IMMUTABLE):
            raise ResultConflict(incoming['arena_id'], field)
        merged[field] = value
    if merged == old:
        return 'duplicate', old
    # The first receipt is retained when valid for the enriched record.
    if (merged['battle_ended_at'] is not None and
            merged['battle_ended_at'] > old['result_received_at']):
        merged['result_received_at'] = incoming['result_received_at']
    return ('corrected' if correction else 'enriched'), models.battle_legacy(merged)
