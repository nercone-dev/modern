from typing import TYPE_CHECKING, Optional
from datetime import datetime, timezone

from ..color import Color
from ..table import TextPart
from . import main

if TYPE_CHECKING:
    from .main import Logger

class TimestampPart(main.LoggerPart):
    def __init__(self, format: str = "%Y-%m-%dT%H:%M:%SZ", color: Color = Color("gray")) -> None:
        self.format = format
        self.color = color

    def render(self, logger: "Logger", width: Optional[int]) -> str:
        return str(self.color) + datetime.now(timezone.utc).strftime(self.format) + str(Color("reset"))

class NamePart(main.LoggerPart):
    def render(self, logger: "Logger", width: Optional[int]) -> str:
        return str(logger.primary_color) + logger.process_name + str(Color("reset"))

class LevelPart(main.LoggerPart):
    def render(self, logger: "Logger", width: Optional[int]) -> str:
        return str(logger.level.color()) + logger.level.value.ljust(main.LogLevel.max_width()) + str(Color("reset"))

class MessagePart(main.LoggerPart):
    """The logged text. It is flexible, so the parts after it are pushed to the right edge; the lines of a multi-line text start in the same column."""

    flexible = True

    def render(self, logger: "Logger", width: Optional[int]) -> str:
        return logger.message
