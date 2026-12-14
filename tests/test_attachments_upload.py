"""Tests for ZYRAX Phase 3.2 attachment upload endpoint, validation, storage, and cleanup."""

from __future__ import annotations

import os
import tempfile
import unittest

from fastapi.testclient import TestClient

from zyrax.api.app import create_app
from zyrax.api.dependencies import get_coordinator
from zyrax.core.coordinator import Coordinator
from zyrax.core.session_store import SessionRegistryStore

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
JPEG_BYTES = b"\xff\xd8\xff\xe0" + b"\x00" * 16
WEBP_BYTES = b"RIFF\x10\x00\x00\x00WEBP" + b"\x00" * 16
PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF\n"


class AttachmentUploadTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)

        self.coordinator = Coordinator(cwd=self.tmpdir.name)
        self.coordinator.session_dir = os.path.join(self.tmpdir.name, "pi_sessions")
        self.coordinator.store = SessionRegistryStore(
            path=os.path.join(self.tmpdir.name, "sessions.json")
        )
        self.session_id = "sess-att-test"
        self.coordinator.store.upsert(
            self.session_id,
            title="Attachment Test",
            pi_session_id=self.session_id,
            cwd=self.tmpdir.name,
        )

        self.app = create_app()
        self.app.dependency_overrides[get_coordinator] = lambda: self.coordinator
        self.client = TestClient(self.app)

    def test_valid_png_jpeg_webp_pdf_txt_md_uploads(self) -> None:
        cases = [
            ("photo.png", PNG_BYTES, "image/png", "image/png", "image"),
            ("photo.jpg", JPEG_BYTES, "image/jpeg", "image/jpeg", "image"),
            ("photo.webp", WEBP_BYTES, "image/webp", "image/webp", "image"),
            ("doc.pdf", PDF_BYTES, "application/pdf", "application/pdf", "pdf"),
            ("notes.txt", b"hello world\n", "text/plain", "text/plain", "text"),
            ("readme.md", b"# Title\nbody\n", "text/markdown", "text/markdown", "text"),
        ]
        for fname, content, declared_mime, expected_mime, expected_kind in cases:
            resp = self.client.post(
                "/api/attachments/upload",
                data={"session_id": self.session_id},
                files=[("files", (fname, content, declared_mime))],
            )
            self.assertEqual(resp.status_code, 201, resp.text)
            att = resp.json()["attachments"][0]
            self.assertEqual(att["name"], fname)
            self.assertEqual(att["mimeType"], expected_mime)
            self.assertEqual(att["kind"], expected_kind)
            self.assertEqual(att["size"], len(content))
            self.assertEqual(att["session_id"], self.session_id)
            self.assertNotIn("path", att)

    def test_reject_unsupported_binary_file(self) -> None:
        resp = self.client.post(
            "/api/attachments/upload",
            data={"session_id": self.session_id},
            files=[("files", ("evil.bin", b"\x00\x01\x02\x03\xff\xfe", "application/octet-stream"))],
        )
        self.assertEqual(resp.status_code, 415)

    def test_reject_mime_magic_mismatch(self) -> None:
        resp = self.client.post(
            "/api/attachments/upload",
            data={"session_id": self.session_id},
            files=[("files", ("fake.png", b"not actually a png", "image/png"))],
        )
        self.assertEqual(resp.status_code, 400)

    def test_reject_oversized_file(self) -> None:
        oversized = b"a" * (10 * 1024 * 1024 + 1)
        resp = self.client.post(
            "/api/attachments/upload",
            data={"session_id": self.session_id},
            files=[("files", ("big.txt", oversized, "text/plain"))],
        )
        self.assertEqual(resp.status_code, 413)

    def test_reject_path_traversal_filename(self) -> None:
        resp = self.client.post(
            "/api/attachments/upload",
            data={"session_id": self.session_id},
            files=[("files", ("../../etc/passwd.txt", b"hi", "text/plain"))],
        )
        self.assertEqual(resp.status_code, 400)

    def test_reject_unknown_session(self) -> None:
        resp = self.client.post(
            "/api/attachments/upload",
            data={"session_id": "nonexistent-session"},
            files=[("files", ("notes.txt", b"hi", "text/plain"))],
        )
        self.assertEqual(resp.status_code, 404)

    def test_multiple_file_upload_and_partial_failure_cleanup(self) -> None:
        resp = self.client.post(
            "/api/attachments/upload",
            data={"session_id": self.session_id},
            files=[
                ("files", ("a.png", PNG_BYTES, "image/png")),
                ("files", ("b.txt", b"hello", "text/plain")),
            ],
        )
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(len(resp.json()["attachments"]), 2)

        upload_dir = os.path.join(self.tmpdir.name, "uploads", self.session_id)
        before_count = len(os.listdir(upload_dir))

        # Second request: first file valid, second invalid -> first must be cleaned up
        bad_resp = self.client.post(
            "/api/attachments/upload",
            data={"session_id": self.session_id},
            files=[
                ("files", ("c.txt", b"valid", "text/plain")),
                ("files", ("bad.bin", b"\x00\x01\x02", "application/octet-stream")),
            ],
        )
        self.assertEqual(bad_resp.status_code, 415)
        self.assertEqual(len(os.listdir(upload_dir)), before_count)

    def test_session_close_preserves_files_and_delete_cleans_up(self) -> None:
        resp = self.client.post(
            "/api/attachments/upload",
            data={"session_id": self.session_id},
            files=[("files", ("keep.txt", b"persist me", "text/plain"))],
        )
        self.assertEqual(resp.status_code, 201)
        upload_dir = os.path.join(self.tmpdir.name, "uploads", self.session_id)
        self.assertTrue(os.path.isdir(upload_dir))

        # Closing session must NOT delete uploaded files
        self.coordinator.close_session(self.session_id)
        self.assertTrue(os.path.isdir(upload_dir))

        # Permanent deletion MUST delete uploaded files
        deleted = self.coordinator.delete_session(self.session_id)
        self.assertTrue(deleted)
        self.assertFalse(os.path.exists(upload_dir))

    def test_aggregate_25mb_limit_and_temp_cleanup(self) -> None:
        chunk_9mb = b"a" * (9 * 1024 * 1024)
        resp = self.client.post(
            "/api/attachments/upload",
            data={"session_id": self.session_id},
            files=[
                ("files", ("f1.txt", chunk_9mb, "text/plain")),
                ("files", ("f2.txt", chunk_9mb, "text/plain")),
                ("files", ("f3.txt", chunk_9mb, "text/plain")),
            ],
        )
        self.assertEqual(resp.status_code, 413)
        upload_dir = os.path.join(self.tmpdir.name, "uploads", self.session_id)
        if os.path.isdir(upload_dir):
            self.assertEqual(os.listdir(upload_dir), [])

    def test_reject_extensionless_and_unsupported_utf8_extensions(self) -> None:
        for fname in ("README", "script.exe", "archive.zip"):
            resp = self.client.post(
                "/api/attachments/upload",
                data={"session_id": self.session_id},
                files=[("files", (fname, b"valid utf8 text", "text/plain"))],
            )
            self.assertEqual(resp.status_code, 415, fname)

    def test_reject_extension_content_mismatch_and_octet_stream_binary_bypass(self) -> None:
        # PNG bytes with .pdf extension
        resp1 = self.client.post(
            "/api/attachments/upload",
            data={"session_id": self.session_id},
            files=[("files", ("doc.pdf", PNG_BYTES, "application/pdf"))],
        )
        self.assertEqual(resp1.status_code, 400)

        # PNG bytes with application/octet-stream must NOT bypass binary MIME validation
        resp2 = self.client.post(
            "/api/attachments/upload",
            data={"session_id": self.session_id},
            files=[("files", ("photo.png", PNG_BYTES, "application/octet-stream"))],
        )
        self.assertEqual(resp2.status_code, 400)

        # Legitimate text upload with application/octet-stream IS allowed on allowlisted text ext
        resp3 = self.client.post(
            "/api/attachments/upload",
            data={"session_id": self.session_id},
            files=[("files", ("notes.py", b"print('ok')\n", "application/octet-stream"))],
        )
        self.assertEqual(resp3.status_code, 201)
        self.assertEqual(resp3.json()["attachments"][0]["mimeType"], "text/plain")

    def test_unsafe_session_id_in_delete_session_cannot_escape(self) -> None:
        outside_dir = os.path.join(self.tmpdir.name, "outside_keep")
        os.makedirs(outside_dir, exist_ok=True)
        self.coordinator.delete_session("../outside_keep")
        self.assertTrue(os.path.isdir(outside_dir))

    def test_10mb_limit_enforced_during_chunked_streaming(self) -> None:
        import asyncio
        from fastapi import HTTPException
        from zyrax.api.routers.attachments import CHUNK_SIZE, MAX_FILE_BYTES, upload_attachments

        class _CountingUploadFile:
            filename = "stream_big.txt"
            content_type = "text/plain"

            def __init__(self) -> None:
                self.chunks_read = 0
                self.bytes_read = 0
                # Simulate a 15 MB stream
                self._total = 15 * 1024 * 1024

            async def read(self, size: int = -1) -> bytes:
                if self.bytes_read >= self._total:
                    return b""
                n = min(size if size > 0 else CHUNK_SIZE, self._total - self.bytes_read)
                self.chunks_read += 1
                self.bytes_read += n
                return b"a" * n

        fake_upload = _CountingUploadFile()
        with self.assertRaises(HTTPException) as ctx:
            asyncio.run(
                upload_attachments(
                    session_id=self.session_id,
                    files=[fake_upload],
                    coordinator=self.coordinator,
                )
            )
        self.assertEqual(ctx.exception.status_code, 413)
        # Must stop immediately after crossing 10 MB, well before reading all 15 MB
        self.assertLess(fake_upload.bytes_read, 11 * 1024 * 1024)
        self.assertGreater(fake_upload.bytes_read, MAX_FILE_BYTES)
        upload_dir = os.path.join(self.tmpdir.name, "uploads", self.session_id)
        if os.path.isdir(upload_dir):
            self.assertEqual(os.listdir(upload_dir), [])


if __name__ == "__main__":
    unittest.main()
