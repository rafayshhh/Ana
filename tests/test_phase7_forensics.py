"""Phase 7 tests: read-only digital forensics, PE analysis, sweeps, reports, and VT hash-only lookup."""

from __future__ import annotations

import hashlib
import json
import struct
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from ana.actions.base import ActionContext
from ana.actions.forensics import (
    HashLookupPlan,
    analyze_pe,
    execute_hash_lookup,
    folder_sweep,
    run,
    save_forensic_report,
)
from ana.core.config import Config
from ana.core.parser import parse


class Phase7ForensicsTests(unittest.TestCase):
    def test_forensic_parser_routes_new_subcommands(self) -> None:
        for phrase in ("persistence check", "process audit", "forensic timeline", "event log summary", "folder sweep"):
            cmd = parse(phrase)
            self.assertIsNotNone(cmd, phrase)
            self.assertEqual(cmd.action, "forensic_inspect")

    def test_pe_analysis_and_report_integrity_hash(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pe_path = root / "sample.exe"
            # Minimal valid MZ + PE\0\0 header + 1 section ".text"
            buf = bytearray(512)
            buf[0:2] = b"MZ"
            struct.pack_into("<I", buf, 0x3C, 0x80)
            buf[0x80:0x84] = b"PE\x00\x00"
            struct.pack_into("<HHIIIHH", buf, 0x84, 0x8664, 1, 1700000000, 0, 0, 0, 0)
            sec_off = 0x84 + 20
            buf[sec_off : sec_off + 5] = b".text"
            struct.pack_into("<II", buf, sec_off + 16, 32, 0x100)
            buf[0x100:0x120] = b"VirtualAllocEx kernel32.dll\x00\x00\x00\x00\x00"
            pe_path.write_bytes(bytes(buf))

            with mock.patch("ana.actions.forensics._run_ps", return_value="NotSigned"):
                pe_info = analyze_pe(pe_path)
            self.assertEqual(pe_info["signature_status"], "NotSigned")
            self.assertIn("VirtualAllocEx", pe_info["suspicious_api_hints"])
            self.assertIn("kernel32.dll", pe_info["imported_dll_hints"])

            j_path, h_path, digest = save_forensic_report(pe_info, "pe_test", root)
            self.assertTrue(j_path.is_file())
            self.assertTrue(h_path.is_file())
            saved = json.loads(j_path.read_text(encoding="utf-8"))
            self.assertEqual(saved["mode"], "READ-ONLY")
            self.assertEqual(saved["integrity_sha256"], digest)
            self.assertIn("READ-ONLY", h_path.read_text(encoding="utf-8"))

    def test_folder_sweep_detects_duplicates_hidden_and_extension_spoofing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "Downloads"
            folder.mkdir()
            (folder / ".hidden_note").write_text("secret", encoding="utf-8")
            (folder / "a.txt").write_bytes(b"identical-content-123")
            (folder / "b.txt").write_bytes(b"identical-content-123")
            # PNG magic bytes disguised as .txt
            (folder / "fake.txt").write_bytes(b"\x89PNG\r\n\x1a\nfakepngdata")

            with mock.patch("ana.actions.forensics._run_ps", return_value=""):
                sweep = folder_sweep(folder)
            self.assertIn(".hidden_note", sweep["hidden_files"])
            self.assertEqual(len(sweep["duplicates"]), 1)
            self.assertEqual(len(sweep["extension_spoofing"]), 1)
            self.assertEqual(sweep["extension_spoofing"][0]["file"], "fake.txt")

    def test_virustotal_hash_lookup_asks_confirmation_and_sends_only_hash(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dl = root / "Downloads"
            dl.mkdir()
            sample = dl / "test.bin"
            sample.write_bytes(b"hello-vt")
            expected_sha = hashlib.sha256(b"hello-vt").hexdigest()

            ctx = ActionContext(Config(root=root, search_dirs=(str(dl),)))
            res = run("virustotal test.bin", ctx)
            self.assertTrue(res.ok)
            self.assertIsInstance(res.plan, HashLookupPlan)
            self.assertEqual(res.plan.sha256, expected_sha)

            fake_http = SimpleNamespace(
                status_code=200,
                json=lambda: {"data": {"attributes": {"last_analysis_stats": {"malicious": 0, "suspicious": 0, "harmless": 60}}}},
            )
            with (
                mock.patch.dict("os.environ", {"VIRUSTOTAL_API_KEY": "vt_test_key"}),
                mock.patch("ana.actions.forensics.requests.get", return_value=fake_http) as get_mock,
            ):
                vt_res = execute_hash_lookup(res.plan)
            self.assertTrue(vt_res.ok)
            self.assertIn("harmless=60", vt_res.message)
            self.assertIn(expected_sha, get_mock.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
