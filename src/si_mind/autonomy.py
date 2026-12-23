"""Policy for actions an agent may take without a human in the loop.

The user's instruction was that the agent acts on its own judgement. Autonomy
without a written boundary is how an agent deletes a repository or pays an
invoice by accident, so the boundary lives here as code: local and reversible
work runs alone, anything with an outside effect waits for confirmation, and a
named set of irreversible acts is refused even when confirmed.
"""

from __future__ import annotations

from dataclasses import dataclass

AUTO = "auto"
CONFIRM = "confirm"
BLOCK = "block"

MODES = ("guarded", "unrestricted")

ALWAYS_BLOCKED = (
    "payment",
    "transfer_money",
    "delete_repository",
    "rotate_credentials",
    "publish_public",
    "drop_database",
)

DESTRUCTIVE_HINTS = ("delete", "drop", "destroy", "remove_all", "wipe")


@dataclass(frozen=True)
class Action:
    name: str
    risk: str = "low"  # low | medium | high
    reversible: bool = True
    external: bool = False


@dataclass(frozen=True)
class Decision:
    decision: str
    reason: str = ""

    @property
    def allowed(self) -> bool:
        return self.decision != BLOCK


def _name_has(name: str, words: tuple[str, ...]) -> bool:
    folded = name.casefold()
    return any(word in folded for word in words)


def decide(action: Action, mode: str = "guarded") -> Decision:
    if mode not in MODES:
        raise ValueError(f"وضع استقلالية غير معروف: {mode}")
    if mode == "unrestricted":
        return Decision(AUTO, "وضع المالك: لا بوابات")
    if _name_has(action.name, ALWAYS_BLOCKED):
        return Decision(BLOCK, "فعل في قائمة المنع الصريحة")
    if _name_has(action.name, DESTRUCTIVE_HINTS) and not action.reversible:
        return Decision(BLOCK, "فعل مُدمّر غير قابل للتراجع")
    if action.external:
        return Decision(CONFIRM, "له أثر خارج النظام")
    if not action.reversible:
        return Decision(CONFIRM, "غير قابل للتراجع")
    if action.risk in ("medium", "high"):
        return Decision(CONFIRM, "درجة خطورة تستوجب تأكيدًا")
    return Decision(AUTO, "محلي وقابل للتراجع")


def authorize(
    action: Action, *, confirmed: bool = False, mode: str = "guarded"
) -> tuple[bool, Decision]:
    decision = decide(action, mode)
    if decision.decision == AUTO:
        return True, decision
    if decision.decision == CONFIRM:
        return bool(confirmed), decision
    return False, decision
