from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Overview(BaseModel):
    """Lecturer-editable fields of an arm. Every field optional: only the ones sent are changed."""

    model_config = ConfigDict(extra='forbid')
    title: str | None = Field(None, max_length=120)
    desc: str | None = Field(None, max_length=1000)
    notes: str | None = Field(None, max_length=2000)
    arm_side: Literal['left', 'right', 'unknown'] | None = None
    difficulty: Literal['easy', 'medium', 'hard', 'unrated'] | None = None
    palpation_checked: bool | None = None


class GenerateRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    capture_id: str = Field(pattern=r'^[0-9a-f]{32}$')
    real: bool = False
    confirm: str = ''
    overview: Overview = Overview()
