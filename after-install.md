### Original Chrome · first setup

**Included:** the Chrome profile skill, site controls, automation and optional Live Browser. The full installer sets up Browser Use CLI and selects Original Chrome. If using the plugin manager alone, enable the plugin and select **Original Chrome · CDP** in **hermes tools → Browser Automation**. First use installs the runtime if missing.

**For browsing:** in the intended Chrome profile, enable remote debugging at `chrome://inspect/#remote-debugging`. Allow the app running Hermes in macOS **Privacy & Security → Accessibility**. Follow restart prompts. In a new chat, ask Hermes to open example.org and report the title.

**Optional:** Live Browser uses this profile's Telegram bot and gateway, an HTTPS endpoint and WebRTC. It is not required for browsing.

**Ask Hermes:** “Check Original Chrome setup. What is already installed, and what do I still need for the features I want?” The bundled `original-chrome-default:chrome-profiles` skill includes `references/setup.md`. Check configuration with `hermes original-chrome-engine status`. Never paste secrets into chat.
