# JARVIS Mobile — Termux

This starts the browser HUD from the original Mark LVIII project on Android. It
uses the original dashboard authentication/WebSocket backend and the exported
`HoloAvatar` mesh; it does not install an APK or launch the PyQt desktop UI.

## Install once

From the repository root in Termux:

```bash
bash android_termux/install.sh
```

## Start

```bash
jarvis-mobile
```

The command starts a local-only server on `127.0.0.1:8787`, opens the local HUD directly in the browser without a pairing code. The browser HUD sends text to the
OpenAI-compatible 9Router endpoint at `http://127.0.0.1:20128/v1`.

Optional environment overrides:

```bash
export JARVIS_ROUTER_URL=http://127.0.0.1:20128/v1
export JARVIS_MODEL=your-model-id
export JARVIS_PORT=8787
# If your 9Router instance requires an API key, set it locally (do not send it in chat):
read -rsp '9Router API key: ' JARVIS_ROUTER_API_KEY; echo; export JARVIS_ROUTER_API_KEY
```

If 9Router returns `Missing API key`, open **9ROUTER API KEY** in the HUD and paste a key created in 9Router. The key is held in server memory only and is not written to disk.

The microphone button uses Chrome's Portuguese speech recognition when the
browser provides it. The VOICE button enables Android browser text-to-speech.
