"""Attachment upload router for ZYRAX FastAPI gateway."""

from __future__ import annotations

import base64
import codecs
import io
import os
import re
import tempfile
import uuid
from typing import Any, Dict, List, Optional, Tuple

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from pypdf import PdfReader

from zyrax.api.dependencies import get_coordinator
from zyrax.core.coordinator import Coordinator

router = APIRouter(prefix="/api/attachments", tags=["attachments"])

MAX_FILE_BYTES = 10 * 1024 * 1024  # 10 MB per file
MAX_TOTAL_BYTES = 25 * 1024 * 1024  # 25 MB per request
CHUNK_SIZE = 64 * 1024  # 64 KB
MAX_PDF_PAGES = 100
MAX_PDF_TEXT_BYTES = 2 * 1024 * 1024  # 2 MB extracted text limit

_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
_SAFE_SESSION_RE = re.compile(r"^[A-Za-z0-9._-]+$")
_ATT_ID_RE = re.compile(r"^att-[a-f0-9]{12}$")

_BINARY_EXT_MAP: Dict[str, Tuple[str, str]] = {
    ".png": ("image/png", "image"),
    ".jpg": ("image/jpeg", "image"),
    ".jpeg": ("image/jpeg", "image"),
    ".webp": ("image/webp", "image"),
    ".pdf": ("application/pdf", "pdf"),
}

_TEXT_EXTENSIONS = frozenset(
    {
        ".txt",
        ".md",
        ".markdown",
        ".py",
        ".js",
        ".jsx",
        ".ts",
        ".tsx",
        ".json",
        ".yaml",
        ".yml",
        ".toml",
        ".ini",
        ".cfg",
        ".csv",
        ".xml",
        ".css",
        ".html",
        ".sql",
        ".sh",
        ".bat",
        ".ps1",
        ".c",
        ".cpp",
        ".h",
        ".hpp",
        ".java",
        ".go",
        ".rs",
        ".php",
    }
)


def _uploads_root(coordinator: Coordinator) -> str:
    return os.path.join(os.path.dirname(coordinator.session_dir), "uploads")


def _validate_and_sanitize_filename(raw_name: Optional[str]) -> str:
    if not raw_name or not raw_name.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file must have a filename",
        )
    if ".." in raw_name or "/" in raw_name or "\\" in raw_name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid filename (path traversal not allowed): {raw_name}",
        )
    sanitized = _SAFE_NAME_RE.sub("_", raw_name.strip()).strip("._")
    if not sanitized:
        sanitized = "file"
    return sanitized[:120]


def _detect_magic_mime(header: bytes) -> Optional[Tuple[str, str]]:
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return ("image/png", "image")
    if header.startswith(b"\xff\xd8\xff"):
        return ("image/jpeg", "image")
    if len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WEBP":
        return ("image/webp", "image")
    if header.startswith(b"%PDF-"):
        return ("application/pdf", "pdf")
    return None


