"""One line at the bottom of the terminal that shows how far the run has come."""

import logging
import time


class Progress(logging.StreamHandler):
    """Writes the log as usual, and keeps the progress on the line below. Only used in a real terminal."""

    def __init__(self, total: int, stream=None):
        super().__init__(stream)
        self.total = total
        self.finished = 0
        self.start = time.monotonic()
        self.width = 0

    def text(self) -> str:
        seconds = time.monotonic() - self.start
        speed = self.finished / seconds if seconds else 0
        line = f"{self.finished} of {self.total} ({self.finished * 100 // max(self.total, 1)} %)"
        if speed and self.finished < self.total:
            minutes, left = divmod(round((self.total - self.finished) / speed), 60)
            line += f", {speed:.1f} per second, about {minutes} min {left} s left"
        return line

    def emit(self, record: logging.LogRecord) -> None:
        self.clear()
        super().emit(record)
        self.draw()

    def step(self, _result=None) -> None:
        self.acquire()
        self.finished += 1
        self.clear()
        self.draw()
        self.release()

    def draw(self) -> None:
        line = self.text()
        self.width = len(line)
        self.stream.write(line)
        self.flush()

    def clear(self) -> None:
        self.stream.write("\r" + " " * self.width + "\r")
        self.width = 0
