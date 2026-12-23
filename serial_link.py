"""Reconnect only to the explicitly configured serial port."""
import threading


class SerialLink:
    require_handshake = True

    def __init__(self, factory, name):
        self.factory, self.name = factory, name
        self._lock = threading.Lock()
        self._port = None
        self._closed = False
        self.reconnect()

    def _drop(self):
        if self._port is not None:
            try:
                self._port.close()
            except OSError:
                pass
            self._port = None

    def reconnect(self):
        with self._lock:
            if self._closed:
                raise OSError("Serial link closed")
            if self._port is None:
                self._port = self.factory(self.name, 115200, timeout=0.2, write_timeout=1.0)

    def read_until(self, expected, size):
        with self._lock:
            if self._port is None:
                raise OSError("Serial link disconnected")
            try:
                return self._port.read_until(expected, size=size)
            except OSError:
                self._drop()
                raise

    def write(self, data):
        with self._lock:
            if self._port is None:
                return 0
            try:
                return self._port.write(data)
            except OSError:
                self._drop()
                return 0

    def close(self):
        with self._lock:
            self._closed = True
            self._drop()
