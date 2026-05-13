import base64
import json
import os
import shutil
import subprocess
import threading
import time
from io import BytesIO

import requests


class OpenCodeClient:
    def __init__(self, host="127.0.0.1", port=4096, autostart=True):
        self.host = host
        self.port = port
        self.base_url = f"http://{host}:{port}"
        self.autostart = autostart
        self._process = None
        self._session_id = None
        self._lock = threading.Lock()

    def _health_url(self):
        return f"{self.base_url}/global/health"

    def _request(self, method, path, body=None, timeout=60):
        url = f"{self.base_url}{path}"
        if method == "GET":
            response = requests.get(url, timeout=timeout)
        elif method == "POST":
            response = requests.post(url, json=body or {}, timeout=timeout)
        else:
            raise ValueError(f"Unsupported method: {method}")

        response.raise_for_status()
        data = response.json()
        if isinstance(data, dict) and "data" in data:
            return data["data"]
        return data

    def _is_healthy(self):
        try:
            data = self._request("GET", "/global/health", timeout=2)
            return isinstance(data, dict) and data.get("healthy") is True
        except Exception:
            return False

    def _find_opencode_executable(self):
        candidates = ["opencode", "opencode.cmd", "opencode.exe"]
        for candidate in candidates:
            path = shutil.which(candidate)
            if path:
                return path
        return None

    def _start_server(self):
        executable = self._find_opencode_executable()
        if not executable:
            raise RuntimeError(
                "OpenCode CLI not found. Install it and ensure `opencode` is in PATH."
            )

        command = [
            executable,
            "serve",
            "--hostname",
            self.host,
            "--port",
            str(self.port),
        ]

        stdout_target = subprocess.DEVNULL
        stderr_target = subprocess.DEVNULL

        if os.getenv("OPENCODE_DEBUG") == "1":
            stdout_target = None
            stderr_target = None

        self._process = subprocess.Popen(
            command,
            stdout=stdout_target,
            stderr=stderr_target,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )

    def ensure_server(self, startup_timeout=10):
        with self._lock:
            if self._is_healthy():
                return True

            if not self.autostart:
                return False

            if self._process is None or self._process.poll() is not None:
                self._start_server()

            deadline = time.time() + startup_timeout
            while time.time() < deadline:
                if self._is_healthy():
                    return True
                if self._process is not None and self._process.poll() is not None:
                    break
                time.sleep(0.25)

            return self._is_healthy()

    def ensure_session(self):
        with self._lock:
            if self._session_id:
                return self._session_id

            session = self._request(
                "POST",
                "/session",
                body={"title": "Stealth Automation Session"},
                timeout=20,
            )
            session_id = None
            if isinstance(session, dict):
                session_id = session.get("id")

            if not session_id:
                raise RuntimeError("Failed to create OpenCode session")

            self._session_id = session_id
            return self._session_id

    @staticmethod
    def _image_to_data_url(image):
        buffer = BytesIO()
        image.save(buffer, format="PNG")
        encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
        return f"data:image/png;base64,{encoded}"

    @staticmethod
    def _collect_parts(obj):
        if isinstance(obj, dict):
            parts = obj.get("parts")
            if isinstance(parts, list):
                return parts

            for value in obj.values():
                nested = OpenCodeClient._collect_parts(value)
                if nested:
                    return nested

        if isinstance(obj, list):
            for value in obj:
                nested = OpenCodeClient._collect_parts(value)
                if nested:
                    return nested

        return []

    @staticmethod
    def _extract_text(response_data):
        parts = OpenCodeClient._collect_parts(response_data)
        text_chunks = []

        for part in parts:
            if not isinstance(part, dict):
                continue
            if part.get("type") == "text" and isinstance(part.get("text"), str):
                text_chunks.append(part["text"])

        if text_chunks:
            return "\n".join(text_chunks).strip()

        if isinstance(response_data, dict):
            for key in ("text", "content", "message"):
                value = response_data.get(key)
                if isinstance(value, str) and value.strip():
                    return value.strip()

        return ""

    def prompt_with_images(
        self, prompt, pil_images, provider_id, model_id, timeout=120
    ):
        if not self.ensure_server():
            raise RuntimeError(
                "OpenCode server is not running and auto-start failed. "
                "Run `opencode serve --hostname 127.0.0.1 --port 4096`."
            )

        session_id = self.ensure_session()

        parts = [{"type": "text", "text": prompt}]
        for image in pil_images:
            parts.append(
                {
                    "type": "file",
                    "mime": "image/png",
                    "url": self._image_to_data_url(image),
                    "filename": "capture.png",
                }
            )

        body = {
            "model": {"providerID": provider_id, "modelID": model_id},
            "parts": parts,
        }

        response_data = self._request(
            "POST",
            f"/session/{session_id}/message",
            body=body,
            timeout=timeout,
        )

        text = self._extract_text(response_data)
        if text:
            return text

        if isinstance(response_data, (dict, list)):
            return json.dumps(response_data)
        return str(response_data)

    def prompt_text(self, prompt, provider_id, model_id, timeout=120):
        """Send text-only prompt to OpenCode (no images)."""
        if not self.ensure_server():
            raise RuntimeError(
                "OpenCode server is not running and auto-start failed. "
                "Run `opencode serve --hostname 127.0.0.1 --port 4096`."
            )

        session_id = self.ensure_session()

        parts = [{"type": "text", "text": prompt}]

        body = {
            "model": {"providerID": provider_id, "modelID": model_id},
            "parts": parts,
        }

        response_data = self._request(
            "POST",
            f"/session/{session_id}/message",
            body=body,
            timeout=timeout,
        )

        text = self._extract_text(response_data)
        if text:
            return text

        if isinstance(response_data, (dict, list)):
            return json.dumps(response_data)
        return str(response_data)
