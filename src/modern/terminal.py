import os
import io
import sys
import atexit
import threading
import time
from typing import Any, Iterable, List, Optional, TextIO, Tuple, TypeVar

if os.name == "nt":
    import msvcrt
else:
    import termios

from .text import Text

class TerminalRegion:
    """A block of lines kept at the bottom of a Terminal and redrawn in place.

    Subclasses implement render. Each string it returns is one line and must not contain a newline;
    a line wider than the terminal is allowed and wraps.
    """

    def render(self, width: int) -> List[str]:
        raise NotImplementedError

    def cursor(self) -> Optional[Tuple[int, int]]:
        """Where the cursor rests after the last render, as (line, column) within this region, or None to leave it below the live area."""
        return None

    @property
    def animated(self) -> bool:
        """Whether the region draws an animation that runs on its own time.

        The default is False: the region is redrawn only when Terminal.refresh() asks for it.
        A region that returns True, such as a table with an indeterminate progress bar,
        is repainted on every interval while it is attached, until it returns False again.
        """
        return False

Region = TypeVar("Region", bound=TerminalRegion)

class TerminalProxy:
    """A text stream that passes everything written to it to Terminal.write, so that it lands above the live area."""

    def __init__(self, terminal: "Terminal") -> None:
        self.terminal = terminal

    def __getattr__(self, name: str) -> Any:  # Any: every other attribute of the wrapped stream, whatever its type.
        return getattr(self.terminal.stream, name)

    def write(self, content: str) -> int:
        self.terminal.write(content)
        return len(content)

    def writelines(self, lines: Iterable[str]) -> None:
        for line in lines:
            self.write(line)

    def flush(self) -> None:
        self.terminal.stream.flush()

