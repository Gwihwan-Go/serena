"""Bounded reference readiness and actual Go build-context selection."""

import os
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from serena.symbol import LanguageServerSymbolRetriever
from solidlsp.language_servers.gopls import Gopls
from solidlsp.language_servers.typescript_language_server import TypeScriptLanguageServer
from solidlsp.ls import SolidLanguageServer
from solidlsp.request_budget import request_budget


class ReferenceReadiness(unittest.TestCase):
    def test_typescript_empty_retries_once(self):
        server = object.__new__(TypeScriptLanguageServer)
        server._indexing_complete = threading.Event()
        server._indexing_complete.set()
        for replies, expected, count in [
            ([[], [{"uri": "caller.ts"}]], [{"uri": "caller.ts"}], 2),
            ([[], []], [], 2),
            ([[{"uri": "caller.ts"}]], [{"uri": "caller.ts"}], 1),
        ]:
            with patch.object(SolidLanguageServer, "_send_references_request", side_effect=replies) as send:
                self.assertEqual(server._send_references_request("a.ts", 0, 0), expected)
                self.assertEqual(send.call_count, count)

    def test_typescript_loading_timeout_never_reports_zero(self):
        server = object.__new__(TypeScriptLanguageServer)
        server._indexing_complete = threading.Event()
        with patch.object(SolidLanguageServer, "_send_references_request", return_value=[]) as send:
            with request_budget(0.01), self.assertRaisesRegex(TimeoutError, "still loading"):
                server._send_references_request("a.ts", 0, 0)
            self.assertEqual(send.call_count, 1)

    def test_typescript_loading_completes_before_retry(self):
        server = object.__new__(TypeScriptLanguageServer)
        server._indexing_complete = threading.Event()
        timer = threading.Timer(0.02, server._indexing_complete.set)
        timer.start()
        try:
            with patch.object(SolidLanguageServer, "_send_references_request", side_effect=[[], [{"uri": "caller.ts"}]]):
                self.assertEqual(server._send_references_request("a.ts", 0, 0), [{"uri": "caller.ts"}])
        finally:
            timer.join()

    def test_typescript_errors_are_not_swallowed(self):
        server = object.__new__(TypeScriptLanguageServer)
        with patch.object(SolidLanguageServer, "_send_references_request", side_effect=RuntimeError("broken server")) as send:
            with self.assertRaisesRegex(RuntimeError, "broken server"):
                server._send_references_request("a.ts", 0, 0)
            self.assertEqual(send.call_count, 1)

    def test_go_build_context_failure_is_explicit(self):
        server = object.__new__(Gopls)
        server.repository_root_path = "/tmp"
        server._custom_settings = SimpleNamespace(settings={})
        with patch("subprocess.run", side_effect=FileNotFoundError("go not found")):
            with self.assertRaisesRegex(RuntimeError, "Cannot determine Go build context"):
                server.is_reference_file("a.go")

    def test_go_real_tags_flags_and_environment(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "go.mod").write_text("module example.test/buildtags\n\ngo 1.21\n")
            for filename, constraint in [("default.go", "!alternate"), ("alternate.go", "alternate"), ("os_windows.go", "windows")]:
                (root / filename).write_text(f"//go:build {constraint}\n\npackage example\n")
            server = object.__new__(Gopls)
            server.repository_root_path = directory
            settings = {}
            server._custom_settings = SimpleNamespace(settings={"gopls_settings": settings})
            with patch.dict(os.environ, {"GOWORK": "off", "GOFLAGS": "", "GOOS": "linux"}):
                self.assertTrue(server.is_reference_file("default.go"))
                self.assertFalse(server.is_reference_file("alternate.go"))
                self.assertFalse(server.is_reference_file("os_windows.go"))
                settings["buildFlags"] = ["-tags=alternate"]
                self.assertFalse(server.is_reference_file("default.go"))
                self.assertTrue(server.is_reference_file("alternate.go"))
                settings["env"] = {"GOOS": "windows"}
                self.assertTrue(server.is_reference_file("os_windows.go"))

    def test_excluded_candidates_are_skipped_and_explicit_error(self):
        active = SimpleNamespace(location=SimpleNamespace(relative_path="active.go", has_position_in_file=lambda: True))
        excluded = SimpleNamespace(location=SimpleNamespace(relative_path="excluded.go", has_position_in_file=lambda: True))
        server = SimpleNamespace(is_reference_file=lambda p: p == "active.go")
        retriever = SimpleNamespace(
            find=lambda *a, **kw: [excluded, active],
            get_language_server=lambda p: server,
            _symbol_identity_key=lambda s: s.location.relative_path,
        )
        self.assertEqual(LanguageServerSymbolRetriever.find_reference_targets(retriever, "Labels/Get"), [active])
        retriever.find = lambda *a, **kw: [excluded]
        with self.assertRaisesRegex(ValueError, "excluded.*current build"):
            LanguageServerSymbolRetriever.find_reference_targets(retriever, "Labels/Get", relative_file_path="excluded.go")


if __name__ == "__main__":
    unittest.main()