def _validate_consistency(
    filename: str,
    header: bytes,
    is_valid_utf8: bool,
    has_null_byte: bool,
    declared_mime: Optional[str],
) -> Tuple[str, str]:
    ext = os.path.splitext(filename)[1].lower()
    if not ext:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Extensionless files are not supported: {filename}",
        )

    norm_declared = ""
    if declared_mime:
        norm_declared = declared_mime.split(";")[0].strip().lower()
        if norm_declared == "image/jpg":
            norm_declared = "image/jpeg"

    if ext in _BINARY_EXT_MAP:
        expected_mime, expected_kind = _BINARY_EXT_MAP[ext]
        detected = _detect_magic_mime(header)
        if not detected or detected[0] != expected_mime:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"File content does not match extension '{ext}' for {filename}",
            )
        if norm_declared and norm_declared != expected_mime:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"MIME type mismatch for {filename}: declared {norm_declared}, expected {expected_mime}",
            )
        return expected_mime, expected_kind

    if ext in _TEXT_EXTENSIONS:
        if has_null_byte or not is_valid_utf8 or _detect_magic_mime(header) is not None:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail=f"File content is not valid UTF-8 text for {filename}",
            )
        canonical_mime = "text/markdown" if ext in {".md", ".markdown"} else "text/plain"
        if norm_declared and not (
            norm_declared.startswith("text/")
            or norm_declared
            in {
                "application/json",
                "application/javascript",
                "application/xml",
                "application/octet-stream",
            }
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"MIME type mismatch for {filename}: declared {norm_declared}, expected text",
            )
        return canonical_mime, "text"

    raise HTTPException(
        status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        detail=f"Unsupported file extension '{ext}': {filename}",
    )


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_attachments(
    session_id: str = Form(...),
    files: List[UploadFile] = File(...),
    coordinator: Coordinator = Depends(get_coordinator),
) -> Dict[str, Any]:
    """Validate and store uploaded attachments for an existing ZYRAX session."""
    if not session_id or not _SAFE_SESSION_RE.match(session_id) or ".." in session_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid session_id",
        )

    session_exists = (
        coordinator.get_session(session_id) is not None
        or coordinator.store.get(session_id) is not None
    )
    if not session_exists:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session '{session_id}' not found",
        )

    if not files:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No files provided",
        )

    session_upload_dir = os.path.join(_uploads_root(coordinator), session_id)
    os.makedirs(session_upload_dir, exist_ok=True)

    written_paths: List[str] = []
    temp_paths: List[str] = []
    results: List[Dict[str, Any]] = []
    total_bytes = 0

    try:
        for upload in files:
            safe_name = _validate_and_sanitize_filename(upload.filename)
            ext = os.path.splitext(safe_name)[1].lower()
            if not ext or (ext not in _BINARY_EXT_MAP and ext not in _TEXT_EXTENSIONS):
                raise HTTPException(
                    status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                    detail=f"Unsupported file extension: {safe_name}",
                )

            fd, tmp_path = tempfile.mkstemp(prefix=".tmp_", dir=session_upload_dir)
            temp_paths.append(tmp_path)

            file_size = 0
            header = bytearray()
            has_null_byte = False
            utf8_decoder = codecs.getincrementaldecoder("utf-8")()
            is_valid_utf8 = True

            with os.fdopen(fd, "wb") as tmp_fh:
                while True:
                    chunk = await upload.read(CHUNK_SIZE)
                    if not chunk:
                        break
                    file_size += len(chunk)
                    if file_size > MAX_FILE_BYTES:
                        raise HTTPException(
                            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                            detail=f"File '{safe_name}' exceeds 10 MB limit",
                        )
                    total_bytes += len(chunk)
                    if total_bytes > MAX_TOTAL_BYTES:
                        raise HTTPException(
                            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                            detail="Total upload size exceeds 25 MB limit",
                        )
                    if len(header) < 16:
                        header.extend(chunk[: 16 - len(header)])
                    if b"\x00" in chunk:
                        has_null_byte = True
                    if is_valid_utf8 and ext in _TEXT_EXTENSIONS:
                        try:
                            utf8_decoder.decode(chunk, final=False)
                        except UnicodeDecodeError:
                            is_valid_utf8 = False
                    tmp_fh.write(chunk)

                if is_valid_utf8 and ext in _TEXT_EXTENSIONS:
                    try:
                        utf8_decoder.decode(b"", final=True)
                    except UnicodeDecodeError:
                        is_valid_utf8 = False

            if file_size == 0:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Empty file is not allowed: {safe_name}",
                )

            mime_type, kind = _validate_consistency(
                safe_name,
                bytes(header),
                is_valid_utf8,
                has_null_byte,
                upload.content_type,
            )

            att_id = f"att-{uuid.uuid4().hex[:12]}"
            dest_path = os.path.join(session_upload_dir, f"{att_id}_{safe_name}")
            os.link(tmp_path, dest_path)
            os.remove(tmp_path)
            temp_paths.remove(tmp_path)
            written_paths.append(dest_path)

            results.append(
                {
                    "id": att_id,
                    "name": safe_name,
                    "mimeType": mime_type,
                    "size": file_size,
                    "kind": kind,
                    "session_id": session_id,
                }
            )
    except Exception:
        for path in temp_paths + written_paths:
            try:
                if os.path.exists(path):
                    os.remove(path)
            except OSError:
                pass
        raise

    return {"attachments": results}


