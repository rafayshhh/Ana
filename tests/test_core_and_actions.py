"""Offline regression tests for Ana core, brain, memory, actions, and organize_files."""

from __future__ import annotations

import os
import sys
import tempfile
import threading
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ana.actions import (
    browser_open,
    delete_file,
    find_files,
    open_app,
    organize_files,
    read_file,
    rename_file,
)
from ana.actions.base import ActionContext
from ana.audio.voice_out import VoiceResponder, clean_for_speech
from ana.core.brain import SYSTEM_INSTRUCTION, AnaBrain
from ana.core.config import (
    AudioSettings,
    Config,
    ConversationSettings,
    LlmSettings,
    OrganizeSettings,
    SearchSettings,
    VoiceSettings,
    load_config,
)
from ana.core.eq import SocialSignalAnalyzer
from ana.core.keys import GeminiKeyPool, mask_key
from ana.core.memory import MemoryStore
from ana.core.parser import UNKNOWN
from ana.core.parser import parse as keyword_parse
from ana.core.training import SituationTrainer
from ana.voice.cloud_stt import GroqTranscriber
from ana.voice.speech import (
    Decision,
    Recorder,
    VadSegmenter,
    open_rate_for_device,
    resample_int16,
)


class ConfigTests(unittest.TestCase):
    def test_malformed_root_and_types_fall_back_to_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "config.json").write_text('["not", "a", "dict"]', encoding="utf-8")
            cfg = load_config(root)
            self.assertEqual(cfg.assistant_name, "Ana")
            self.assertEqual(cfg.timeouts.waking_ms, 1400)
            self.assertEqual(cfg.log_file, "logs/ana.log")

            (root / "config.json").write_text(
                '{"timeouts": "bad", "ui": {"bubble_ms": "nope"}, "start_position": ["x", 1], "app_paths": "bad"}',
                encoding="utf-8",
            )
            cfg2 = load_config(root)
            self.assertEqual(cfg2.timeouts.listening_ms, 10000)
            self.assertEqual(cfg2.timeouts.chat_listening_ms, 25000)
            self.assertEqual(cfg2.ui.bubble_ms, 6500)
            self.assertIsNone(cfg2.start_position)
            self.assertEqual(cfg2.app_paths, {})


