# Original Chrome setup

Use the user's language. Start with the requested feature and the **active Hermes profile**.
Report what is installed, what the user still needs to do, and which optional features they can skip.
Ask only for the next missing choice. Do not change a working setup, start a tunnel, or configure a bot just to check readiness.

## 1. Browse with the real Chrome

1. **Mac:** Apple silicon, Google Chrome in `/Applications`, Git, internet and Hermes Main on CPython 3.11–3.14. Configure a Hermes model for chat. Use the intended Chrome profile, not a copy.
2. **Installation:** the repository's `install.command` enables the plugin, installs its dependencies and official Browser Use CLI, and selects **Original Chrome · CDP**. The skill, catalog, automation and both Mini Apps ship with it. No separate browser, Peekaboo or site package is required.
3. **Manual plugin-manager install:** enable the plugin and select **Original Chrome · CDP** in `hermes tools` → Browser Automation. The default mode is `independent`. An explicit `native` setting is not changed automatically. First use can install a missing runtime; `hermes original-chrome-engine install` prepares it in advance.
4. **Chrome:** open the intended profile. Enable **Allow remote debugging for this browser instance** at `chrome://inspect/#remote-debugging`. In macOS **System Settings → Privacy & Security → Accessibility**, allow the app running Hermes. Follow restart prompts and approve the Chrome connection when prompted.
5. **First chat:** use a new session after installation. If necessary, list profiles with `chrome_profiles` and select the requested one. The default directory is `Default`; use the directory ID, not a guessed account name. Ask Hermes to open example.org and report the title. **Example Domain** confirms that page worked, not that a login or Mini App is ready.

For setup, use `hermes original-chrome-engine status` in that profile if available. Read only the summary:

- `engine: ready` is the runtime check. Look for `setup.provider_selected: true` and `execution_mode: independent`. If the command is absent, check the profile, installation and enablement first.
- Each Mini App reports its own configuration. `not_configured` is normal when unused. For `incomplete`, see `missing`. `settings_present` only means the basic fields exist. It does **not** check Chrome consent, bot identity, TLS, DNS, WebRTC or connectivity.
- Never request a config dump, token, password, private key or one-time code in ordinary chat. If status is unavailable, say what is unknown.

## 2. Choose only the features requested

| Goal | Additional setup |
|---|---|
| Browse, use the catalog or learn site controls | None. No Telegram, VPN or external vault required. |
| Use a saved login | Select the intended profile and requested manager, e.g. Google Password Manager or Apple Passwords. Make sure the manager is available there. No Mini App required. |
| Store or view a secret without a site | Use the chosen store, e.g. local `keychain`, with private input/display. Interactive CLI/TUI and supported desktop sessions do not need Telegram. For a trusted external store use `private_connectors`; see the repository's [MCP/CLI contract](../../../docs/prd-1.3/G4.md#pertukaran-privat-dengan-hermes-main). |
| Chat with Hermes on Telegram | Configure Telegram in `hermes gateway setup` for this profile. Set the bot token privately in Hermes, authorize the user, run the gateway and check a normal bot DM first. Ordinary chat does not require either Mini App. |
| Enter or view a secret privately from Telegram | **Kredensial** only: `private_telegram`. For a site use the current form. Saving or viewing an item alone does not require a browser. |
| See or interact with the agent's Chrome windows | **Live Browser** only: `live_telegram`, HTTPS and a WebRTC path. No credential entry through the preview. Manual windows are not mirrored. |

## 3. Connect the requested Telegram Mini App

One Hermes bot can serve both apps. Use a private DM with the **running gateway's bot**. Its numeric bot ID is not the owner's user ID. Use the bot username without `@`. Do not give the plugin a second bot token.

Choose a reachable HTTPS address **for each enabled app**. They can use different networks. The installer does not supply a domain, certificate, relay or tunnel.

- **Public HTTPS, including mobile data without VPN:** a reverse proxy or tunnel (e.g. Cloudflare Tunnel) forwards each external hostname to its own loopback port. Use `tls_termination: proxy` and `listen: 127.0.0.1`. Keep the original Host, Origin, paths, query strings and private request headers. Do not cache requests or log private bodies, headers or launch parameters. Only forward the Mini App listeners, never Chrome's debugging port.
- **Private HTTPS, e.g. Tailscale:** the phone and Mac need access to that network. Either use a private HTTPS proxy as above or terminate TLS on the Mac: set `tls_termination: local`, `listen` to the Mac's reachable private IPv4 address, `listen_port` to the chosen port, and `certificate` and `private_key` to absolute file paths. Use a certificate trusted by the device for that hostname; the key must not be a symlink or accessible by group/others. Include the external port in `origin` if not 443.

**Example with one bot and two proxy listeners.** Merge only the desired blocks into the active profile's `config.yaml`; replace the example IDs, names and hosts. Do not overwrite other settings. Each `origin` is HTTPS with **no trailing slash or path**. Use distinct listener ports.

```yaml
plugins:
  entries:
    original-chrome-default:
      settings:
        private_telegram:
          bot_id: "123456789"
          bot_username: example_bot
          origin: https://credentials.example.org
          listen: 127.0.0.1
          listen_port: 9101
          tls_termination: proxy
          signed_start: true
        live_telegram:
          bot_id: "123456789"
          bot_username: example_bot
          origin: https://live.example.org
          listen: 127.0.0.1
          listen_port: 9102
          tls_termination: proxy
```

- **Kredensial:** route the first host to `http://127.0.0.1:9101` including `/private` and `/input`. With `signed_start: true`, set the bot's **Main Mini App** in BotFather to the credential origin **plus** `/private`. If the hostname changes, update both. Optional `owner_id` must match the intended Telegram user. Start a private request and tap its fresh DM button; opening the bot profile alone is not a request.
- **Live Browser:** route the second host to `http://127.0.0.1:9102` including `/live/…` and `/live/signal`. Use the Live button in the DM, not the Main Mini App URL. By default signaling uses the Live origin. Only set `signaling_origin` if a separate HTTPS host forwards `/live/signal` to this listener. HTTPS alone does not relay the WebRTC stream. If direct WebRTC cannot connect, configure the chosen `ice_servers` (STUN/TURN), or `cloudflare_turn` with `key_id` and `token_env` naming a gateway environment variable. Cloudflare is not required.

After changing gateway settings reload only the intended profile's gateway. The listeners start **on demand**. A closed port before a request is not proof of failure.

## 4. Check only what was requested

- **Kredensial:** request a private form using test data. Check it opens from the DM and cancel before saving unless a save was requested. A disabled button or `channel_offline` calls for checking the gateway, bot identity, settings and listener first. For a page that opens without the request, check the signed URL, current hostname and fresh button.
- **Live Browser:** keep a non-private agent task window open in the same Telegram conversation and request `action=live_browser`. Confirm the selected window actually displays; delivery of the button is not proof. If the page opens without video, distinguish an empty gallery, a private or paused view, signaling and WebRTC connectivity. For a task from another channel, Hermes must identify a sole Telegram operator via `TELEGRAM_ALLOWED_USERS`.

Keep a working feature available if another optional feature is not configured. Do not repeat completed checks on every visit.
