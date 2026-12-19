"""框架無關的 UI 顯示資料與轉換"""

from dataclasses import dataclass

from pretend2paint.common.types import Role
from pretend2paint.ui.i18n import tr


@dataclass(frozen=True, slots=True)
class _RolePromptView:
    """可顯示給單一玩家的角色與題目資料。"""

    role_label: str
    prompt_label: str
    prompt_text: str


def _build_role_prompt_view(
    role: Role,
    *,
    answer: str | None = None,
    hint: str | None = None,
) -> _RolePromptView:
    """依玩家角色建立只含其可見題目內容的畫面資料。"""
    if role is Role.CIVILIAN:
        if hint is not None:
            raise ValueError("A civilian view must not include a spy hint.")
        if not answer or not answer.strip():
            raise ValueError("A civilian view requires an answer.")
        return _RolePromptView(tr("一般玩家"), tr("答案"), answer)

    if role is Role.SPY:
        if answer is not None:
            raise ValueError("A spy view must not include the answer.")
        if not hint or not hint.strip():
            raise ValueError("A spy view requires a hint.")
        return _RolePromptView(tr("間諜"), tr("提示"), hint)

    raise ValueError(f"Unsupported role: {role!r}.")
