# common — 跨模組共用型別

負責人：team leader（banahaker）

## 概觀
所有模組都會用到的型別與常數（模組之間的契約），不放任何邏輯。

## API

### `common.types`
`PlayerId`、`Phase`、`Role`、`Stroke`、`Drawing` 等，見原始碼 docstring。

### `common.app`：UI ↔ runtime 的 queue 契約
`ui` 與 `runtime` 互不 import，兩邊共用的指令與事件放在這裡。完整說明見 [`runtime/README.md`](../runtime/README.md)。

| 方向 | 型別 |
| :--- | :--- |
| UI → runtime（`AppCommand`） | `CreateRoom`、`EnterRoom`、`LeaveRoom`、`Shutdown` |
| runtime → UI（`AppEvent`） | `RoomsUpdated`（內含 `RoomListing`）、`RoomEntered`、`RoomLeft`、`AppError` |

遊戲中的指令與畫面狀態用 core 的 `UiCommand` / `PlayerView`，不在這裡。