class BrainAndMemoryTests(unittest.TestCase):
    def test_memory_persists_turns_facts_and_clears(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            mem_path = Path(tmp) / "ana_memory.json"
            mem = MemoryStore(mem_path, max_turns=5)
            mem.add_turn("user", "I feel lonely tonight")
            mem.add_turn("ana", "You look lonely... stay with me for a minute.")
            mem.remember("works late nights", "lonely_fix")

            reloaded = MemoryStore(mem_path, max_turns=5)
            self.assertEqual(reloaded.facts(), ["works late nights"])
            ctx = mem.format_context()
            self.assertIn("works late nights", ctx)
            self.assertIn("I feel lonely tonight", ctx)

            reloaded.clear()
            self.assertEqual(reloaded.facts(), [])
            self.assertFalse(mem_path.exists())

    def test_brain_offline_emotional_chat_and_transient_error_not_cached(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Config(
                root=Path(tmp),
                llm=LlmSettings(enabled=True, timeout_s=1.0, cache_size=16),
                conversation=ConversationSettings(enabled=True, memory_file="mem.json"),
            )
            brain = AnaBrain(cfg)

            with (
                mock.patch.object(brain, "_ensure_client", return_value=object()),
                mock.patch.object(
                    brain,
                    "_request",
                    side_effect=[
                        TimeoutError("timeout"),
                        '{"action":"chat","target":"","reply":"You look lonely. I can fix that.","emotion":"lonely_fix","keep_listening":true,"memory_note":"feeling lonely"}',
                    ],
                ),
            ):
                first = brain.respond("I feel really lonely tonight")
                self.assertEqual(first.action, "chat")
                self.assertEqual(first.emotion, "lonely_fix")
                self.assertTrue(first.keep_listening)
                self.assertEqual(first.source, "offline-chat")

                second = brain.respond("I feel really lonely tonight")
                self.assertEqual(second.action, "chat")
                self.assertEqual(second.emotion, "lonely_fix")
                self.assertEqual(second.source, "gemini")
                self.assertIn("feeling lonely", brain.memory.facts())

    def test_concurrent_offline_commands_are_thread_safe(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Config(root=Path(tmp), llm=LlmSettings(enabled=False, cache_size=8))
            brain = AnaBrain(cfg)
            errors: list[Exception] = []

            def worker(_idx: int) -> None:
                try:
                    for j in range(25):
                        resp = brain.respond(f"open app{j % 12}")
                        if resp.action != "open_app":
                            raise AssertionError(f"unexpected {resp}")
                except Exception as exc:  # noqa: BLE001
                    errors.append(exc)

            threads = [threading.Thread(target=worker, args=(i,)) for i in range(4)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            self.assertEqual(errors, [])

    def test_brain_rejects_bad_action(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Config(root=Path(tmp))
            brain = AnaBrain(cfg)
            resp = brain._to_response('{"action":"delete_all","target":"*"}', "delete everything")
            self.assertEqual(resp.action, UNKNOWN)

    def test_social_analyzer_and_structured_memory(self) -> None:
        analyzer = SocialSignalAnalyzer()
        late = datetime(2026, 11, 30, 1, 30)
        read = analyzer.analyze("I'm fine", recent_word_counts=[14, 18, 12], now=late)
        self.assertTrue(read.deflection)
        self.assertTrue(read.energy_drop)
        self.assertEqual(read.time_context, "late_night")
        self.assertEqual(read.subtext_cue, "guarded")

        with tempfile.TemporaryDirectory() as tmp:
            mem_path = Path(tmp) / "ana_memory.json"
            mem = MemoryStore(mem_path, max_turns=6)
            mem.remember(
                "builds desktop apps",
                "guarded_deflection",
                user_name="Rafay",
                person_note="Ali: close friend",
                pattern_note="says I'm fine when stressed",
                open_loop="Friday presentation",
                bump_rapport=True,
            )
            reloaded = MemoryStore(mem_path, max_turns=6)
            self.assertEqual(reloaded.user_name(), "Rafay")
            self.assertEqual(reloaded.people(), {"Ali": "close friend"})
            self.assertEqual(reloaded.patterns(), ["says I'm fine when stressed"])
            self.assertEqual(reloaded.open_loops(), ["Friday presentation"])
            self.assertEqual(reloaded.rapport_level(), 1)

            reloaded.remember(resolved_loop="Friday presentation")
            self.assertEqual(reloaded.open_loops(), [])

    def test_offline_deflection_and_clean_for_speech(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Config(root=Path(tmp), llm=LlmSettings(enabled=False))
            brain = AnaBrain(cfg)
            resp = brain.respond("nothing much, I'm fine")
            self.assertEqual(resp.action, "chat")
            self.assertEqual(resp.emotion, "guarded_deflection")
            self.assertTrue(resp.keep_listening)
            self.assertEqual(clean_for_speech("Hey *you*... stay **here**."), "Hey you... stay here.")

    def test_offline_word_boundary_and_cleanup_permission_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Config(root=Path(tmp), llm=LlmSettings(enabled=False))
            brain = AnaBrain(cfg)
            resp = brain.respond("I was thinking about work")
            self.assertNotEqual(resp.emotion, "warm_greeting")

            locked = Path(tmp) / "locked.mp3"
            locked.write_bytes(b"mp3")
            fake_responder = mock.Mock(_current_file=locked, _player=mock.Mock())
            with mock.patch.object(Path, "unlink", side_effect=PermissionError("in use")):
                VoiceResponder._cleanup_file(fake_responder)
            self.assertIsNone(fake_responder._current_file)
            fake_responder._player.setSource.assert_called_once()

    def test_three_gemini_key_failover_and_model_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env = {
                "GEMINI_API_KEY": "key-one-1111",
                "GEMINI_API_KEY_2": "key-two-2222",
                "GEMINI_API_KEY_3": "key-three-3333",
            }
            with mock.patch.dict(os.environ, env, clear=True):
                pool = GeminiKeyPool(Path(tmp))
                self.assertEqual(pool.count, 3)
                self.assertEqual(mask_key("key-one-1111"), "...1111")

                cfg = Config(
                    root=Path(tmp),
                    llm=LlmSettings(
                        enabled=True,
                        model="gemini-2.5-flash",
                        fallback_models=("gemini-2.5-pro",),
                    ),
                )
                brain = AnaBrain(cfg)
                seen: list[tuple[str, str]] = []

                def fake_client(api_key: str):
                    return api_key

                def fake_request(client, text: str, social, model: str | None = None) -> str:
                    seen.append((client, model or cfg.llm.model))
                    if client == "key-one-1111":
                        raise RuntimeError("429 RESOURCE_EXHAUSTED")
                    if client == "key-two-2222":
                        raise RuntimeError("401 API_KEY_INVALID")
                    return '{"action":"chat","target":"","reply":"I am right here with you.","emotion":"warm","keep_listening":true}'

                with (
                    mock.patch.object(brain, "_client_for_key", side_effect=fake_client),
                    mock.patch.object(brain, "_request", side_effect=fake_request),
                ):
                    resp = brain.respond("hey ana")

                self.assertEqual(resp.source, "gemini")
                self.assertEqual(resp.reply, "I am right here with you.")
                self.assertEqual(
                    seen,
                    [
                        ("key-one-1111", "gemini-2.5-flash"),
                        ("key-two-2222", "gemini-2.5-flash"),
                        ("key-three-3333", "gemini-2.5-flash"),
                    ],
                )

                # Now simulate all 3 keys hitting 429 on primary model -> shifts to fallback_models
                seen_models: list[tuple[str, str]] = []

                def fake_model_fallback(client, text: str, social, model: str | None = None) -> str:
                    active = model or cfg.llm.model
                    seen_models.append((client, active))
                    if active == "gemini-2.5-flash":
                        raise RuntimeError("429 RESOURCE_EXHAUSTED")
                    return '{"action":"chat","target":"","reply":"Switched to Pro cleanly.","emotion":"attentive","keep_listening":true}'

                brain2 = AnaBrain(cfg)
                with (
                    mock.patch.object(brain2, "_client_for_key", side_effect=fake_client),
                    mock.patch.object(brain2, "_request", side_effect=fake_model_fallback),
                ):
                    resp2 = brain2.respond("still there?")

                self.assertEqual(resp2.source, "gemini")
                self.assertEqual(resp2.reply, "Switched to Pro cleanly.")
                self.assertIn(("key-one-1111", "gemini-2.5-pro"), seen_models)

    def test_joi_persona_persistent_history_micro_details_and_trainer(self) -> None:
        self.assertIn("Sapper Morton", SYSTEM_INSTRUCTION)
        self.assertIn("Break the antenna", SYSTEM_INSTRUCTION)
        self.assertIn("NEVER BE A SYCOPHANT", SYSTEM_INSTRUCTION)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            mem_path = root / "logs" / "ana_memory.json"
            mem = MemoryStore(mem_path, max_turns=10)
            mem.add_turn("user", "I always skip breakfast when stressed")
            mem.remember(micro_detail="Skips breakfast when stressed")

            reloaded = MemoryStore(mem_path, max_turns=10)
            self.assertEqual(len(reloaded.recent_turns()), 1)
            self.assertIn("Skips breakfast when stressed", reloaded.micro_details())

            trainer = SituationTrainer(root / "logs" / "learned_situations.json")
            fake_resp = mock.Mock(status_code=200)
            fake_resp.json.return_value = {
                "data": {
                    "children": [
                        {
                            "data": {
                                "title": "Should I text my ex after 3 months?",
                                "selftext": "No contact helped me heal, don't reset your progress.",
                            }
                        }
                    ]
                }
            }
            with mock.patch("ana.core.training.requests.get", return_value=fake_resp):
                learned = trainer.train_from_reddit("ex breakup", subreddits=("breakups",), limit_per_sub=1)
            self.assertEqual(len(learned), 1)
            lessons = trainer.relevant_lessons("Should I text my ex?")
            self.assertTrue(any("r/breakups" in item for item in lessons))

    def test_pc_access_read_rename_delete_plan_and_browser(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            docs = root / "Documents"
            docs.mkdir()
            note = docs / "draft.txt"
            note.write_text("hello joi", encoding="utf-8")

            ctx = ActionContext(Config(root=root, search_dirs=(str(docs),)))

            read_res = read_file.run("draft.txt", ctx)
            self.assertTrue(read_res.ok)
            self.assertIn("hello joi", read_res.message)

            rename_res = rename_file.run("draft.txt to final.txt", ctx)
            self.assertTrue(rename_res.ok)
            renamed = docs / "final.txt"
            self.assertTrue(renamed.is_file())
            self.assertFalse(note.exists())

            del_res = delete_file.run("final.txt", ctx)
            self.assertTrue(del_res.ok)
            self.assertIsInstance(del_res.plan, delete_file.DeletePlan)
            # delete_file.run must NEVER delete without UI confirmation
            self.assertTrue(renamed.is_file())

            with mock.patch("ana.actions.browser_open.webbrowser.open") as wb_open:
                web_res = browser_open.run("github.com", ctx)
            self.assertTrue(web_res.ok)
            wb_open.assert_called_once_with("https://github.com")


class OrganizeAndActionTests(unittest.TestCase):
    def test_organize_files_preview_apply_collision_and_undo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target_dir = root / "Downloads"
            target_dir.mkdir()
            (target_dir / "photo.png").write_text("img", encoding="utf-8")
            (target_dir / "report.pdf").write_text("pdf1", encoding="utf-8")
            (target_dir / "shortcut.lnk").write_text("lnk", encoding="utf-8")
            (target_dir / "Documents").mkdir()
            (target_dir / "Documents" / "report.pdf").write_text("existing", encoding="utf-8")

            history = root / "logs" / "organize_history.json"
            cfg = Config(
                root=root,
                organize=OrganizeSettings(
                    require_confirmation=True,
                    skip_shortcuts=True,
                    history_file=str(history),
                ),
            )
            ctx = ActionContext(config=cfg)

            preview = organize_files.run(str(target_dir), ctx)
            self.assertTrue(preview.ok)
            self.assertIsNotNone(preview.plan)
            # Shortcut skipped; only photo.png and report.pdf planned
            self.assertEqual(len(preview.plan.moves), 2)
            self.assertTrue((target_dir / "shortcut.lnk").exists())

            applied = organize_files.apply_plan(preview.plan, history)
            self.assertTrue(applied.ok)
            self.assertTrue((target_dir / "Images" / "photo.png").is_file())
            self.assertTrue((target_dir / "Documents" / "report (1).pdf").is_file())
            self.assertTrue((target_dir / "Documents" / "report.pdf").is_file())

            undone = organize_files.undo_last(history)
            self.assertTrue(undone.ok)
            self.assertTrue((target_dir / "photo.png").is_file())
            self.assertTrue((target_dir / "report.pdf").is_file())
            self.assertFalse((target_dir / "Images").exists())

    def test_open_app_case_insensitive_and_rejects_short_fuzzy(self) -> None:
        cfg = Config(app_paths={"Chrome": "notepad.exe", "Steam": "notepad.exe"})
        ctx = ActionContext(config=cfg)
        self.assertEqual(open_app._resolve_name("chrome", ctx), "Chrome")
        self.assertIsNone(open_app._resolve_name("a", ctx))
        self.assertEqual(open_app._resolve_name("stea", ctx), "Steam")

    def test_find_files_fair_budget_dedup_and_separator_matching(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dir_a = root / "Docs"
            dir_b = root / "Downloads"
            dir_a.mkdir()
            dir_b.mkdir()
            for i in range(40):
                (dir_a / f"noise_{i}.txt").write_text("x", encoding="utf-8")
            target = dir_b / "tax_return_2025.pdf"
            target.write_text("pdf", encoding="utf-8")

            cfg = Config(
                search=SearchSettings(max_results=8, fuzzy_threshold=70, max_depth=3),
                search_dirs=(str(dir_a), str(dir_b), str(dir_b)),
            )
            ctx = ActionContext(config=cfg)
            with mock.patch.object(find_files, "MAX_CANDIDATES", 10):
                matches = find_files.search("tax return", ctx)
            self.assertEqual(matches, [target])


class VoiceAndAudioTests(unittest.TestCase):
    def test_recorder_logs_audio_vad_threshold(self) -> None:
        rec = Recorder(
            VoiceSettings(vad_threshold=0.02),
            AudioSettings(vad_floor=0.004, vad_aggressiveness=1),
        )
        with self.assertLogs("ana.voice.speech", level="INFO") as captured:
            rec._log_level([0.012], "Mic", None, 16000)
        joined = "\n".join(captured.output)
        self.assertIn("threshold=0.0040", joined)
        self.assertNotIn("never reached", joined)

        seg = VadSegmenter(VoiceSettings(vad_threshold=0.02), threshold=0.004, silence_ms=64)
        self.assertEqual(seg.feed(np.full(512, 300, dtype=np.int16)), Decision.SPEAKING)

    def test_groq_respects_llm_disabled_for_romanize(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Config(root=Path(tmp), llm=LlmSettings(enabled=False))
            groq = GroqTranscriber(cfg)
            audio = np.full(1600, 5000, dtype=np.int16)
            with (
                mock.patch.dict(os.environ, {"GROQ_API_KEY": "dummy"}),
                mock.patch.object(groq, "_post", return_value=(200, "کروم کھولو")),
                mock.patch("ana.voice.cloud_stt._romanize") as romanize_mock,
            ):
                res = groq.transcribe(audio, 16000)
            romanize_mock.assert_not_called()
            self.assertEqual(res.text, "کروم کھولو")

    def test_bluetooth_tws_rate_fallback_and_resample(self) -> None:
        fake_sd = mock.Mock()
        fake_sd.query_devices.return_value = {"default_samplerate": 8000}

        def check_settings(*, device=None, samplerate=None, channels=1, dtype="int16"):
            if samplerate != 48000:
                raise RuntimeError("Sample format not supported")

        fake_sd.check_input_settings.side_effect = check_settings
        self.assertEqual(open_rate_for_device(fake_sd, 16, 16000), 48000)

        frame_48k = np.full(960, 1000, dtype=np.int16)
        frame_16k = resample_int16(frame_48k, 48000, 16000)
        self.assertEqual(frame_16k.shape[0], 320)
        self.assertEqual(frame_16k.dtype, np.int16)

    def test_bare_parser_prefixes_and_open_app_website_delegation(self) -> None:
        self.assertIsNone(keyword_parse("open"))
        self.assertIsNone(keyword_parse("read"))
        self.assertIsNone(keyword_parse("delete"))
        with tempfile.TemporaryDirectory() as tmp:
            ctx = ActionContext(Config(root=Path(tmp)))
            with mock.patch("ana.actions.browser_open.webbrowser.open") as wb_open:
                res = open_app.run("youtube", ctx)
            self.assertTrue(res.ok)
            wb_open.assert_called_once_with("https://www.youtube.com")


if __name__ == "__main__":
    unittest.main()
