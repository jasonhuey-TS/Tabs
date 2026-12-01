"""How long ago people were last active, in the bands the Overview bar shows."""
from datetime import timedelta, timezone


def activity_buckets(lasts, now) -> dict:
    """How long ago each person last did anything: within 30 days, 31-60, 61-90, longer, or nothing recorded at all.
    The first bucket uses the same cut-off as 'active' with a 30-day threshold, so the two always agree."""
    out = {"d30": 0, "d60": 0, "d90": 0, "older": 0, "none": 0}
    for last in lasts:
        if last is None:
            out["none"] += 1
            continue
        last = last.replace(tzinfo=timezone.utc) if last.tzinfo is None else last
        out["d30" if last >= now - timedelta(days=30) else "d60" if last >= now - timedelta(days=60) else "d90" if last >= now - timedelta(days=90) else "older"] += 1
    return out
