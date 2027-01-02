### Original Chrome · setup on macOS

1. Open Google Chrome in your usual profile. At `chrome://inspect/#remote-debugging`, enable **Allow remote debugging for this browser instance**.
2. In **System Settings → Privacy & Security → Accessibility**, allow the app that runs Hermes.
3. The full installer selects **Original Chrome · CDP** after installing Browser Use CLI. If using Hermes’s plugin manager directly, enable the plugin and select it in **hermes tools → Browser Automation**.
4. Start a fresh chat and ask: “Open example.org and tell me the page title.”

The default is independent Browser Use CLI. The Chrome profile skill is bundled. A first use after a direct manager install downloads the Browser Use runtime if missing into this profile. No global install or separate mode setup is needed.
