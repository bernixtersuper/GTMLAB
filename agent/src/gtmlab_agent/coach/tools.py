"""Coach tools (design §4.2). Each gets the server-side ctx; the model never sees or sets it."""

import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from gtmlab_agent.checkpoints import list_for_team
from gtmlab_agent.db import scoped_tx
from gtmlab_agent.decisions import DECISION_TOOL_SCHEMA
from gtmlab_agent.submissions import SUBMISSION_TOOL_SCHEMA

if TYPE_CHECKING:
    from gtmlab_agent.coach.graph import CoachDeps

ToolFn = Callable[["CoachDeps", dict[str, Any]], Awaitable[Any]]


@dataclass(frozen=True)
class Tool:
    schema: dict[str, Any]
    fn: ToolFn | None  # None: a confirm tool, handled by the confirm node (interrupt, then write)


async def _list_checkpoints(deps: "CoachDeps", args: dict[str, Any]) -> Any:
    assert deps.ctx.team_id
    async with scoped_tx(deps.pool, deps.ctx) as conn:
        return await list_for_team(conn, deps.ctx.team_id, deps.now())


# Fixed order: the tool list is part of the cached prefix (design §7).
TOOLS: dict[str, Tool] = {
    "list_checkpoints": Tool(
        {
            "name": "list_checkpoints",
            "description": (
                "Lista los checkpoints de la noche con entregables, hora límite, minutos que "
                "faltan y el estado de este equipo (pendiente, entregado, aprobado, a mejorar, "
                "rechazado)."
            ),
            "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
        },
        _list_checkpoints,
    ),
    "log_decision": Tool(DECISION_TOOL_SCHEMA, None),
    "draft_submission": Tool(SUBMISSION_TOOL_SCHEMA, None),
}

CONFIRM_TOOLS = {name for name, t in TOOLS.items() if t.fn is None}

TOOL_SCHEMAS = [t.schema for t in TOOLS.values()]


def render(result: Any) -> str:
    return json.dumps(result, ensure_ascii=False, default=str)
