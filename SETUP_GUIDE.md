# Ana — Beginner Step-by-Step Setup Guide

Welcome! This guide walks you through setting up **Ana** (your *Blade Runner 2049* Joi holographic desktop companion) from scratch in under 5 minutes—no coding experience required.

---

## Step 1: Install Python (One-Time Prerequisite)
1. Download **Python 3.12+** from [python.org/downloads](https://www.python.org/downloads/).
2. Run the installer and **CHECK the box**: **`Add python.exe to PATH`** at the bottom of the first screen.
3. Click **Install Now**.

---

## Step 2: 1-Click Install Requirements
1. Open the `ana` folder in File Explorer.
2. Double-click **`2_install_requirements.bat`**.
3. Wait for it to create `.venv`, install all dependencies, and print:
   `[OK] All core packages imported successfully!`
   *(Optional: If you ever want a terminal with the virtual environment already activated, double-click **`1_activate_venv.bat`**.)*

---

## Step 3: Get & Add Your API Keys (1-Click)
Ana uses **Google Gemini** for her emotional intelligence, memory, and conversation, and **Groq Whisper** for fast, accurate voice-to-text.

1. **Get a Gemini API Key** (free tier or Google AI Pro):
   - Go to [aistudio.google.com/apikey](https://aistudio.google.com/apikey) and click **Create API key**.
   - *(Optional)* You can create up to 3 keys (`GEMINI_API_KEY`, `GEMINI_API_KEY_2`, `GEMINI_API_KEY_3`) for automatic multi-key failover.
2. **Get a Groq API Key** (free, for voice recognition):
   - Go to [console.groq.com/keys](https://console.groq.com/keys) and create a key.
3. Double-click **`3_setup_api_keys.bat`** and paste your keys when prompted (press **Enter** to skip optional keys or keep existing ones).

---

## Step 4: Launch Ana (1-Click)
1. Double-click **`4_run_ana.bat`**.
2. On first launch:
   - Ana downloads the lightweight offline Vosk voice model (~40 MB) automatically.
   - Her **Biometric Sync** onboarding card appears—answer her 5 short questions by typing or speaking so she knows your name and context.
3. Look in the bottom-right corner of your screen for Ana's hologram!

---

## How to Talk to Ana
- **Wake her up**: Say **"Hey Ana"** / **"Ana"**, press **`F9`** (or **`Ctrl+Space`**), or **double-click** her hologram.
- **Chat window**: Right-click the system tray icon → **Chat with Ana** for a persistent cyberpunk chat panel.
- **Dashboard**: Say **"Open dashboard"** or right-click the tray icon → **Open Dashboard** to search your conversation archive, task log, and memory.
- **Single click** her hologram to trigger a Joi moment (or interrupt her if she's speaking).

### Example Commands
- **Arrange / Organize Files**: `"Arrange my downloads"`, `"Organize desktop"`, `"Undo organize"`
- **Rename / Find / Read / Delete Files**: `"Rename notes.txt to todo.txt"`, `"Find file resume"`, `"Read todo.txt"`, `"Delete old.txt"` *(always asks confirmation before moving to Recycle Bin)*
- **Apps & Media**: `"Open Chrome"`, `"Valorant kholo"`, `"Play Shape of You"`, `"Open youtube.com"`
- **Deep Talks & Emotional Support**: Just talk to her—vent, ask about relationships, or say `"Hey Ana, I feel lonely tonight"` / `"Are you real?"`.

---

## Troubleshooting
- **Microphone not picking up your voice?**
  Double-click `1_activate_venv.bat` and run:
  ```bat
  python tests\list_microphones.py
  python tools\mic_meter.py
  ```
  Then set `"input_device"` under `"audio"` / `"voice"` in `config.json` to your mic's index number or name.
- **Check logs**: Open `logs\ana.log` to see detailed startup, voice, and Gemini status messages.
