import math
import time
from typing import Optional, TYPE_CHECKING

from ..color import Color
from ..table import Alignment, TextPart
from . import main
from .eta import AutoETABackend, ETABackend, RateSample

if TYPE_CHECKING:
    from .main import ProgressBar

class BarPart(main.ProgressBarPart):
    """The bar itself. Without a length it is flexible and fills the width the other parts leave."""

    def __init__(self, length: Optional[int] = None, primary: str = "━", secondary: str = "━") -> None:
        self.length = length
        self.primary = primary
        self.secondary = secondary
        self.flexible = length is None

    def render(self, bar: "ProgressBar", width: Optional[int]) -> str:
        length = self.length if self.length is not None else (width or 0)
        filled = int(length * bar.fraction)
        return f"{bar.primary_color}{self.primary * filled}{bar.secondary_color}{self.secondary * (length - filled)}{Color('reset')}"

class NamePart(main.ProgressBarPart):
    def render(self, bar: "ProgressBar", width: Optional[int]) -> str:
        return str(bar.primary_color) + bar.name + str(Color("reset"))

class PercentagePart(main.ProgressBarPart):
    def render(self, bar: "ProgressBar", width: Optional[int]) -> str:
        if bar.completed:
            return str(bar.secondary_color) + "DONE" + str(Color("reset"))
        else:
            return str(bar.secondary_color) + str(int(bar.fraction * 100)).rjust(3) + "%" + str(Color("reset"))

class ProgressPart(main.ProgressBarPart):
    """The count, as (current/total). The numbers are as wide as the largest total among the bars of the same table."""

    def render(self, bar: "ProgressBar", width: Optional[int]) -> str:
        if bar.completed:
            return ""
        digits = max((len(str(other.total)) for other in bar.table.rows if isinstance(other, main.ProgressBar)), default=len(str(bar.total)))
        return str(bar.secondary_color) + "(" + str(bar.current).rjust(digits) + "/" + str(bar.total).rjust(digits) + ")" + str(Color("reset"))

class MessagePart(main.ProgressBarPart):
    """The message set with ProgressBar.set_message."""

    def render(self, bar: "ProgressBar", width: Optional[int]) -> str:
        return bar.message

class ETAPart(main.ProgressBarPart):
    """The estimated time until the bar finishes, as mm:ss or h:mm:ss."""

    align = Alignment.RIGHT

    def __init__(self, backend: Optional[ETABackend] = None) -> None:
        self.backend = backend or AutoETABackend()
        self.latest: Optional[RateSample] = None

    def render(self, bar: "ProgressBar", width: Optional[int]) -> str:
        if bar.completed or bar.current <= 0:
            return ""

        eta = self.backend.estimate(bar.current, bar.total)
        if eta is None or not math.isfinite(eta):
            return ""

        if self.latest is not None:
            eta = max(eta, time.monotonic() - self.latest.time)

        return str(bar.secondary_color) + ETAPart.format(eta) + str(Color("reset"))

    def on_update(self, bar: "ProgressBar") -> None:
        now = time.monotonic()
        if self.latest is None or bar.current != self.latest.current:
            self.latest = RateSample(now, bar.current)
        self.backend.update(now, bar.current)

    @staticmethod
    def format(seconds: float) -> str:
        seconds = max(0, round(seconds))
        minutes, seconds = divmod(seconds, 60)
        hours, minutes = divmod(minutes, 60)

        if hours:
            return f"{hours}:{minutes:02}:{seconds:02}"
        else:
            return f"{minutes:02}:{seconds:02}"

class SpeedPart(main.ProgressBarPart):
    """The current rate, as a number of items per second."""

    align = Alignment.RIGHT

    def __init__(self, backend: Optional[ETABackend] = None, unit: str = "it") -> None:
        self.backend = backend or AutoETABackend()
        self.unit = unit

    def render(self, bar: "ProgressBar", width: Optional[int]) -> str:
        if bar.completed or bar.current <= 0:
            return ""

        rate = self.backend.rate()
        if rate is None or not math.isfinite(rate) or rate <= 0:
            return ""

        return str(bar.secondary_color) + f"{rate:.2f}{self.unit}/s" + str(Color("reset"))

    def on_update(self, bar: "ProgressBar") -> None:
        self.backend.update(time.monotonic(), bar.current)