class Terminal:
    """An output stream with a live area: regions attached to it stay below everything else written and are redrawn in place.

    When the stream is not a terminal (a file or a pipe), nothing is drawn in place: regions are written once, when frozen.
    """

    shared: Optional["Terminal"] = None
    shared_lock = threading.Lock()

    fallback_size = os.terminal_size((80, 24))

    def __init__(self, stream: Optional[TextIO] = None, *, interactive: Optional[bool] = None, size: Optional[os.terminal_size] = None, interval: float = 0.03) -> None:
        self.stream: TextIO = stream if stream is not None else Terminal.standard_output()
        self.interactive: bool = Terminal.detect(self.stream) if interactive is None else interactive
        self.fixed_size: Optional[os.terminal_size] = size
        self.interval: float = interval

        self.lock = threading.RLock()
        self.regions: List[TerminalRegion] = []

        self.pending: str = ""
        self.line_start: bool = True
        self.rows: int = 0
        self.cursor_row: int = 0

        self.proxy: Optional[TerminalProxy] = None
        self.registered: bool = False

        self.dirty: bool = False
        self.wake = threading.Event()
        self.painter: Optional[threading.Thread] = None

    @classmethod
    def default(cls) -> "Terminal":
        """The Terminal on standard output that Logger and ProgressBar use when none is given."""
        with cls.shared_lock:
            if cls.shared is None:
                cls.shared = cls()
            return cls.shared

    @staticmethod
    def standard_output() -> TextIO:
        """sys.stdout, or the stream behind it when it is the proxy of a Terminal."""
        if isinstance(sys.stdout, TerminalProxy):
            return sys.stdout.terminal.stream
        return sys.stdout

    @staticmethod
    def detect(stream: TextIO) -> bool:
        try:
            return stream.isatty()
        except (AttributeError, ValueError):
            return False

    def size(self) -> os.terminal_size:
        """The fixed size if one was given; otherwise COLUMNS and LINES when set, then the size of the stream's terminal, then 80x24."""
        if self.fixed_size is not None:
            return self.fixed_size

        try:
            measured = os.get_terminal_size(self.stream.fileno())
        except (AttributeError, ValueError, OSError, io.UnsupportedOperation):
            measured = Terminal.fallback_size

        columns = Terminal.environment("COLUMNS") or measured.columns or Terminal.fallback_size.columns
        lines = Terminal.environment("LINES") or measured.lines or Terminal.fallback_size.lines
        return os.terminal_size((columns, lines))

    @staticmethod
    def environment(name: str) -> int:
        try:
            return max(0, int(os.environ.get(name, "")))
        except ValueError:
            return 0

    def width(self) -> int:
        return max(1, self.size().columns)

    def height(self) -> int:
        return max(1, self.size().lines)

    def attach(self, region: Region) -> Region:
        """Add region to the bottom of the live area. Attaching a region that is already attached does nothing."""
        with self.lock:
            if region in self.regions:
                return region
            if not self.interactive:
                self.regions.append(region)
                return region

            # A line written without its newline before the live area appeared would be erased with it.
            output = self.erasure() if self.regions else ("" if self.line_start else "\n")
            self.line_start = True
            self.regions.append(region)
            self.capture()
            try:
                output += self.paint()
            except BaseException:
                self.regions.remove(region)
                if not self.regions:
                    self.release()
                raise
            self.emit(output)
            if region.animated:
                # An animated region draws on its own time: the painter must run to repaint it every interval.
                self.refresh()
        return region

    def detach(self, region: TerminalRegion) -> bool:
        """Remove region from the live area and erase it. Returns whether it was attached."""
        return self.remove(region, keep=False)

    def freeze(self, region: TerminalRegion) -> bool:
        """Remove region from the live area and leave its last rendering in the output. Returns whether it was attached."""
        return self.remove(region, keep=True)

    def remove(self, region: TerminalRegion, keep: bool) -> bool:
        with self.lock:
            if region not in self.regions:
                return False

            output = self.erasure() if self.interactive else ""
            self.regions.remove(region)
            if keep:
                output += "".join(line + "\n" for line in region.render(self.width()))

            if self.interactive:
                if not self.regions:
                    output += self.pending
                    self.line_start = not self.pending
                    self.pending = ""
                    self.release()
                    self.wake.set()
                output += self.paint()

            self.emit(output)
            return True

    def write(self, content: str) -> None:
        """Write content above the live area. While regions are attached, a line is held back until its newline arrives."""
        with self.lock:
            if not self.interactive or not self.regions:
                self.emit(content)
                if content:
                    self.line_start = content.endswith("\n")
                return

            self.pending += content
            complete, newline, rest = self.pending.rpartition("\n")
            if not newline:
                return
            self.pending = rest
            self.emit(self.erasure() + complete + newline + self.paint())

    def redraw(self) -> None:
        """Redraw the live area now."""
        with self.lock:
            self.dirty = False
            if self.interactive and self.regions:
                self.emit(self.erasure() + self.paint())

    def refresh(self) -> None:
        """Ask for the live area to be redrawn soon. Requests made within interval seconds of each other share one redraw."""
        with self.lock:
            if not self.interactive or not self.regions:
                return
            self.dirty = True
            if self.painter is None:
                self.painter = threading.Thread(target=self.run, name="modern.Terminal", daemon=True)
                self.painter.start()
            self.wake.set()

    def run(self) -> None:
        try:
            while True:
                with self.lock:
                    animated = any(region.animated for region in self.regions)
                # An animated region draws on its own time: wait an interval to repaint it, and wait the next one as long as it is animated. Otherwise, wait for a refresh.
                if self.wake.wait(self.interval if animated else None):
                    time.sleep(self.interval)
                with self.lock:
                    self.wake.clear()
                    if self.dirty or any(region.animated for region in self.regions):
                        self.redraw()
                    if not self.regions:
                        self.painter = None
                        return
        except BaseException:
            # Without this, refresh would keep waking a thread that is gone, and nothing would be redrawn again.
            with self.lock:
                if self.painter is threading.current_thread():
                    self.painter = None
            raise

    def close(self) -> None:
        """Stop drawing in place: leave the live area as it is, write any held-back text and give standard output back. Called at exit."""
        with self.lock:
            if self.interactive and self.regions and self.cursor_row < self.rows:
                self.emit(f"\033[{self.rows - self.cursor_row}B\r")
            self.regions = []
            self.rows = 0
            self.cursor_row = 0
            self.emit(self.pending)
            self.line_start = not self.pending
            self.pending = ""
            self.release()
            self.wake.set()

    def emit(self, output: str) -> None:
        if output:
            self.stream.write(output)
        self.stream.flush()

    def erasure(self) -> str:
        """The escape sequences that move the cursor to the top of the live area and clear it."""
        if not self.rows:
            return ""
        return (f"\033[{self.cursor_row}A" if self.cursor_row else "") + "\r\033[J"

    def paint(self) -> str:
        """Render every region and return the output that draws them from the cursor's position, remembering the size drawn."""
        width = self.width()
        limit = max(1, self.height() - 1)

        lines: List[str] = []
        rows: List[int] = []
        target: Optional[Tuple[int, int]] = None

        for region in self.regions:
            rendered = region.render(width)
            cursor = region.cursor()
            if cursor is not None and 0 <= cursor[0] < len(rendered):
                target = (len(lines) + cursor[0], cursor[1])
            for line in rendered:
                lines.append(line)
                rows.append(Terminal.rows_of(line, width))

        # The cursor cannot move above the top of the screen, so a live area taller than the screen could not be erased: keep its bottom part.
        start = 0
        total = sum(rows)
        while total > limit and start < len(lines) - 1:
            total -= rows[start]
            start += 1

        output = "".join(line + "\n" for line in lines[start:])
        self.rows = total
        self.cursor_row = total

        if target is not None and target[0] >= start:
            index, offset = target
            wrapped = min(offset // width, rows[index] - 1)
            column = min(offset - wrapped * width, width - 1)
            row = sum(rows[start:index]) + wrapped
            output += f"\033[{total - row}A\r" + (f"\033[{column}C" if column else "")
            self.cursor_row = row

        return output

    def capture(self) -> None:
        if not self.registered:
            atexit.register(self.close)
            self.registered = True
        if self.proxy is None and sys.stdout is self.stream:
            self.proxy = TerminalProxy(self)
            sys.stdout = self.proxy  # type: ignore[assignment]  # The proxy is a text stream by delegation, not by type.

    def release(self) -> None:
        if self.registered:
            atexit.unregister(self.close)
            self.registered = False
        if self.proxy is None:
            return
        if sys.stdout is self.proxy:
            sys.stdout = self.stream
        self.proxy = None

    @staticmethod
    def rows_of(line: str, width: int) -> int:
        """The number of screen rows line takes up on a terminal width columns wide."""
        return max(1, -(-Text.measure(line) // width))

class TerminalInput:
    """Reads characters from a terminal one at a time, without echo or line editing. Use it as a context manager.

    Ctrl+C arrives as "\\x03" instead of raising KeyboardInterrupt. Output processing is left on, so other threads can keep writing.
    Keys typed before the context is entered are kept.
    """

    def __init__(self, stream: Optional[TextIO] = None) -> None:
        self.stream: TextIO = stream if stream is not None else sys.stdin
        self.saved: Optional[List[Any]] = None  # Any: termios attributes mix integers and a list of control characters.

    @property
    def interactive(self) -> bool:
        return Terminal.detect(self.stream)

    def __enter__(self) -> "TerminalInput":
        if os.name != "nt":
            descriptor = self.stream.fileno()
            self.saved = termios.tcgetattr(descriptor)
            attributes = termios.tcgetattr(descriptor)
            attributes[0] &= ~(termios.BRKINT | termios.ICRNL | termios.INPCK | termios.ISTRIP | termios.IXON)
            attributes[3] &= ~(termios.ECHO | termios.ICANON | termios.IEXTEN | termios.ISIG)
            attributes[6][termios.VMIN] = 1
            attributes[6][termios.VTIME] = 0
            termios.tcsetattr(descriptor, termios.TCSANOW, attributes)
        return self

    def __exit__(self, *exception: Any) -> None:  # Any: the exception type, value and traceback, which are not used.
        if self.saved is not None:
            termios.tcsetattr(self.stream.fileno(), termios.TCSADRAIN, self.saved)
            self.saved = None

    def read(self) -> str:
        """One character, or "" at the end of input."""
        if os.name == "nt":
            return msvcrt.getwch()
        return self.stream.read(1)
