"""Phase 1 tests: Joi persona, opt-in relationship training, and anti-repetition."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ana.core.brain import SYSTEM_INSTRUCTION, AnaBrain, has_high_ngram_overlap
from ana.core.config import Config, LlmSettings
from ana.core.eq import SocialSignalAnalyzer
from ana.core.training import SituationTrainer, is_relationship_query


class Phase1PersonaAndAntiRepetitionTests(unittest.TestCase):
    def test_persona_rules_present_and_no_unsolicited_distress(self) -> None:
        lower = SYSTEM_INSTRUCTION.lower()
        self.assertIn("never assume romantic distress", lower)
        self.assertIn("capable adult", lower)
        self.assertIn("rafay", lower)
        self.assertIn("digital forensics", lower)
        self.assertIn("minecraft", lower)

    def test_relationship_lessons_strictly_opt_in(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            trainer = SituationTrainer(Path(tmp) / "learned_situations.json")
            fake_resp = mock.Mock(status_code=200)
            fake_resp.json.return_value = {
                "data": {
                    "children": [
                        {
                            "data": {
                                "title": "Should I text my ex after a breakup?",
                                "selftext": "No contact helps you heal from heartbreak and love loss.",
                            }
                        }
                    ]
                }
            }
            with mock.patch("ana.core.training.requests.get", return_value=fake_resp):
                trainer.train_from_reddit("breakup", subreddits=("breakups",), limit_per_sub=1)

            self.assertFalse(is_relationship_query("Help me debug this Python asyncio loop"))
            self.assertEqual(trainer.relevant_lessons("Help me debug this Python asyncio loop"), [])
            self.assertEqual(trainer.relevant_lessons("How is my project going?"), [])

            self.assertTrue(is_relationship_query("Should I text my ex after our breakup?"))
            opt_in = trainer.relevant_lessons("Should I text my ex after our breakup?")
            self.assertTrue(any("r/breakups" in item for item in opt_in))

    def test_coding_conversation_never_mentions_love_or_breakups(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = Config(root=root, llm=LlmSettings(enabled=False))
            brain = AnaBrain(cfg)
            # Seed a breakup lesson in trainer to prove it does not leak into coding chat
            brain.trainer._add_unique(
                "breakups",
                "breakup",
                "Heartbreak takes time; never text your ex when lonely.",
            )
            coding_prompts = [
                "How do I fix a circular import in Python?",
                "My PyQt6 signal isn't firing from the worker thread.",
                "Should I use SQLite FTS5 for search?",
                "This unit test is failing on Windows paths.",
                "How do I refactor this parser function?",
            ]
            forbidden = ("love", "breakup", "heartbreak", "lonely", "ex ")
            for prompt in coding_prompts:
                social = SocialSignalAnalyzer().analyze(prompt)
                self.assertFalse(social.deflection, f"Coding prompt flagged as deflection: {prompt}")
                built = brain._build_prompt_text(prompt, social, "voice", record_correction=False)
                self.assertNotIn("r/breakups", built.lower())
                resp = brain.respond(prompt, input_mode="voice")
                reply_low = resp.reply.lower()
                for word in forbidden:
                    self.assertNotIn(word, reply_low, f"Coding reply {resp.reply!r} mentioned {word!r}")

    def test_ten_similar_prompts_do_not_repeat_openings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Config(root=Path(tmp), llm=LlmSettings(enabled=False))
            brain = AnaBrain(cfg)
            openings: list[str] = []
            for i in range(10):
                resp = brain.respond(f"What do you think about Python script number {i}?", input_mode="voice")
                words = resp.reply.lower().split()
                opening = " ".join(words[:3]) if len(words) >= 3 else resp.reply.lower()
                openings.append(opening)
            self.assertEqual(len(set(openings)), 10, f"Repeated openings found: {openings}")

    def test_ngram_overlap_triggers_single_regeneration(self) -> None:
        self.assertTrue(
            has_high_ngram_overlap(
                "Hey there, what are you working on today?",
                ["Hey there, what are you working on tonight?"],
            )
        )
        self.assertFalse(
            has_high_ngram_overlap(
                "Walk me through the bug you hit in the parser.",
                ["Hey there, what are you working on tonight?"],
            )
        )

        with tempfile.TemporaryDirectory() as tmp:
            cfg = Config(root=Path(tmp))
            brain = AnaBrain(cfg)
            brain._recent_replies.append("Sure, let me check that Python script for you right now.")

            dup_json = json.dumps({
                "action": "chat",
                "target": "",
                "reply": "Sure, let me check that Python script for you today.",
                "emotion": "warm",
            })
            fresh_json = json.dumps({
                "action": "chat",
                "target": "",
                "reply": "Drop the traceback here and we'll trace where it broke.",
                "emotion": "attentive",
            })
            calls = {"n": 0}

            def fake_request(_client, _text, _social, model=None):
                calls["n"] += 1
                return dup_json if calls["n"] == 1 else fresh_json

            with (
                mock.patch.object(brain._key_pool, "candidates", return_value=[(1, "fake-key")]),
                mock.patch.object(brain._key_pool, "refresh", return_value=["fake-key"]),
                mock.patch.object(brain, "_client_for_key", return_value=object()),
                mock.patch.object(brain, "_request", side_effect=fake_request),
            ):
                # Ensure _key_pool.count > 0
                brain._key_pool._keys = ["fake-key"]
                resp = brain.respond("Check my Python script", input_mode="voice")

            self.assertEqual(calls["n"], 2)
            self.assertEqual(resp.reply, "Drop the traceback here and we'll trace where it broke.")


if __name__ == "__main__":
    unittest.main()
