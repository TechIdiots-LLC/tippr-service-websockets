"""Unit tests for SocketServer."""
import unittest

from baseplate.lib.secrets import SecretsStore
import geventwebsocket.websocket
from geventwebsocket.websocket import WebSocket
from mock import (
    call,
    Mock,
    patch,
)

from reddit_service_websockets.socketserver import (
    SocketServer,
    UnauthorizedError,
)

class SocketServerTests(unittest.TestCase):

    def setUp(self):
        secrets = SecretsStore("example_secrets.json")
        self.server = SocketServer(
            metrics=Mock(),
            dispatcher=Mock(),
            secrets=secrets,
            ping_interval=1,
            admin_auth='test-auth',
            conn_shed_rate=5,
        )

    def test_authorized(self):
        environ = {
            'HTTP_AUTHORIZATION': 'Basic test-auth',
        }
        self.assertTrue(self.server._authorized_to_quiesce(environ))

    def test_authorized_rejects_bad_auth(self):
        environ = {
            'HTTP_AUTHORIZATION': 'Basic bad-auth',
        }
        self.assertFalse(self.server._authorized_to_quiesce(environ))

    def test_authorized_rejects_no_auth(self):
        self.assertFalse(self.server._authorized_to_quiesce({}))

    def test_unauthorized_quiesce(self):
        environ = {
            'HTTP_AUTHORIZATION': 'Basic bad-auth',
        }
        with self.assertRaises(UnauthorizedError):
            self.server._quiesce(environ)

    def test_shed_connections(self):
        mock_conn = Mock()
        self.server._shed_connections(set([mock_conn]))
        mock_conn.send_frame.assert_called_with("", mock_conn.OPCODE_CLOSE)

    def test_shed_connections_handles_errors_gracefully(self):
        mock_bad_conn = Mock()
        mock_bad_conn.send_frame.side_effect = geventwebsocket.WebSocketError
        mock_good_conn = Mock()
        self.server._shed_connections(set([mock_bad_conn, mock_good_conn]))
        mock_good_conn.send_frame.assert_called_with("", mock_good_conn.OPCODE_CLOSE)

    def test_quiesce_sets_server_quiesced(self):
        environ = {
            'HTTP_AUTHORIZATION': 'Basic test-auth',
        }
        self.assertFalse(self.server.quiesced)
        self.server._quiesce(environ)
        self.assertTrue(self.server.quiesced)

    @patch('gevent.spawn_later')
    def test_quiesce_with_conns(self, gevent_patch):
        environ = {
            'HTTP_AUTHORIZATION': 'Basic test-auth',
        }
        mock_conn = Mock()
        self.server.connections = set([mock_conn])

        self.server._quiesce(environ)

        calls = [
            # 31 -> shed_delay_seconds + 1 second for iteration
            call(31, self.server._shed_connections, [mock_conn]),
            # 41 -> shed_delay_seconds + 1 second for iteration +
            #       termination_delay_secs
            call(41, self.server._shutdown),
        ]
        gevent_patch.assert_has_calls(calls)



class ReportErrorTests(unittest.TestCase):
    """report_error sends the request's method, path and a few headers,
    never its query string (the signed token) or cookies."""

    def environ(self):
        return {
            "REQUEST_METHOD": "GET",
            "PATH_INFO": "/websocket",
            "QUERY_STRING": "m=secret-signature&e=123",
            "HTTP_HOST": "ws.example.com",
            "HTTP_USER_AGENT": "test",
            "HTTP_COOKIE": "session=secret",
            "HTTP_AUTHORIZATION": "Basic secret",
        }

    def test_what_is_sent(self):
        from reddit_service_websockets import socketserver
        scope = Mock()
        new_scope = Mock()
        new_scope.return_value.__enter__ = Mock(return_value=scope)
        new_scope.return_value.__exit__ = Mock(return_value=False)
        with patch.object(socketserver.sentry_sdk, "new_scope", new_scope), \
                patch.object(socketserver.sentry_sdk,
                             "capture_exception") as capture:
            try:
                raise KeyError("boom")
            except KeyError as e:
                socketserver.report_error(self.environ())
                capture.assert_called_once_with(e)
        name, context = scope.set_context.call_args[0]
        self.assertEqual(name, "request")
        self.assertEqual(context, {
            "method": "GET",
            "url": "/websocket",
            "headers": {"Host": "ws.example.com", "User-Agent": "test"},
        })
        self.assertNotIn("secret", repr(scope.mock_calls))

    def test_the_error_is_still_raised(self):
        secrets = SecretsStore("example_secrets.json")
        server = SocketServer(
            metrics=Mock(), dispatcher=Mock(), secrets=secrets,
            ping_interval=1, admin_auth="test-auth", conn_shed_rate=5)
        with patch.object(server, "_handle_request",
                          side_effect=KeyError("boom")), \
                patch("reddit_service_websockets.socketserver.report_error"
                      ) as report:
            with self.assertRaises(KeyError):
                server(self.environ(), Mock())
        report.assert_called_once()

    def test_frame_variables_are_dropped(self):
        from reddit_service_websockets import socketserver
        event = {"exception": {"values": [{"stacktrace": {"frames": [
            {"function": "__call__", "vars": {"environ": self.environ()}},
            {"function": "_handle_request"},
        ]}}]}}
        cleaned = socketserver._without_frame_variables(event, {})
        self.assertNotIn("secret", repr(cleaned))
        self.assertEqual(
            [f["function"] for f in
             cleaned["exception"]["values"][0]["stacktrace"]["frames"]],
            ["__call__", "_handle_request"])

    def test_reporting_never_raises(self):
        from reddit_service_websockets import socketserver
        with patch.object(socketserver.sentry_sdk, "new_scope",
                          side_effect=RuntimeError("no sentry")):
            socketserver.report_error(self.environ())
