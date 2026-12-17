import io
import socket
import unittest
from unittest.mock import Mock, patch

from http_limits import HeaderReader, LimitedServer, LimitedHandler, expire, DEADLINE


class Limits(unittest.TestCase):
    def test_reader_bounds(self):
        stream = HeaderReader(io.BytesIO(b"ab\n"))
        stream.left = 3
        self.assertEqual(stream.readline(), b"ab\n")
        self.assertEqual(stream.left, 0)
        with self.assertRaises(ValueError):
            stream.read(8193)
        with self.assertRaises(ValueError):
            HeaderReader(io.BytesIO(b"ab")).readline(1)

    def test_independent_slots(self):
        with LimitedServer(('127.0.0.1', 0), Mock(), 1) as a, LimitedServer(('127.0.0.1', 0), Mock(), 1) as b:
            conn = Mock()
            self.assertTrue(a.slots.acquire(False))
            a.process_request(conn, ())
            conn.close.assert_called_once()
            self.assertTrue(b.slots.acquire(False))
            a.finish_request = Mock()
            a.process_request_thread(Mock(), ())
            self.assertTrue(a.slots.acquire(False))
            a.slots.release()
            with patch('threading.Thread.start', side_effect=RuntimeError):
                with self.assertRaises(RuntimeError):
                    a.process_request(Mock(), ())
            self.assertTrue(a.slots.acquire(False))

    def test_deadline_cleanup(self):
        handler = Mock()
        handler.handle_one_request.side_effect = TimeoutError
        with patch('threading.Timer') as timer:
            LimitedHandler.handle(handler)
            timer.assert_called_once_with(DEADLINE, expire, (handler.connection,))
            timer.return_value.cancel.assert_called_once()
        expire(handler.connection)
        handler.connection.shutdown.assert_called_once_with(socket.SHUT_RDWR)
