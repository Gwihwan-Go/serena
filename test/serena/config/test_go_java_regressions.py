"""Receiver identity and provisional symbol-cache regression tests; no LS required."""
from contextlib import nullcontext
from types import SimpleNamespace, MethodType
import unittest
import tempfile
from pathlib import Path
from solidlsp.util.cache import load_cache, save_cache
from unittest.mock import Mock

from solidlsp.ls import SolidLanguageServer, DocumentSymbols
from solidlsp.language_servers.gopls import Gopls
from serena.symbol import LanguageServerSymbol, NamePathMatcher


class SymbolRegressions(unittest.TestCase):
    def test_go_receiver_identity(self):
        for receiver, declaration in [
            ("Group", "func (g *Group) handle() {}"),
            ("Other", "func (g Other) handle() {}"),
            ("Generic", "func (g *Generic[T, U]) handle() {}"),
            ("Multi", "func (\n g *Multi\n) handle() {}"),
        ]:
            server = SimpleNamespace(_open_file_context=lambda *a, **k: nullcontext(SimpleNamespace(contents=declaration)))
            symbol = {"name": "handle", "kind": 6, "range": {"start": {"line": 0}}}
            self.assertEqual(Gopls._normalize_symbol_name(server, symbol, "method.go"), "handle")
            self.assertEqual(symbol["receiver_name"], receiver)
            ls_symbol = LanguageServerSymbol(symbol)
            self.assertTrue(NamePathMatcher(receiver + "/handle", False).matches_ls_symbol(ls_symbol))
            self.assertFalse(NamePathMatcher("Wrong/handle", False).matches_ls_symbol(ls_symbol))
            self.assertFalse(NamePathMatcher(receiver + "/Handle", False).matches_ls_symbol(ls_symbol))
            self.assertTrue(NamePathMatcher("handle", False).matches_ls_symbol(ls_symbol))
        symbol = {"name": "(*Group).Handle", "kind": 6}
        self.assertEqual(Gopls._normalize_symbol_name(server, symbol, "unused.go"), "Handle")
        self.assertEqual(symbol["receiver_name"], "Group")

    def test_persistent_old_empty_cache_invalidated(self):
        with tempfile.TemporaryDirectory() as directory:
            path = str(Path(directory) / "cache.pkl")
            save_cache(path, (1, 1), {"Greeter.java": ("same-source", [])})
            self.assertIsNone(load_cache(path, (SolidLanguageServer.RAW_DOCUMENT_SYMBOLS_CACHE_VERSION, 1)))
            save_cache(path, 4, {"Greeter.java": ("same-source", DocumentSymbols([]))})
            self.assertIsNone(load_cache(path, SolidLanguageServer.DOCUMENT_SYMBOL_CACHE_VERSION))

    def test_empty_cache_retry_and_old_entries(self):
        fd = SimpleNamespace(content_hash="same-source", split_lines=lambda: ["class Greeter {}"])
        extent = {"start": {"line": 0, "character": 0}, "end": {"line": 0, "character": 16}}
        real = [{"name": "Greeter", "kind": 5, "range": extent, "selectionRange": extent}]
        sender = Mock(side_effect=[[], real])
        server = SimpleNamespace(
            repository_root_path="/tmp", _open_file_context=lambda *a, **k: nullcontext(fd),
            _raw_document_symbols_cache={"Greeter.java": ("same-source", [])},
            _document_symbols_cache={"Greeter.java": ("same-source", DocumentSymbols([]))},
            server=SimpleNamespace(send=SimpleNamespace(document_symbol=sender)),
            _normalize_symbol_name=lambda symbol, **kw: symbol["name"],
            create_symbol_body=lambda symbol, factory: factory.create_symbol_body(symbol),
        )
        server._request_document_symbols = MethodType(SolidLanguageServer._request_document_symbols, server)
        first = SolidLanguageServer.request_document_symbols(server, "Greeter.java")
        self.assertEqual(first.root_symbols, [])
        self.assertNotIn("Greeter.java", server._raw_document_symbols_cache)
        self.assertNotIn("Greeter.java", server._document_symbols_cache)
        second = SolidLanguageServer.request_document_symbols(server, "Greeter.java")
        self.assertEqual(second.root_symbols[0]["name"], "Greeter")
        self.assertIs(SolidLanguageServer.request_document_symbols(server, "Greeter.java"), second)
        self.assertEqual(sender.call_count, 2)
        self.assertGreater(SolidLanguageServer.RAW_DOCUMENT_SYMBOLS_CACHE_VERSION, 1)
        self.assertGreater(SolidLanguageServer.DOCUMENT_SYMBOL_CACHE_VERSION, 4)


if __name__ == "__main__":
    unittest.main()
