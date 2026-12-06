"""Case quiz: everyone reads the cases; lecturers add, edit and delete them. Stored on the volume (cases.json).
A case with `arm` shows only on that arm's page; without it, on every arm."""

import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, model_validator

from . import auth, storage

TARGETS = Literal[
    'mcv',
    'cephalic',
    'basilic',
    'nerve',
    'artery',
    'puncture',
    'swelling',
    'iv',
    'area',
    'cross',
    'banner',
    'dim',
    'depth',
    'angle',
]


class Highlight(BaseModel):
    model_config = ConfigDict(extra='forbid')
    target: TARGETS
    label: str = Field('', max_length=160)
    color: Literal['grey', 'green', 'red', 'yellow', 'blue', 'purple'] | None = None
    style: Literal['pulse'] | None = None


class Case(BaseModel):
    model_config = ConfigDict(extra='forbid')
    question: str = Field(min_length=5, max_length=500)
    options: list[str] = Field(min_length=2, max_length=6)
    correct: int = Field(ge=0)
    explanation: str = Field(min_length=1, max_length=1500)
    highlight: list[Highlight] = Field(default=[], max_length=8)
    arm: str | None = Field(None, pattern=r'^arm-\d+$')  # None: shared by every arm

    @model_validator(mode='after')
    def check(self):
        if any(not o.strip() or len(o) > 300 for o in self.options):
            raise ValueError('options must be 1-300 characters')
        if self.correct >= len(self.options):
            raise ValueError('correct must point at an option')
        return self


def path():
    return storage.root() / 'cases.json'


def load() -> list[dict]:
    if not path().is_file():  # first run: start from the cases shipped in the repo
        path().write_text((storage.REPO / 'site' / 'cases.json').read_text(encoding='utf-8'), encoding='utf-8')
    return json.loads(path().read_text(encoding='utf-8'))


def save(cases: list[dict]) -> None:
    tmp = path().with_suffix('.tmp')
    tmp.write_text(json.dumps(cases, indent=1, ensure_ascii=False), encoding='utf-8')
    tmp.replace(path())


public = APIRouter()
router = APIRouter(dependencies=[Depends(auth.require_team)])


@public.get('/cases.json')
def list_cases():
    return JSONResponse(load())


def find(cases: list[dict], case_id: int) -> int:
    for i, c in enumerate(cases):
        if c['id'] == case_id:
            return i
    raise HTTPException(404)


@router.post('/api/cases', status_code=201)
def add_case(case: Case):
    cases = load()
    new = {'id': max((c['id'] for c in cases), default=0) + 1, **case.model_dump(exclude_none=True)}
    if len(cases) >= 200:
        raise HTTPException(409, 'The quiz already has 200 cases.')
    save([*cases, new])
    storage.audit('case add', str(new['id']))
    return new


@router.put('/api/cases/{case_id}')
def edit_case(case_id: int, case: Case):
    cases = load()
    i = find(cases, case_id)
    cases[i] = {'id': case_id, **case.model_dump(exclude_none=True)}
    save(cases)
    storage.audit('case edit', str(case_id))
    return cases[i]


@router.delete('/api/cases/{case_id}', status_code=204)
def delete_case(case_id: int):
    cases = load()
    del cases[find(cases, case_id)]
    save(cases)
    storage.audit('case delete', str(case_id))
