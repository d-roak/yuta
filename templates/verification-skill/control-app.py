from __future__ import annotations

import argparse
import hashlib
import http.client
import json
from pathlib import Path
from urllib.parse import urlsplit

FIELDS = {"origin", "devCommand", "testData", "auth"}


def origin(value: str) -> str:
    url = urlsplit(value)
    if (
        url.scheme != "http"
        or url.hostname not in ("localhost", "127.0.0.1", "::1")
        or url.username is not None
        or url.password is not None
        or url.port == 0
        or url.path not in ("", "/")
        or url.query
        or url.fragment
    ):
        raise ValueError("origin must be an unauthenticated http localhost URL")
    hostname = "[::1]" if url.hostname == "::1" else url.hostname
    port = f":{url.port}" if url.port not in (None, 80) else ""
    return f"http://{hostname}{port}"


def config() -> str:
    path = Path(__file__).with_name("config.json")
    if not path.is_file():
        raise ValueError(
            "missing config.json. Copy config.example.json and fill every field."
        )
    settings = json.loads(path.read_text(encoding="utf-8"))
    if (
        not isinstance(settings, dict)
        or settings.keys() != FIELDS
        or any(
            not isinstance(field, str) or not field.strip() or field.startswith("fill ")
            for field in settings.values()
        )
    ):
        raise ValueError(
            "config.json must contain only filled origin, devCommand, testData, and auth strings"
        )
    return origin(settings["origin"])


def probe(address: str, snapshot: bool) -> dict[str, object]:
    url = urlsplit(address)
    if url.hostname is None:
        raise ValueError("missing local hostname")
    connection = http.client.HTTPConnection(url.hostname, url.port, timeout=5)
    try:
        connection.request("GET", "/")
        response = connection.getresponse()
        if not 200 <= response.status < 300:
            raise ValueError(f"home returned HTTP {response.status}")
        result: dict[str, object] = {"origin": address, "status": response.status}
        if snapshot:
            body = response.read(4194305)
            if len(body) > 4194304:
                raise ValueError("response exceeds 4 MiB")
            result.update(bytes=len(body), sha256=hashlib.sha256(body).hexdigest())
        return result
    finally:
        connection.close()


def main() -> None:
    parser = argparse.ArgumentParser(prog="yuta verify-app")
    parser.add_argument("command", choices=("doctor", "home", "snapshot"))
    args = parser.parse_args()
    try:
        address = config()
        if args.command == "doctor":
            result: dict[str, object] = {
                "origin": address,
                "configured": True,
                "runtimeChecked": False,
            }
        else:
            result = probe(address, args.command == "snapshot")
    except (OSError, ValueError, http.client.HTTPException) as exc:
        parser.exit(1, f"yuta verify-app: {exc}\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
