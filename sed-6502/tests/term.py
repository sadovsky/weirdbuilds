"""Drive the emulator through a real pseudo-terminal, as a person would."""
import os
import pty
import select
import time

from vectors import ENV, ROOT, SED


class Terminal:
    def __init__(self, *files, script="6502.sed"):
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            os.chdir(ROOT)
            os.execvpe(SED, [SED, "-nuEf", script, *files, "-"], ENV)
        self.text = ""

    def expect(self, want, timeout=20):
        """Read until `want` shows up in the output that has not been consumed."""
        end = time.time() + timeout
        while want not in self.text:
            left = end - time.time()
            if left <= 0 or not select.select([self.fd], [], [], left)[0]:
                raise AssertionError(f"no {want!r} in {self.text!r}")
            self.text += os.read(self.fd, 4096).decode().replace("\r", "")
        head, _, self.text = self.text.partition(want)
        return head + want

    def type(self, line):
        os.write(self.fd, (line + "\n").encode())

    def close(self):
        os.write(self.fd, b"\x04")
        try:
            while os.read(self.fd, 4096):
                pass
        except OSError:
            pass
        os.close(self.fd)
        return os.waitpid(self.pid, 0)[1]
