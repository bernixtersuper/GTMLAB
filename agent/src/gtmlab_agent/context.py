from dataclasses import dataclass
from typing import Literal

Role = Literal["team", "mentor", "juror", "organizer", "system"]


@dataclass(frozen=True)
class Ctx:
    """Who is acting. Built from the verified JWT (design §2), never from a request body or model output.

    `system` is the service acting on its own (assessor, brief), never granted to a token.
    """

    role: Role
    team_id: str | None
    actor_id: str

    def __post_init__(self) -> None:
        if self.role == "team" and not self.team_id:
            raise ValueError("a team ctx needs a team_id")
