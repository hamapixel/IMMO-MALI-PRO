from io import StringIO
from unittest.mock import MagicMock, patch

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import OperationalError


@patch("core.management.commands.wait_for_db.sleep")
@patch("core.management.commands.wait_for_db.connections")
def test_wait_recovers_after_temporary_refusal(connections, sleep):
    db = connections.__getitem__.return_value
    db.cursor.side_effect = [OperationalError("refused"), MagicMock()]
    output = StringIO()
    call_command("wait_for_db", stdout=output)
    assert db.cursor.call_count == 2
    db.close.assert_called_once()
    sleep.assert_called_once_with(2)
    assert "PostgreSQL ready." in output.getvalue()


@patch("core.management.commands.wait_for_db.sleep")
@patch("core.management.commands.wait_for_db.connections")
def test_wait_stops_after_bounded_attempts(connections, sleep):
    db = connections.__getitem__.return_value
    db.cursor.side_effect = OperationalError("private connection details")
    with pytest.raises(CommandError, match="after 30 attempts") as error:
        call_command("wait_for_db", stdout=StringIO())
    assert db.cursor.call_count == 30
    assert sleep.call_count == 29
    assert "private connection details" not in str(error.value)
