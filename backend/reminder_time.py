"""Accept explicit local wall-clock times, never numeric seconds."""
from datetime import time
import re
from typing import Annotated

from pydantic import BeforeValidator

CLOCK_MINUTE = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9](?::00)?")


def clock_minute(value):
    if isinstance(value, time):
        if value.tzinfo is None and value.second == value.microsecond == 0:
            return value
    elif isinstance(value, str) and CLOCK_MINUTE.fullmatch(value):
        return value
    raise ValueError("Choose an hour and minute, for example 22:00.")


ReminderTime = Annotated[time, BeforeValidator(clock_minute)]
