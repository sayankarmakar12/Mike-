"""Command-line entry point for Mike (`python -m mike ...`).

Copyright (c) 2026 Sayan. All Rights Reserved.
"""

from __future__ import annotations

import argparse
import getpass
import sys

from mike import __app_name__, __copyright__, __version__
from mike.brain import brain_status
from mike.config import CONFIG_FILE, DEFAULT_HOST, DEFAULT_PORT, load_config, masked_key, save_config


def cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    cfg = load_config(export_env=True)
    port = args.port or int(cfg.get("MIKE_PORT") or DEFAULT_PORT)
    host = args.host or DEFAULT_HOST
    print(f"{__app_name__} v{__version__} — {__copyright__}")
    print(f"HUD & API running at http://{host}:{port}")
    uvicorn.run("mike.server:app", host=host, port=port, log_level="info")
    return 0


def cmd_check(_args: argparse.Namespace) -> int:
    cfg = load_config(export_env=True)
    status = brain_status(cfg)
    print(f"{__app_name__} v{__version__} — {__copyright__}")
    print(f"Config file : {CONFIG_FILE}")
    print(f"Mode        : {status['mode']}")
    print(f"Provider    : {status['provider']}")
    print(f"Cloud ready : {status['cloud_ready']} (model: {status['cloud_model'] or '-'})")
    print(f"Ollama OK   : {status['ollama_ok']} (local model: {status['local_model'] or '-'})")
    print(f"Models      : {', '.join(status['ollama_models']) or 'none'}")
    print(f"OpenRouter  : {masked_key(cfg.get('OPENROUTER_API_KEY', '')) or '(not set)'}")
    return 0 if status["ok"] else 1


def cmd_setup(_args: argparse.Namespace) -> int:
    cfg = load_config()
    print(f"\n=== {__app_name__} Setup ({__copyright__}) ===\n")
    print("Leave any answer blank to keep the current value.\n")

    creator = input(f"Your name [{cfg.get('MIKE_CREATOR', 'Sayan')}]: ").strip()
    city = input(f"Your city for weather [{cfg.get('MIKE_HOME_CITY', '')}]: ").strip()
    provider = input(f"Cloud provider (openrouter/nvidia/gemini/openai/deepseek/ollama) [{cfg.get('MIKE_PROVIDER', 'openrouter')}]: ").strip().lower()
    openrouter_key = getpass.getpass(f"OpenRouter API key [{masked_key(cfg.get('OPENROUTER_API_KEY', '')) or 'not set'}]: ").strip()
    local_model = input(f"Local Ollama model [{cfg.get('MIKE_LOCAL_MODEL', 'qwen3-vl:2b-instruct')}]: ").strip()

    updates = {}
    if creator:
        updates["MIKE_CREATOR"] = creator
    if city:
        updates["MIKE_HOME_CITY"] = city
    if provider:
        updates["MIKE_PROVIDER"] = provider
    if openrouter_key:
        updates["OPENROUTER_API_KEY"] = openrouter_key
    if local_model:
        updates["MIKE_LOCAL_MODEL"] = local_model
        updates["MIKE_VISION_MODEL"] = local_model

    save_config(updates)
    print(f"\nSaved to {CONFIG_FILE}\n")
    return cmd_check(_args)


def cmd_desktop(_args: argparse.Namespace) -> int:
    from mike.desktop import run_desktop

    run_desktop()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mike", description="Mike AI Assistant")
    sub = parser.add_subparsers(dest="cmd")

    p_serve = sub.add_parser("serve", help="Start Mike API and web HUD")
    p_serve.add_argument("--host", default=DEFAULT_HOST)
    p_serve.add_argument("--port", type=int, default=0)
    p_serve.set_defaults(func=cmd_serve)

    p_desk = sub.add_parser("desktop", help="Launch Mike tray icon, floating orb, and HUD")
    p_desk.set_defaults(func=cmd_desktop)

    p_setup = sub.add_parser("setup", help="Interactive configuration setup")
    p_setup.set_defaults(func=cmd_setup)

    p_check = sub.add_parser("check", help="Check Ollama, cloud keys, and status")
    p_check.set_defaults(func=cmd_check)

    args = parser.parse_args(argv)
    if not args.cmd:
        return cmd_serve(argparse.Namespace(host=DEFAULT_HOST, port=0))
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
