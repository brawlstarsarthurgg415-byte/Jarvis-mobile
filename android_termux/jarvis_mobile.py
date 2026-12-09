#!/usr/bin/env python
"""JARVIS Mark LVIII browser runtime for Android/Termux.

Runs the original dashboard backend's pairing/auth/WebSocket layer, serves the
browser HUD and original HoloAvatar mesh, and routes text to a local OpenAI-
compatible 9Router endpoint. The desktop PyQt entry point is not imported.
"""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dashboard.server import DashboardServer
import uvicorn

ROUTER_URL = os.environ.get("JARVIS_ROUTER_URL", "http://127.0.0.1:20128/v1").rstrip("/")
PORT = int(os.environ.get("JARVIS_PORT", "8787"))
SYSTEM_PROMPT = (
    "Você é JARVIS, assistente pessoal inspirado no Mark LVIII. "
    "Responda em português do Brasil quando o usuário falar português. "
    "Seja claro, objetivo e útil. Não afirme que controla recursos do Android "
    "que não foram realmente disponibilizados."
)


def _http_json(url: str, payload: dict | None = None, timeout: int = 90, api_key: str = "") -> dict:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    api_key = api_key or os.environ.get("JARVIS_ROUTER_API_KEY") or os.environ.get("ROUTER_API_KEY")
    if api_key:
        headers["Authorization"] = f"Bearer {api_key.strip()}"
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def _model_id() -> str:
    forced = os.environ.get("JARVIS_MODEL", "").strip()
    if forced:
        return forced
    try:
        models = _http_json(ROUTER_URL + "/models", timeout=4).get("data", [])
        if models:
            return str(models[0].get("id") or "default")
    except Exception:
        pass
    return "default"


async def main() -> None:
    server = DashboardServer()
    server.mobile_mode = True
    model = _model_id()
    history: list[dict[str, str]] = []
    active_answer: asyncio.Task | None = None

    async def answer(prompt: str) -> None:
        nonlocal history
        await server.broadcast({"type": "log", "speaker": "user", "text": prompt})
        await server.broadcast({"type": "status", "state": "active"})
        messages = [{"role": "system", "content": SYSTEM_PROMPT}, *history[-12:],
                    {"role": "user", "content": prompt}]
        try:
            result = await asyncio.to_thread(
                _http_json,
                ROUTER_URL + "/chat/completions",
                {"model": model, "messages": messages, "stream": False},
                120,
                server._mobile_router_api_key,
            )
            content = result["choices"][0]["message"].get("content", "")
            if isinstance(content, list):
                content = "\n".join(str(x.get("text", "")) for x in content if isinstance(x, dict))
            content = str(content).strip()
            if not content:
                raise RuntimeError("O 9Router retornou uma resposta vazia.")
            history = (history + [{"role": "user", "content": prompt},
                                  {"role": "assistant", "content": content}])[-16:]
            await server.broadcast({"type": "log", "speaker": "jarvis", "text": content})
            await server.broadcast({"type": "status", "state": "active"})
        except asyncio.CancelledError:
            await server.broadcast({"type": "sys", "text": "Resposta interrompida."})
            raise
        except urllib.error.URLError as exc:
            await server.broadcast({"type": "sys", "text": f"9Router indisponível em {ROUTER_URL}: {exc.reason}"})
        except Exception as exc:
            await server.broadcast({"type": "sys", "text": f"Falha no 9Router: {exc}"})
        finally:
            await server.broadcast({"type": "status", "state": "active"})

    async def command_worker() -> None:
        nonlocal active_answer
        while True:
            prompt = await server._command_queue.get()
            if active_answer and not active_answer.done():
                active_answer.cancel()
            active_answer = asyncio.create_task(answer(prompt))

    def interrupt() -> None:
        if active_answer and not active_answer.done():
            active_answer.cancel()

    server.set_wake_callback(lambda: None)
    server.set_interrupt_callback(interrupt)

    config = uvicorn.Config(server.app, host="127.0.0.1", port=PORT,
                            log_level="warning", access_log=False)
    app_server = uvicorn.Server(config)
    worker = asyncio.create_task(command_worker())
    serve_task = asyncio.create_task(app_server.serve())
    try:
        for _ in range(100):
            if app_server.started:
                break
            if serve_task.done():
                await serve_task
                return
            await asyncio.sleep(0.1)
        if not app_server.started:
            raise RuntimeError("O servidor web não iniciou a tempo.")

        key = server.new_key(expiry_secs=300)
        url = f"http://127.0.0.1:{PORT}/auto-login?key={key}"
        print("\nJ.A.R.V.I.S — MARK LVIII / ANDROID")
        print(f"HUD: {url}")
        print(f"9Router: {ROUTER_URL}  |  Modelo: {model}")
        print("Servidor local ativo. Para encerrar: Ctrl+C.\n")
        try:
            subprocess.run(["am", "start", "-a", "android.intent.action.VIEW",
                            "-d", url, "com.android.chrome"], check=True, timeout=8,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            try:
                subprocess.Popen(["termux-open-url", url], stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
            except Exception:
                pass
        await serve_task
    finally:
        worker.cancel()
        if active_answer and not active_answer.done():
            active_answer.cancel()
        app_server.should_exit = True
        await asyncio.gather(worker, return_exceptions=True)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nJARVIS encerrado.")
    except OSError as exc:
        print(f"Não foi possível abrir a porta {PORT}: {exc}")
        print("Feche outra sessão do JARVIS e tente novamente.")
        raise SystemExit(1)
