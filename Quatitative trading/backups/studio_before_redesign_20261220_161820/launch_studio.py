"""Launch the additive local Quant Trading Studio interface."""

from __future__ import annotations

import argparse
import threading
import webbrowser

from studio.server import create_server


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
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    server = create_server(host=args.host, port=args.port, verbose=args.verbose)
    url = f"http://{args.host}:{server.server_address[1]}"
    print(f"Quant Trading Studio: {url}", flush=True)
    print("Existing source files are not modified by this interface.", flush=True)
    print("Press Ctrl+C to stop the interface. Background jobs keep running.", flush=True)
    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        print("\nStopping interface.", flush=True)
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
