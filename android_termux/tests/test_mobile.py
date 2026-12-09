import base64
import os
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

from android_termux.jarvis_mobile import _http_json

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi.testclient import TestClient

from dashboard.server import DashboardServer, _derive_key


class MobileHudTests(unittest.TestCase):
    def setUp(self):
        self.server = DashboardServer()
        self.server.mobile_mode = True
        self.client = TestClient(self.server.app)
        self.token = "mobile-test-token"
        self.key = "JARVIS8"
        self.server._tokens[self.token] = time.time()
        self.server._token_keys[self.token] = self.key
        self.headers = {"Authorization": f"Bearer {self.token}"}

    def test_root_serves_browser_hud_and_original_mesh(self):
        page = self.client.get("/")
        self.assertEqual(page.status_code, 200)
        self.assertIn("faceDetails", page.text)
        self.assertIn("toggleMic", page.text)
        mesh = self.client.get("/holo-avatar.json")
        self.assertEqual(mesh.status_code, 200)
        data = mesh.json()
        self.assertEqual(len(data["verts"]), 810)
        self.assertEqual(len(data["faces"]), 1554)
        self.assertIn("eye_l", data["landmarks"])

    def test_telemetry_requires_auth_and_returns_android_fields(self):
        self.assertEqual(self.client.get("/api/telemetry").status_code, 401)
        response = self.client.get("/api/telemetry", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertTrue({"cpu", "memory", "disk", "gpu", "temperature", "uptime"}
                        .issubset(response.json()))

    def test_encrypted_command_reaches_queue(self):
        nonce = os.urandom(12)
        cipher = AESGCM(_derive_key(self.key)).encrypt(nonce, b"test command", None)
        encoded = base64.b64encode(nonce + cipher).decode()
        response = self.client.post("/api/command", headers=self.headers,
                                    json={"enc": encoded})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.server._command_queue.get_nowait(), "test command")

    def test_interrupt_callback(self):
        calls = []
        self.server.set_interrupt_callback(lambda: calls.append(True))
        response = self.client.post("/api/interrupt", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(calls, [True])

    def test_router_key_is_kept_in_memory(self):
        response = self.client.post("/api/router-key", headers=self.headers,
                                    json={"key": "local-test-key"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.server._mobile_router_api_key, "local-test-key")
        self.assertEqual(response.json()["stored"], "memory-only")

    def test_websocket_command(self):
        with self.client.websocket_connect(f"/ws?token={self.token}") as ws:
            ws.send_json({"type": "command", "text": "websocket test"})
            deadline = time.time() + 1
            while self.server._command_queue.empty() and time.time() < deadline:
                time.sleep(0.01)
            self.assertEqual(self.server._command_queue.get_nowait(), "websocket test")

    def test_router_api_key_is_sent_as_bearer_header(self):
        seen = {}
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass
            def do_GET(self):
                seen["authorization"] = self.headers.get("Authorization")
                body = b'{"ok":true}'
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
        mock = HTTPServer(("127.0.0.1", 0), Handler)
        thread = Thread(target=mock.serve_forever, daemon=True)
        thread.start()
        previous = os.environ.get("JARVIS_ROUTER_API_KEY")
        os.environ["JARVIS_ROUTER_API_KEY"] = "test-only-key"
        try:
            result = _http_json(f"http://127.0.0.1:{mock.server_port}/models", timeout=3)
            self.assertTrue(result["ok"])
            self.assertEqual(seen["authorization"], "Bearer test-only-key")
        finally:
            if previous is None:
                os.environ.pop("JARVIS_ROUTER_API_KEY", None)
            else:
                os.environ["JARVIS_ROUTER_API_KEY"] = previous
            mock.shutdown()
            mock.server_close()


if __name__ == "__main__":
    unittest.main()
