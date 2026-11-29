"""應用程式進入點（composition root）。

這裡負責把 p2p / streaming / core / ui 組裝起來並啟動。
它不屬於任何一層，因此可以 import 所有模組；其他模組之間的依賴請遵守
docs/architecture.md 的分層規則。

- 背景執行緒：`runtime.RuntimeThread`（p2p + streaming + core 的 asyncio loop）。
- 主執行緒：UI。tkinter 主程式完成前，先用文字介面（`cli.py`）。
- 兩邊只透過 `queue.Queue` 溝通，契約見 `common/app.py`（ADR 0004）。
"""

import argparse
import logging

from pretend2paint.runtime import RuntimeOptions


def main(argv: list[str] | None = None) -> None:
    """命令列進入點：`uv run python -m pretend2paint`。"""
    parser = argparse.ArgumentParser(prog="python -m pretend2paint", description="Pretend2Paint")
    parser.add_argument(
        "--cli",
        action="store_true",
        help="使用文字介面（目前 tkinter 主程式還沒完成，預設也是文字介面）",
    )
    parser.add_argument("--discovery-port", type=int, help="UDP discovery port（所有人要一樣）")
    parser.add_argument("-v", "--verbose", action="store_true", help="顯示 debug log")
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    options = RuntimeOptions(discovery_port=args.discovery_port)

    # TODO(UI)：tkinter 主程式完成後，沒有 --cli 時改啟動它（同樣接 net_queue / ui_queue）
    from pretend2paint.cli import run

    run(options)


if __name__ == "__main__":
    main()