def resolve_session_attachments(
    coordinator: Coordinator,
    session_id: str,
    attachment_ids: List[str],
) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Resolve, revalidate, and process uploaded attachments for a session.

    Returns (images, text_blocks) in submitted order.
    """
    if not attachment_ids:
        return [], []

    if not session_id or not _SAFE_SESSION_RE.match(session_id) or ".." in session_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid session_id",
        )

    seen: set[str] = set()
    for att_id in attachment_ids:
        if not isinstance(att_id, str) or not _ATT_ID_RE.match(att_id):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Malformed attachment ID: {att_id!r}",
            )
        if att_id in seen:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Duplicate attachment ID: {att_id}",
            )
        seen.add(att_id)

    uploads_root = os.path.abspath(_uploads_root(coordinator))
    session_upload_dir = os.path.abspath(os.path.join(uploads_root, session_id))
    if (
        os.path.commonpath([uploads_root, session_upload_dir]) != uploads_root
        or session_upload_dir == uploads_root
        or not os.path.isdir(session_upload_dir)
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Attachment not found for session '{session_id}'",
        )

    entries = os.listdir(session_upload_dir)
    resolved_files: List[Tuple[str, str, str]] = []
    total_bytes = 0

    for att_id in attachment_ids:
        prefix = f"{att_id}_"
        matches = [name for name in entries if name.startswith(prefix)]
        if len(matches) != 1:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Attachment '{att_id}' not found in session '{session_id}'",
            )

        stored_name = matches[0]
        original_name = stored_name[len(prefix) :]
        file_path = os.path.abspath(os.path.join(session_upload_dir, stored_name))
        if (
            os.path.commonpath([session_upload_dir, file_path]) != session_upload_dir
            or not os.path.isfile(file_path)
        ):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Attachment '{att_id}' is missing or invalid",
            )

        size = os.path.getsize(file_path)
        if size == 0 or size > MAX_FILE_BYTES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Attachment '{att_id}' has invalid size",
            )
        total_bytes += size
        if total_bytes > MAX_TOTAL_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail="Total attachment size exceeds 25 MB limit",
            )
        resolved_files.append((att_id, original_name, file_path))

    images: List[Dict[str, Any]] = []
    text_blocks: List[str] = []

    for att_id, original_name, file_path in resolved_files:
        with open(file_path, "rb") as fh:
            data = fh.read()

        ext = os.path.splitext(original_name)[1].lower()
        if ext in _BINARY_EXT_MAP:
            expected_mime, kind = _BINARY_EXT_MAP[ext]
            detected = _detect_magic_mime(data[:16])
            if not detected or detected[0] != expected_mime:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Attachment '{att_id}' content does not match extension '{ext}'",
                )
            if kind == "pdf":
                pdf_text = _extract_pdf_text(data, original_name)
                boundary = f"ATT_{att_id}"
                text_blocks.append(
                    f"<<<{boundary} filename={original_name}>>>\n{pdf_text}\n<<<END_{boundary}>>>"
                )
            else:
                images.append(
                    {
                        "type": "image",
                        "data": base64.b64encode(data).decode("ascii"),
                        "mimeType": expected_mime,
                    }
                )
        elif ext in _TEXT_EXTENSIONS:
            if b"\x00" in data or _detect_magic_mime(data[:16]) is not None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Attachment '{att_id}' is not valid UTF-8 text",
                )
            try:
                text_content = data.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Attachment '{att_id}' is not valid UTF-8 text",
                ) from exc
            boundary = f"ATT_{att_id}"
            text_blocks.append(
                f"<<<{boundary} filename={original_name}>>>\n{text_content}\n<<<END_{boundary}>>>"
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail=f"Unsupported attachment extension '{ext}'",
            )

    return images, text_blocks


def _extract_pdf_text(data: bytes, filename: str) -> str:
    """Extract bounded UTF-8 text from a PDF, preserving page boundaries."""
    try:
        reader = PdfReader(io.BytesIO(data))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Corrupted or unreadable PDF '{filename}'",
        ) from exc

    if reader.is_encrypted:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Encrypted PDF '{filename}' cannot be extracted",
        )

    num_pages = len(reader.pages)
    if num_pages > MAX_PDF_PAGES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"PDF '{filename}' exceeds maximum page limit ({MAX_PDF_PAGES})",
        )

    pages_out: List[str] = []
    total_text_bytes = 0
    for idx, page in enumerate(reader.pages, start=1):
        try:
            page_text = (page.extract_text() or "").strip()
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Failed to extract text from PDF '{filename}' on page {idx}",
            ) from exc
        if page_text:
            block = f"--- Page {idx} ---\n{page_text}"
            total_text_bytes += len(block.encode("utf-8"))
            if total_text_bytes > MAX_PDF_TEXT_BYTES:
                raise HTTPException(
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    detail=f"Extracted text from PDF '{filename}' exceeds 2 MB limit",
                )
            pages_out.append(block)

    if not pages_out:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"PDF '{filename}' contains no extractable text",
        )
    return "\n\n".join(pages_out)


@router.get("/{session_id}/{attachment_id}")
async def get_attachment(
    session_id: str,
    attachment_id: str,
    coordinator: Coordinator = Depends(get_coordinator),
):
    """Serve a previously uploaded attachment for an existing session."""
    if not session_id or not _SAFE_SESSION_RE.match(session_id) or ".." in session_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid session_id")
    if not _ATT_ID_RE.match(attachment_id):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid attachment_id")

    uploads_root = os.path.abspath(_uploads_root(coordinator))
    session_upload_dir = os.path.abspath(os.path.join(uploads_root, session_id))
    if (
        os.path.commonpath([uploads_root, session_upload_dir]) != uploads_root
        or not os.path.isdir(session_upload_dir)
    ):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attachment not found")

    prefix = f"{attachment_id}_"
    matches = [name for name in os.listdir(session_upload_dir) if name.startswith(prefix)]
    if len(matches) != 1:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attachment not found")

    file_path = os.path.abspath(os.path.join(session_upload_dir, matches[0]))
    if os.path.commonpath([session_upload_dir, file_path]) != session_upload_dir or not os.path.isfile(file_path):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attachment not found")

    return FileResponse(file_path, filename=matches[0][len(prefix) :])
