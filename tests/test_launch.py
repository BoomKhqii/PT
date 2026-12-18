"""Check the launcher without opening the desktop or touching meeting data."""

import json
import unittest
from unittest.mock import Mock, patch

import launch


class LauncherTests(unittest.TestCase):
    def setUp(self):
        socket = self.enterContext(patch.object(launch.socket, "socket"))
        self.port = socket.return_value.__enter__.return_value
        self.start = self.enterContext(patch.object(launch.subprocess, "Popen"))
        self.server = self.start.return_value
        self.server.poll.return_value = None
        self.desktop = self.enterContext(patch.object(launch.subprocess, "run"))
        self.stop = self.enterContext(patch.object(launch, "stop_server"))
        self.enterContext(patch.object(launch.time, "sleep"))

    def test_waits_for_pt_then_stops_server_after_desktop(self):
        connection = self.enterContext(patch.object(launch, "HTTPConnection")).return_value
        schema = {"paths": {"/chat": {"post": {}}}, "components": {"schemas": {
            "ChatRequest": {"properties": {"extraction_attempt": {}}}}}}
        connection.getresponse.side_effect = [
            ConnectionRefusedError(),
            Mock(status=200, read=lambda: b'{"paths": {}}'),
            Mock(status=200, read=lambda: json.dumps(schema).encode()),
        ]

        def run_desktop(command, cwd):
            self.assertEqual(connection.getresponse.call_count, 3)
            self.stop.assert_not_called()
            self.assertEqual(command, [launch.PYTHON, "apps/desktop/main.py"])
            self.assertEqual(cwd, launch.ROOT)
            return Mock(returncode=0)

        self.desktop.side_effect = run_desktop
        self.assertEqual(launch.main(), 0)
        self.stop.assert_called_once_with(self.server)

    def test_occupied_port_leaves_existing_server_alone(self):
        self.port.bind.side_effect = OSError()
        with self.assertRaisesRegex(RuntimeError, "8000"):
            launch.main()
        self.start.assert_not_called()
        self.desktop.assert_not_called()
        self.stop.assert_not_called()

    def test_server_exit_prevents_desktop_start(self):
        self.server.poll.return_value = 1
        with self.assertRaisesRegex(RuntimeError, "exited"):
            launch.main()
        self.desktop.assert_not_called()

    def test_timeout_cleans_up_without_opening_desktop(self):
        with patch.object(launch.time, "monotonic", side_effect=[0, 181]):
            with self.assertRaisesRegex(RuntimeError, "did not respond"):
                launch.main()
        self.desktop.assert_not_called()
        self.stop.assert_called_once_with(self.server)
