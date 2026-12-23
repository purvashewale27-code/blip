"""Read single files out of a huge zip on a web server without downloading it all.

A zip keeps its table of contents at the END of the file. HTTP lets us ask for a
byte range, so we fetch the table of contents, then only the members we need.
Python's zipfile does the zip work; this class just makes a URL look like a file.
"""
import io
import time
import urllib.request


class HttpFile(io.RawIOBase):
    BLOCK = 1 << 20  # fetch 1 MB at a time so tiny reads don't cause many requests

    def __init__(self, url):
        self.url, self.pos, self.downloaded = url, 0, 0
        self.cache = {}
        with self._open("bytes=0-0") as r:
            if r.status != 206:
                raise RuntimeError("Server does not support partial downloads")
            self.size = int(r.headers["Content-Range"].split("/")[1])

    def _open(self, byte_range):
        for attempt in range(6):
            try:
                req = urllib.request.Request(self.url, headers={"Range": byte_range})
                return urllib.request.urlopen(req, timeout=60)
            except OSError:
                if attempt == 5:
                    raise
                time.sleep(5 * (attempt + 1))

    def _block(self, n):
        if n not in self.cache:
            start = n * self.BLOCK
            end = min(start + self.BLOCK, self.size) - 1
            with self._open(f"bytes={start}-{end}") as r:
                data = r.read()
            if len(data) != end - start + 1:
                raise RuntimeError("Short read from server")
            self.downloaded += len(data)
            if len(self.cache) > 32:
                self.cache.pop(next(iter(self.cache)))
            self.cache[n] = data
        return self.cache[n]

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=0):
        self.pos = offset + {0: 0, 1: self.pos, 2: self.size}[whence]
        return self.pos

    def readinto(self, buffer):
        if self.pos >= self.size:
            return 0
        n, offset = divmod(self.pos, self.BLOCK)
        chunk = self._block(n)[offset:offset + len(buffer)]
        buffer[:len(chunk)] = chunk
        self.pos += len(chunk)
        return len(chunk)
