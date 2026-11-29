"""文字介面：在 tkinter UI 主程式完成前，用來實機測試整個網路流程。

主執行緒只讀鍵盤、印畫面，所有網路與遊戲邏輯在 RuntimeThread（ADR 0004），
兩邊只透過 queue 溝通——和正式 UI 用的是同一套契約（`common/app.py`）。

指令：
    rooms                         列出房間
    create <房間名稱> <暱稱>       開房
    join <room_id 開頭|IP> <暱稱>  加入房間（IP 可寫 IP:port 指定 discovery port）
    rounds <N>                    （開房者）設定回合數
    start                         （開房者）開始遊戲
    leave                         離開房間
    view                          重印目前畫面
    help / quit
"""

import queue
import sys
import threading
from typing import Any, TextIO

from pretend2paint.common.app import (
    AppError,
    CreateRoom,
    EnterRoom,
    LeaveRoom,
    RoomEntered,
    RoomLeft,
    RoomListing,
    RoomsUpdated,
)
from pretend2paint.core.flow import GameOver, PlayerView, StartGame, UpdateConfig, ViewChanged
from pretend2paint.runtime import RuntimeOptions, RuntimeThread

HELP = __doc__.split("指令：", 1)[1] if __doc__ else ""


class TextFrontend:
    """把使用者輸入轉成指令、把 runtime 的事件印出來（不含任何網路或遊戲邏輯）。"""

    def __init__(self, net_queue: queue.Queue[Any], out: TextIO = sys.stdout) -> None:
        self._net = net_queue
        self._out = out
        self.rooms: tuple[RoomListing, ...] = ()
        self.view: PlayerView | None = None
        self.in_room = False

    def print(self, text: str) -> None:
        """輸出一行。"""
        self._out.write(text + "\n")
        self._out.flush()

    # ------------------------------------------------------------ runtime → 畫面
    def on_event(self, event: Any) -> None:
        """處理 ui_queue 的一個事件。"""
        match event:
            case RoomsUpdated(rooms=rooms):
                self.rooms = rooms
                if not self.in_room:
                    self.print_rooms()
            case RoomEntered(room_id=room_id, is_owner=is_owner, local_ips=ips):
                self.in_room = True
                self.print(f"* 進入房間 {room_id[:8]}" + ("（你是開房者）" if is_owner else ""))
                if is_owner:
                    self.print(f"  別人可以輸入你的 IP 加入：{', '.join(ips) or '?'}")
            case RoomLeft():
                self.in_room = False
                self.view = None
                self.print("* 已離開房間")
            case ViewChanged(view=view):
                self.view = view
                self.print_view()
            case GameOver(reason=reason):
                self.print(f"* 遊戲結束：{reason}")
            case AppError(message=message):
                self.print(f"! {message}")

    def print_rooms(self) -> None:
        """印出房間清單。"""
        if not self.rooms:
            self.print("（目前沒有房間；create <房間名稱> <暱稱> 開一個）")
            return
        self.print("房間：")
        for r in self.rooms:
            state = "可加入" if r.open else "遊戲中"
            self.print(f"  {r.room_id[:8]}  {r.name}  {r.players} 人  {state}  {r.host}")

    def print_view(self) -> None:
        """印出目前的 PlayerView 摘要。"""
        v = self.view
        if v is None:
            self.print("（還沒進房間）")
            return
        names = ", ".join(p.nickname for p in v.players) or "-"
        line = f"[{v.phase}] 玩家 {len(v.players)}：{names}"
        if v.round_no:
            line += f"  第 {v.round_no}/{v.total_rounds} 回合"
        if v.is_owner:
            line += "  (開房者" + ("，可以 start)" if v.can_start else ")")
        self.print(line)
        if v.my_text is not None:
            self.print(f"  你的角色：{v.my_role}  題目：{v.my_text}")
        for err in v.errors:
            self.print(f"! {err}")
        if v.game_over:
            self.print(f"* 遊戲結束：{v.game_over}")

    # ------------------------------------------------------------ 輸入 → 指令
    def on_line(self, line: str) -> bool:
        """處理一行輸入；回傳 False 表示要離開。"""
        cmd, *args = line.split()
        match cmd, args:
            case (("quit" | "exit"), _):
                return False
            case "help", _:
                self.print(HELP)
            case "rooms", _:
                self.print_rooms()
            case "view", _:
                self.print_view()
            case "create", [name, nickname]:
                self._net.put(CreateRoom(name, nickname))
            case "join", [target, nickname]:
                self._net.put(self._enter(target, nickname))
            case "rounds", [n] if n.isdigit():
                self._net.put(UpdateConfig({"rounds": int(n)}))
            case "start", []:
                self._net.put(StartGame())
            case "leave", []:
                self._net.put(LeaveRoom())
            case _:
                self.print("! 看不懂這個指令，輸入 help 看說明")
        return True

    def _enter(self, target: str, nickname: str) -> EnterRoom:
        if target.replace(".", "").replace(":", "").isdigit():
            return EnterRoom(nickname, address=target)
        matches = [r.room_id for r in self.rooms if r.room_id.startswith(target)]
        room_id = matches[0] if len(matches) == 1 else target
        return EnterRoom(nickname, room_id=room_id)


def run(options: RuntimeOptions | None = None) -> None:
    """啟動 RuntimeThread 與文字介面，直到輸入 quit 或 EOF。"""
    net: queue.Queue[Any] = queue.Queue()
    ui: queue.Queue[Any] = queue.Queue()
    front = TextFrontend(net)
    runtime = RuntimeThread(net, ui, options)
    runtime.start()

    lines: queue.Queue[str | None] = queue.Queue()

    def read_stdin() -> None:
        for raw in sys.stdin:
            lines.put(raw.strip())
        lines.put(None)

    threading.Thread(target=read_stdin, name="stdin", daemon=True).start()
    front.print("Pretend2Paint 文字介面（help 看指令）")
    try:
        while True:
            while True:
                try:
                    front.on_event(ui.get_nowait())
                except queue.Empty:
                    break
            try:
                line = lines.get(timeout=0.1)
            except queue.Empty:
                continue
            if line is None or (line and not front.on_line(line)):
                break
    finally:
        runtime.stop()
