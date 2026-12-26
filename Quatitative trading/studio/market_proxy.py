"""Studio's Yahoo connection settings, kept out of shared themes and run exports."""
from contextlib import contextmanager
import json
from pathlib import Path
import re
from urllib.parse import urlsplit
from urllib.request import getproxies, getproxies_environment
from xml.etree import ElementTree

from curl_cffi import requests

from fool.core.Stock import YAHOO_SESSION
from quant_trading import config
from studio.preferences import _atomic_json


SETTINGS_PATH = Path(config.PROJECT_ROOT) / "data" / "studio_network.json"
PYCHARM_PROJECT = Path(config.PROJECT_ROOT) / ".idea" / "workspace.xml"


def _address(value):
    message = "Enter a proxy URL with a host and port, without credentials, paths or query strings."
    if not isinstance(value, str) or len(value) > 512:
        raise ValueError(message)
    value = value.strip()
    if re.search(r"[\s\x00-\x1f\\@?#%]", value):
        raise ValueError(message)
    try:
        parts = urlsplit(value)
        port = parts.port
    except ValueError:
        raise ValueError(message) from None
    if (parts.scheme not in {"http", "https", "socks5", "socks5h"}
            or not parts.hostname or not port or parts.path not in {"", "/"}
            or not re.fullmatch(r"[A-Za-z0-9._-]+|\[[0-9a-fA-F:]+\]", parts.netloc.rsplit(":", 1)[0])):
        raise ValueError(message)
    return value.rstrip("/")


def _pycharm_proxy():
    # Use a shared local endpoint only. Never import credentials or arbitrary
    # remote routes from IDE project files.
    try:
        project = ElementTree.parse(PYCHARM_PROJECT)
    except (OSError, ElementTree.ParseError, LookupError):
        return None
    found = set()
    for entry in project.findall(".//configuration/envs/env"):
        if entry.get("name", "").upper() != "HTTPS_PROXY":
            continue
        try:
            address = _address(entry.get("value"))
        except ValueError:
            continue
        if urlsplit(address).hostname in {"localhost", "127.0.0.1", "::1"}:
            found.add(address)
    return found.pop() if len(found) == 1 else None


def _automatic():
    env = getproxies_environment()
    if env.get("https") or env.get("all"):
        # Let libcurl honor the inherited proxy and NO_PROXY without
        # copying potentially sensitive values into UI state or logs.
        return None, "Environment proxy"
    address = _pycharm_proxy()
    if address:
        return address, "PyCharm"
    system = getproxies()
    address = system.get("https") or system.get("all")
    if address:
        return _address(address), "System proxy"
    return None, "Direct connection"


def _validate(values):
    if not isinstance(values, dict) or values.get("mode") not in ("auto", "manual", "direct"):
        raise ValueError("Choose Automatic, Manual or Direct.")
    mode = values["mode"]
    return {"mode": mode, "url": _address(values.get("url")) if mode == "manual" else ""}


def load():
    try:
        return _validate(json.loads(SETTINGS_PATH.read_text(encoding="utf-8")))
    except FileNotFoundError:
        return {"mode": "auto", "url": ""}


def describe():
    try:
        address, source = _automatic()
        preview = f"{source} · {address}" if address else source
    except ValueError:
        # Keep Manual and Direct available if the OS supplied an unsupported URL.
        preview = "Unsupported system proxy. Choose Manual or Direct."
    return {**load(), "automatic": preview}


def save(values):
    _atomic_json(SETTINGS_PATH, _validate(values))
    return describe()


@contextmanager
def connection(provider, *, log=False):
    """Take a single connection snapshot for this job or forward refresh."""
    if str(provider).strip().lower() not in {"yahoo", "yfinance"}:
        yield
        return
    settings = load()
    mode = settings["mode"]
    if mode == "auto":
        address, source = _automatic()
    else:
        address = settings["url"] or None
        source = "Manual proxy" if address else "Direct connection"
    if log:
        print(f"[Market data] Yahoo Finance · {source}", flush=True)
    with requests.Session(impersonate="chrome", proxy=address,
                          trust_env=mode == "auto" and not address) as session:
        with YAHOO_SESSION.set(session):
            yield
