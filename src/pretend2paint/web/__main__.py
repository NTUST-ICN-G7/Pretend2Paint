"""Launch the temporary LAN browser frontend."""

import argparse
from contextlib import suppress

from .server import WebServer


def main() -> None:
    """Start the adapter and print the local URL and pairing code."""
    parser = argparse.ArgumentParser(description="Pretend2Paint LAN browser adapter")
    parser.add_argument("--host", default="127.0.0.1", help="區網 IPv4；預設只聽本機")
    parser.add_argument("--port", type=int, default=8765, help="Web TCP port")
    parser.add_argument("--discovery-port", type=int, default=50505, help="共用 UDP 探索埠")
    parser.add_argument("--peer-port", type=int, default=50520, help="網頁玩家起始專用 UDP 埠")
    parser.add_argument("--players", type=int, default=4, help="網頁玩家席位（1～10）")
    parser.add_argument(
        "--full-round",
        action="store_true",
        help="網頁玩家開房時開放投票與猜詞；DESIGN §2.4 尚待組長核准",
    )
    args = parser.parse_args()
    try:
        server = WebServer(
            args.host,
            args.port,
            discovery_port=args.discovery_port,
            peer_port=args.peer_port,
            players=args.players,
            full_round=args.full_round,
        )
    except (OSError, ValueError, OverflowError) as error:
        parser.error(str(error))
    with server:
        print(f"Safari: http://{server.authority}/", flush=True)
        print(f"配對碼：{server.code}", flush=True)
        with suppress(KeyboardInterrupt):
            server.serve_forever(poll_interval=0.5)


if __name__ == "__main__":
    main()
