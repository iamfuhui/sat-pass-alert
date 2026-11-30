from datetime import datetime, timedelta

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text

from app.db import SessionLocal, engine
from app.models import Notification
from app.push_hours import within_push_hours
from app.worker import deliver
from test_worker import seed


WINDOWS = [{'start': '08:00', 'end': '12:00'}, {'start': '22:00', 'end': '06:00'}]


@pytest.mark.parametrize(('hour', 'minute', 'allowed'), [
    (8, 0, True), (11, 59, True), (12, 0, False), (15, 0, False),
    (22, 0, True), (0, 0, True), (5, 59, True), (6, 0, False),
])
def test_daily_and_overnight_boundaries(hour, minute, allowed):
    assert within_push_hours(datetime(2026, 11, 30, hour, minute), 'UTC', WINDOWS) is allowed


def test_station_timezone_and_daylight_saving():
    window = [{'start': '09:00', 'end': '10:00'}]
    utc = datetime(2026, 7, 1, 13, 0)
    assert within_push_hours(utc, 'America/New_York', window)
    assert not within_push_hours(utc, 'UTC', window)
    assert within_push_hours(utc, 'UTC', [])


def test_station_profile_saves_and_preserves_settings(admin):
    initial = admin.get('/api/v1/me').json()
    assert initial['timezone'] == 'UTC' and initial['timezone_configured'] is False
    response = admin.put('/api/v1/me', json={
        'locator': 'OM20', 'timezone': 'Asia/Shanghai', 'push_windows': WINDOWS,
    })
    assert response.status_code == 200
    result = response.json()
    assert result['timezone_configured'] and result['push_windows'] == WINDOWS
    assert result['timezone'] == 'Asia/Shanghai'
    assert admin.put('/api/v1/me', json={'locator': 'OM20'}).json()['push_windows'] == WINDOWS
    assert admin.get('/api/v1/me').json()['timezone'] == 'Asia/Shanghai'

    for invalid in ([{'start': '12:00', 'end': '12:00'}], [{'start': '24:00', 'end': '06:00'}]):
        assert admin.put('/api/v1/me', json={'locator': 'OM20', 'push_windows': invalid}).status_code == 422
    assert admin.get('/api/v1/me').json()['push_windows'] == WINDOWS
    assert admin.put('/api/v1/me', json={'locator': 'OM20', 'push_windows': []}).json()['push_windows'] == []


def test_delivery_rechecks_window_at_actual_send_time():
    now = datetime(2026, 11, 30, 11, 59, 59)
    with SessionLocal() as db:
        user = seed(db)
        user.push_windows_json = '[{"start":"08:00","end":"12:00"}]'
        reminder = Notification(user_id=user.id, norad_id=25544, title='test', body='test',
            due_at=now, aos=now + timedelta(minutes=10))
        db.add(reminder)
        db.commit()
        times = iter([now, now + timedelta(seconds=1)])
        deliver(db, now, lambda *_: pytest.fail('should skip after window closes'), clock=times.__next__)
        assert reminder.state == 'suppressed' and reminder.attempts == 0


def test_upgrade_retains_existing_timezone_and_unrestricted_delivery():
    config = Config('alembic.ini')
    command.downgrade(config, 'f985e4a1bd00')
    with engine.begin() as db:
        db.execute(text("""
            INSERT INTO users (id, username, password_hash, is_admin, approved, latitude,
                longitude, altitude_m, timezone)
            VALUES (80, 'previous', 'test', 0, 1, 0, 0, 0, 'Asia/Shanghai')
        """))
    command.upgrade(config, 'head')
    with engine.connect() as db:
        row = db.execute(text("""
            SELECT timezone, timezone_configured, push_windows_json FROM users WHERE id = 80
        """)).one()
    assert tuple(row) == ('Asia/Shanghai', True, None)
