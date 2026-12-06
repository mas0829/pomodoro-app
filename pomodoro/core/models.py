from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Dict, Optional


@dataclass
class TaskRecord:
    id: int
    title: str
    notes: str
    task_date: str
    priority: int
    status: str
    estimated_pomodoros: int
    completed_pomodoros: int
    postpone_count: int
    parent_task_id: Optional[int]
    created_at: str
    updated_at: str
    completed_at: Optional[str] = None
    deleted_at: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class PomodoroLogRecord:
    id: int
    task_id: Optional[int]
    planned_minutes: int
    actual_minutes: int
    started_at: str
    ended_at: str
    status: str
    abort_reason: Optional[str] = None
    note: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class MemoryNoteRecord:
    id: int
    memory_type: str
    ref_date: str
    content: str
    created_at: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
