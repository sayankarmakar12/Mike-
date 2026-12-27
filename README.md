# Mike — Personal AI Assistant for Windows

**Copyright (c) 2026 Sayan. All Rights Reserved.**  
Repository: https://github.com/sayankarmakar12/Mike-

Mike is a from-scratch Windows AI assistant with a reactive red neural orb HUD, offline `"Mike"` wake word, deep voice synthesis, local **Ollama** inference, **OpenRouter** free-model failover, PC control, memory, reminders, web search, weather, local screen reading, and **Pilot** desktop automation.

## Quick Start

1. Double-click **`Start Mike.cmd`** — starts the API server, floating **MIKE** orb, tray icon, and HUD window.
2. Or run in a terminal:
   ```powershell
   .\.venv\Scripts\python.exe -m mike serve      # Web HUD & API at http://127.0.0.1:8000
   .\.venv\Scripts\python.exe -m mike desktop    # Tray icon + floating orb + wake word + HUD
   .\.venv\Scripts\python.exe -m mike setup      # Configure OpenRouter / Ollama / city / voice
   .\.venv\Scripts\python.exe -m mike check      # Health & dependency check
   ```

## AI Providers (Local + Free Cloud Hybrid)

Mike reads configuration from **`~/.mike/config.env`**:
- **Ollama (offline local default):** `qwen3-vl:2b-instruct` (handles chat, tools, and local screen vision in one fast model).
- **OpenRouter (free cloud + automatic failover):** Set `OPENROUTER_API_KEY=sk-or-...` from https://openrouter.ai/keys. Mike tries live free models in order (`nvidia/nemotron-3.5-lightning:free`, `google/gemma-4-26b-a4b-it:free`, `z-ai/glm-5.3:free`, `nvidia/nemotron-3-ultra-550b-a55b:free`) and automatically falls back to local Ollama if offline or rate-limited.

## License

Proprietary — **Copyright (c) 2026 Sayan. All Rights Reserved.** See [LICENSE](LICENSE).
