"""Tests for ZYRAX Phase 3.3.1 attachment resolution and Pi forwarding."""

from __future__ import annotations

import base64
import os
import tempfile
import unittest
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from zyrax.api.app import create_app
from zyrax.api.dependencies import get_coordinator
from zyrax.core.coordinator import Coordinator
from zyrax.core.session_store import SessionRegistryStore

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
JPEG_BYTES = b"\xff\xd8\xff\xe0" + b"\x00" * 16
WEBP_BYTES = b"RIFF\x10\x00\x00\x00WEBP" + b"\x00" * 16
PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF\n"


class AttachmentForwardingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)

        self.coordinator = Coordinator(cwd=self.tmpdir.name)
        self.coordinator.session_dir = os.path.join(self.tmpdir.name, "pi_sessions")
        self.coordinator.store = SessionRegistryStore(
            path=os.path.join(self.tmpdir.name, "sessions.json")
        )
        self.session_id = "sess-fwd-1"
        self.other_session_id = "sess-fwd-other"
        for sid in (self.session_id, self.other_session_id):
            self.coordinator.store.upsert(
                sid,
                title=sid,
                pi_session_id=sid,
                cwd=self.tmpdir.name,
            )

        self.mock_session = MagicMock()
        self.mock_session.is_executing.return_value = False
        self.mock_session.client.on_event.return_value = lambda: None
        self.mock_session.submit_request.return_value = {"status": "ok"}
        self.coordinator._sessions[self.session_id] = self.mock_session

        self.app = create_app()
        self.app.dependency_overrides[get_coordinator] = lambda: self.coordinator
        self.client = TestClient(self.app)

    def _upload(self, sid: str, fname: str, content: bytes, mime: str) -> str:
        resp = self.client.post(
            "/api/attachments/upload",
            data={"session_id": sid},
            files=[("files", (fname, content, mime))],
        )
        self.assertEqual(resp.status_code, 201, resp.text)
        return resp.json()["attachments"][0]["id"]

    def test_single_and_multiple_images_forwarded_in_order(self) -> None:
        att1 = self._upload(self.session_id, "one.png", PNG_BYTES, "image/png")
        att2 = self._upload(self.session_id, "two.jpg", JPEG_BYTES, "image/jpeg")

        resp = self.client.post(
            "/api/agent/run",
            json={
                "sessionId": self.session_id,
                "prompt": "Describe both images",
                "attachments": [att1, att2],
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.mock_session.submit_request.assert_called_once()
        args = self.mock_session.submit_request.call_args[0]
        self.assertEqual(args[0], "Describe both images")
        images = args[5]
        self.assertEqual(len(images), 2)
        self.assertEqual(
            images[0],
            {
                "type": "image",
                "data": base64.b64encode(PNG_BYTES).decode("ascii"),
                "mimeType": "image/png",
            },
        )
        self.assertEqual(
            images[1],
            {
                "type": "image",
                "data": base64.b64encode(JPEG_BYTES).decode("ascii"),
                "mimeType": "image/jpeg",
            },
        )

    def test_multiple_text_and_markdown_preserve_order_and_boundaries(self) -> None:
        att1 = self._upload(self.session_id, "notes.txt", b"first file", "text/plain")
        att2 = self._upload(self.session_id, "readme.md", b"# second", "text/markdown")

        resp = self.client.post(
            "/api/agent/run",
            json={
                "sessionId": self.session_id,
                "prompt": "Read these",
                "attachments": [att1, att2],
            },
        )
        self.assertEqual(resp.status_code, 200)
        prompt_sent = self.mock_session.submit_request.call_args[0][0]
        self.assertIn("filename=notes.txt", prompt_sent)
        self.assertIn("first file", prompt_sent)
        self.assertIn("filename=readme.md", prompt_sent)
        self.assertIn("# second", prompt_sent)
        self.assertLess(prompt_sent.index("notes.txt"), prompt_sent.index("readme.md"))
        self.assertIsNone(self.mock_session.submit_request.call_args[0][5])

    def test_empty_attachments_behaves_like_ordinary_prompt(self) -> None:
        resp = self.client.post(
            "/api/agent/run",
            json={"sessionId": self.session_id, "prompt": "Hello", "attachments": []},
        )
        self.assertEqual(resp.status_code, 200)
        args = self.mock_session.submit_request.call_args[0]
        self.assertEqual(args[0], "Hello")
        self.assertIsNone(args[5])

    def test_reject_missing_cross_session_duplicate_and_malformed_ids_before_sse(self) -> None:
        other_att = self._upload(self.other_session_id, "other.txt", b"secret", "text/plain")
        valid_att = self._upload(self.session_id, "ok.txt", b"ok", "text/plain")

        for bad_ids, expected_code in [
            (["att-000000000000"], 404),
            ([other_att], 404),
            ([valid_att, valid_att], 400),
            (["../etc/passwd"], 400),
        ]:
            resp = self.client.post(
                "/api/agent/run",
                json={"sessionId": self.session_id, "prompt": "hi", "attachments": bad_ids},
            )
            self.assertEqual(resp.status_code, expected_code, bad_ids)
        self.mock_session.submit_request.assert_not_called()

    def test_reject_externally_deleted_and_corrupted_files(self) -> None:
        att_del = self._upload(self.session_id, "gone.txt", b"bye", "text/plain")
        upload_dir = os.path.join(self.tmpdir.name, "uploads", self.session_id)
        for name in os.listdir(upload_dir):
            if name.startswith(att_del):
                os.remove(os.path.join(upload_dir, name))

        resp1 = self.client.post(
            "/api/agent/run",
            json={"sessionId": self.session_id, "prompt": "hi", "attachments": [att_del]},
        )
        self.assertEqual(resp1.status_code, 404)

        att_corrupt = self._upload(self.session_id, "img.png", PNG_BYTES, "image/png")
        for name in os.listdir(upload_dir):
            if name.startswith(att_corrupt):
                with open(os.path.join(upload_dir, name), "wb") as fh:
                    fh.write(b"corrupted")

        resp2 = self.client.post(
            "/api/agent/run",
            json={"sessionId": self.session_id, "prompt": "hi", "attachments": [att_corrupt]},
        )
        self.assertEqual(resp2.status_code, 400)

    def test_pdf_extraction_and_corrupt_empty_pdf_rejected(self) -> None:
        # Empty PDF (no extractable text) -> 422
        empty_pdf_att = self._upload(self.session_id, "empty.pdf", PDF_BYTES, "application/pdf")
        resp_empty = self.client.post(
            "/api/agent/run",
            json={"sessionId": self.session_id, "prompt": "summarize", "attachments": [empty_pdf_att]},
        )
        self.assertEqual(resp_empty.status_code, 422)
        self.mock_session.submit_request.assert_not_called()

        # Valid PDF with extractable text -> 200 and page boundary included
        from unittest.mock import patch

        class _FakePage:
            def extract_text(self):
                return "Hello from PDF page 1"

        class _FakeReader:
            is_encrypted = False
            pages = [_FakePage()]

        with patch("zyrax.api.routers.attachments.PdfReader", return_value=_FakeReader()):
            resp_ok = self.client.post(
                "/api/agent/run",
                json={"sessionId": self.session_id, "prompt": "summarize", "attachments": [empty_pdf_att]},
            )
        self.assertEqual(resp_ok.status_code, 200)
        prompt_sent = self.mock_session.submit_request.call_args[0][0]
        self.assertIn("--- Page 1 ---", prompt_sent)
        self.assertIn("Hello from PDF page 1", prompt_sent)

    def test_get_attachment_serves_uploaded_file(self) -> None:
        att_id = self._upload(self.session_id, "view.png", PNG_BYTES, "image/png")
        resp = self.client.get(f"/api/attachments/{self.session_id}/{att_id}")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.content, PNG_BYTES)

    def test_aggregate_25mb_limit_enforced_before_reading(self) -> None:
        from unittest.mock import patch

        chunk_9mb = b"a" * (9 * 1024 * 1024)
        a1 = self._upload(self.session_id, "f1.txt", chunk_9mb, "text/plain")
        a2 = self._upload(self.session_id, "f2.txt", chunk_9mb, "text/plain")
        a3 = self._upload(self.session_id, "f3.txt", chunk_9mb, "text/plain")

        with patch("builtins.open") as mock_open:
            resp = self.client.post(
                "/api/agent/run",
                json={"sessionId": self.session_id, "prompt": "read", "attachments": [a1, a2, a3]},
            )
            self.assertEqual(resp.status_code, 413)
            mock_open.assert_not_called()
        self.mock_session.submit_request.assert_not_called()

    def test_exact_25mb_aggregate_accepted(self) -> None:
        a1 = self._upload(self.session_id, "e1.txt", b"a" * (10 * 1024 * 1024), "text/plain")
        a2 = self._upload(self.session_id, "e2.txt", b"b" * (10 * 1024 * 1024), "text/plain")
        a3 = self._upload(self.session_id, "e3.txt", b"c" * (5 * 1024 * 1024), "text/plain")

        resp = self.client.post(
            "/api/agent/run",
            json={"sessionId": self.session_id, "prompt": "ok", "attachments": [a1, a2, a3]},
        )
        self.assertEqual(resp.status_code, 200)
        self.mock_session.submit_request.assert_called_once()


class RealSessionImageForwardingTests(unittest.TestCase):
    def test_session_submit_request_forwards_images_to_client_prompt(self) -> None:
        from zyrax.core.session import Session

        def _run_once(msg: str, imgs=None):
            with tempfile.TemporaryDirectory() as tmpdir:
                session = Session(session_id="sess-real-1", cli_path="node", cwd=tmpdir)
                captured = []

                def fake_prompt(message, images=None, streaming_behavior=None, timeout=30.0):
                    captured.append({"message": message, "images": images})
                    return {"success": False, "error": "stop-after-capture"}

                session.client.prompt = fake_prompt
                session.submit_request(msg, timeout=1.0, images=imgs)
                return captured[0]

        img1 = {"type": "image", "data": "b64_1", "mimeType": "image/png"}
        img2 = {"type": "image", "data": "b64_2", "mimeType": "image/jpeg"}

        self.assertEqual(_run_once("one", [img1])["images"], [img1])
        self.assertEqual(_run_once("two", [img1, img2])["images"], [img1, img2])
        self.assertIsNone(_run_once("none")["images"])


if __name__ == "__main__":
    unittest.main()
