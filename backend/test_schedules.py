from datetime import datetime,timezone,timedelta
from uuid import uuid4
from unittest.mock import patch
import pytest
from fastapi import HTTPException
from schedules import Schedule,validate_schedule

def make(**kw):
    return Schedule(**({"video_id":uuid4(),"channel_id":uuid4(),"title":"Product video","scheduled_at":datetime.now(timezone.utc)+timedelta(hours=1),"made_for_kids":False}|kw))

def test_past_rejected():
    with pytest.raises(HTTPException):
        validate_schedule(make(scheduled_at=datetime.now(timezone.utc)-timedelta(hours=1)),"u")

def test_future_schedule_owner_checks():
    with patch("schedules.owned",side_effect=[{"product_id":"p"},{"is_active":True}]) as own:
        result=validate_schedule(make(),"u")
        assert result["made_for_kids"] is False
        assert own.call_count==2

def test_inactive_channel():
    with patch("schedules.owned",side_effect=[{},{"is_active":False}]):
        with pytest.raises(HTTPException):
            validate_schedule(make(),"u")
