"""Launch the additive local Quant Trading Studio interface."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import threading
import webbrowser

from .server import create_server


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Launch the local, dark Quant Trading Studio interface."
    )
    parser.add_argument("--host", default="127.0.0.1", help="Loopback host only.")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Print the address without opening the default browser.",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Print each HTTP request in this terminal.",
    )
    parser.add_argument(
        "--app",
        action="store_true",
        help=(
            "Open the interface as a standalone Chromium app window when "
            "Chrome or Edge is available."
        ),
    )
    return parser.parse_args(argv)


def _app_browser():
    command = shutil.which("chrome") or shutil.which("msedge")
    if command:
        return command
    if os.name != "nt":
        return None
    roots = [
        os.environ.get("PROGRAMFILES"),
        os.environ.get("PROGRAMFILES(X86)"),
        os.environ.get("LOCALAPPDATA"),
    ]
    relative = [
        ("Google", "Chrome", "Application", "chrome.exe"),
        ("Microsoft", "Edge", "Application", "msedge.exe"),
    ]
    for root in roots:
        if not root:
            continue
        for parts in relative:
            candidate = Path(root).joinpath(*parts)
            if candidate.is_file():
                return str(candidate)
    return None


def open_interface(url, standalone=False):
    if standalone:
        browser = _app_browser()
        if browser:
            subprocess.Popen(
                [
                    browser,
                    f"--app={url}",
                    "--window-size=1600,1000",
                    "--disable-features=Translate",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return True
        print("No Chrome/Edge app window was found; opening the default browser.")
    webbrowser.open(url)
    return False


def main(argv=None):
    args = parse_args(argv)
    server = create_server(host=args.host, port=args.port, verbose=args.verbose)
    url = f"http://{args.host}:{server.server_address[1]}"
    print(f"Quant Trading Studio: {url}", flush=True)
    print("Existing source files are not modified by this interface.", flush=True)
    print("Press Ctrl+C to stop the interface. Background jobs keep running.", flush=True)
    if not args.no_browser:
        threading.Timer(
            0.6,
            lambda: open_interface(url, standalone=args.app),
        ).start()
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        print("\nStopping interface.", flush=True)
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
