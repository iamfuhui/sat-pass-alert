from datetime import timezone
from zoneinfo import ZoneInfo


def within_push_hours(instant, zone, windows):
    """Check an actual send instant against daily station-local time windows."""
    if not windows:
        return True
    if instant.tzinfo is None:
        instant = instant.replace(tzinfo=timezone.utc)
    local = instant.astimezone(ZoneInfo(zone)).strftime('%H:%M')
    for window in windows:
        start, end = window['start'], window['end']
        if start < end and start <= local < end:
            return True
        if start > end and (local >= start or local < end):
            return True
    return False
