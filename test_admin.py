import os
import tempfile
import unittest
from email.message import Message
from pathlib import Path
from unittest.mock import Mock, patch

from mqtt_admin import Access


class AdminTests(unittest.TestCase):
    def test_owner_rotation(self):
        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ, XDG_STATE_HOME=root):
            headers = Message()
            first = Access()
            path = Path(root) / 'pi-radar/mqtt-admin'
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertFalse(first.allows(headers))
            headers['Authorization'] = 'Bearer ' + path.read_text().strip()
            self.assertTrue(first.allows(headers))
            self.assertFalse(Access().allows(headers))
            path.unlink()
            path.mkdir()
            self.assertFalse(Access().enabled)
            self.assertEqual(list(path.parent.iterdir()), [path])

    def test_disabled(self):
        with patch('mqtt_admin.state_dir', side_effect=PermissionError):
            self.assertFalse(Access().allows(Message()))

    def test_denied_control_never_reaches_client(self):
        import radar
        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ, XDG_STATE_HOME=root), \
                patch('sys.argv', ['radar.py', '--mqtt-admin-port', '18087']), \
                patch('radar.LimitedServer') as server, patch('radar.threading.Thread'), \
                patch('mqtt_publisher.Client') as factory, patch('mqtt_publisher.handle_login') as action, \
                patch('dual.Rear'):
            radar.main()
            handler = server.call_args.args[1]
            request = Mock()
            request.headers = Message()
            request.server.admin = True
            for op in ('connect', 'disconnect', 'resume', 'forget'):
                request.path = '/api/mqtt-' + op
                handler.do_POST(request)
                request.reply.assert_called_with(403, {})
            action.assert_not_called()
            factory.return_value.restore.assert_called_once()
            request.headers['Authorization'] = 'Bearer ' + (Path(root) / 'pi-radar/mqtt-admin').read_text().strip()
            handler.do_POST(request)
            action.assert_called_once()
            request.server.admin = False
            handler.do_POST(request)
            action.assert_called_once()
