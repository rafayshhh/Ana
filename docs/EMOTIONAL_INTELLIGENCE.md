# Emotional Intelligence & Social Engineering

Ana is designed around a human-like, emotionally perceptive conversational persona rather than a generic assistant. Her emotional intelligence combines **deterministic local social-signal detection**, **structured companion memory**, **emotion-keyed LLM prompting**, and **offline empathy fallbacks**.

---

## 1. Design Philosophy

Rather than treating every user utterance as an isolated command, Ana tracks:
- **Subtext and deflection** (e.g., `"I'm fine"`, `"nothing much"`, `"whatever"`).
- **Emotional tone** (stress, burnout, excitement, loneliness, vulnerability, warmth).
- **Conversational pacing** (`keep_listening` vs. letting silence settle).
- **Longer-term continuity** (user name, preferences, recent wins/stressors, and unresolved open loops).

---

## 2. `SocialSignalAnalyzer` (`ana/core/eq.py`)

Before calling the LLM (or falling back offline), `AnaBrain` runs `SocialSignalAnalyzer.analyze(text, memory)` to extract a `SocialSignals` object:

- **Primary & secondary mood**: Detects cues for stress, fatigue, guarded deflection, warmth, excitement, or calm curiosity.
- **Deflection / guardedness**: Flags phrases that minimize feelings or brush off a check-in so Ana can respond gently without interrogating.
- **Urgency / cognitive load**: Recognizes when the user needs concise, grounding support rather than long prose.
- **Suggested emotion state**: Maps detected cues to Ana's expressive `emotion` tags (such as `warm`, `attentive`, `concerned`, `playful`, `guarded_deflection`, `neutral`), which also drive her holographic portrait and TTS pacing.

---

## 3. Structured Companion Memory (`ana/core/memory.py`)

Ana stores persistent state in `data/memory.json` (gitignored) via `Memory`:

- **Rolling conversation turns**: Keeps recent user/assistant exchanges for short-term context, while skipping `UNKNOWN` or failed turns so noise does not pollute memory.
- **Structured user profile**:
  - `user_name` and personal preferences/facts.
  - `open_loops`: Unfinished tasks, worries, or upcoming events (e.g., `"Friday presentation"`) that can be referenced naturally later and resolved via `resolved_loop`.
  - `recent_mood` / emotional baseline across sessions.
- **Prompt rendering**: Formats relevant memory snippets compactly into the system/context prompt without dumping raw JSON.

---

## 4. `AnaBrain` Orchestration (`ana/core/brain.py`)

`AnaBrain.respond(text)` coordinates:
1. **Signal extraction**: Calls `SocialSignalAnalyzer` on the incoming text + memory.
2. **Gemini LLM call** (when `llm.enabled` is true and `GEMINI_API_KEY` is configured):
   - Uses `google-genai` with structured JSON output (`action`, `params`, `reply`, `emotion`, `keep_listening`, and optional memory updates).
   - Uses `EMOTION_VOICE_STYLES` and `clean_for_speech()` so spoken replies sound natural without markdown artifacts (`*`, `**`, backticks).
3. **Resilient Offline Fallback (`_offline_fallback`)**:
   - Triggered when the LLM is disabled, unconfigured, or hits a quota/network error (e.g. `429 RESOURCE_EXHAUSTED`).
   - Uses word-boundary regex matching (`re.search(rf"\b{re.escape(trigger)}\b", lowered)`) against `EMOTIONAL_KEYWORDS` so substrings like `"thinking"` do not falsely match `"hi"`.
   - Returns empathetic, context-aware responses with appropriate `emotion` and `keep_listening` flags.

---

## 5. Multi-Turn Listening Continuity

When `keep_listening=True` is returned by `AnaBrain`, Ana stays engaged after speaking (`State.SPEAKING` -> `State.LISTENING`) without requiring the user to repeat the wake word `"Hey Ana"` or press the hotkey again.
