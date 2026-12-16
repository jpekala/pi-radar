"""Single-request HTTP connections with independent per-listener budgets."""
from http.server import ThreadingHTTPServer
import socket
import threading

LINE = 4096
HEAD = 16384
DEADLINE = 8


class HeaderReader:
    def __init__(self, stream):
        self.stream = stream
        self.left = HEAD

    def readline(self, limit=-1):
        cap = min(LINE, self.left)
        if limit >= 0:
            cap = min(cap, limit)
        line = self.stream.readline(cap + 1)
        if len(line) > cap:
            raise ValueError("HTTP header budget exceeded")
        self.left -= len(line)
        return line

    def read(self, size):
        if not 0 <= size <= 8192:
            raise ValueError("Body exceeds request budget")
        return self.stream.read(size)

    def __getattr__(self, attr):
        return getattr(self.stream, attr)


def expire(connection):
    try:
        connection.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass


class LimitedServer(ThreadingHTTPServer):
    request_queue_size = 12

    def __init__(self, address, handler, capacity):
        self.slots = threading.BoundedSemaphore(capacity)
        super().__init__(address, handler)

    def process_request(self, request, address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.slots.release()

    def handle_error(self, request, address):
        # Never include request data in the service journal.
        print("HTTP request failed", flush=True)


class LimitedHandler:
    timeout = 3

    def handle(self):
        self.rfile = HeaderReader(self.rfile)
        alarm = threading.Timer(DEADLINE, expire, (self.connection,))
        alarm.daemon = True
        alarm.start()
        try:
            # One request per connection, including the optional admin listener.
            self.handle_one_request()
        except (ValueError, OSError):
            self.close_connection = True
        finally:
            alarm.cancel()

    def parse_request(self):
        if not super().parse_request():
            return False
        lengths = self.headers.get_all('Content-Length', [])
        if (self.headers.get_all('Transfer-Encoding') or len(lengths) > 1
                or (lengths and (not lengths[0].isascii() or not lengths[0].isdigit()
                                 or len(lengths[0]) > 4 or int(lengths[0]) > 8192))):
            self.send_error(400)
            return False
        return True
