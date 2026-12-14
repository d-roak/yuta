from __future__ import annotations

import argparse
import asyncio
import sys
from asyncio import StreamReader, StreamWriter


def port(value: str) -> int:
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("port must be an integer") from exc
    if not 1 <= number <= 65535:
        raise argparse.ArgumentTypeError("port must be between 1 and 65535")
    return number


async def copy(source: StreamReader, target: StreamWriter) -> None:
    while data := await source.read(65536):
        target.write(data)
        await target.drain()
    target.write_eof()


async def forward(listen: int, target: int, bind: str) -> None:
    async def connect(reader: StreamReader, writer: StreamWriter) -> None:
        upstream = None
        tasks: tuple[asyncio.Task[None], ...] = ()
        try:
            remote, upstream = await asyncio.open_connection("localhost", target)
            tasks = (
                asyncio.create_task(copy(reader, upstream)),
                asyncio.create_task(copy(remote, writer)),
            )
            await asyncio.gather(*tasks)
        except OSError as exc:
            print(f"yuta forward: {exc}", file=sys.stderr)
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            writer.close()
            if upstream:
                upstream.close()

    server = await asyncio.start_server(connect, bind, listen)
    async with server:
        await server.serve_forever()


def main() -> None:
    parser = argparse.ArgumentParser(prog="yuta forward")
    parser.add_argument("listen", type=port)
    parser.add_argument("target", type=port)
    parser.add_argument("bind", nargs="?", default="127.0.0.1")
    args = parser.parse_args()
    try:
        asyncio.run(forward(args.listen, args.target, args.bind))
    except OSError as exc:
        parser.exit(1, f"yuta forward: {exc}\n")
    except KeyboardInterrupt:
        parser.exit(130)


if __name__ == "__main__":
    main()
