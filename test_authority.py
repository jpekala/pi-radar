from email.message import Message
import unittest
from authority import allowed, configured, same_origin


class Authorities(unittest.TestCase):
    def test_separate_listeners(self):
        custom = configured('http://Radar.local:8787', 8787)
        for host, dashboard, admin in [
                ('radar.local:8787', True, False),
                ('127.0.0.1:18087', False, True),
                ('192.0.2.1:8787', True, False),
                ('other.local:8787', False, False)]:
            h = Message()
            h['Host'] = host
            self.assertEqual(allowed(h, ('192.0.2.1', 8787), custom, False), dashboard)
            self.assertEqual(allowed(h, ('127.0.0.1', 18087), custom, True), admin)
            self.assertFalse(same_origin(h))
            h['Origin'] = 'http://' + host
            self.assertTrue(same_origin(h))

    def test_configuration(self):
        self.assertEqual(configured('http://radar.local', 80), 'radar.local')
        for value in ('http://example.local:8081', 'http://a.local:8080/path', 'https://a.local:8080'):
            with self.assertRaises(ValueError):
                configured(value, 8080)
