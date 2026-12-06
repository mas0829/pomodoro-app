from __future__ import annotations

"""Legacy JSON TaskStore retained for backward compatibility.

v1.0+ uses SQLiteManager + TaskService / PomodoroService in storage/ and core/.
"""

import json
import uuid
from datetime import datetime
from pathlib import Path

DATA_PATH = Path.home() / ".workbuddy" / "pomodoro-data.json"


class TaskStore:
    def __init__(self, path=None):
        self._path = Path(path) if path else DATA_PATH
        self.tasks = []
        self.history = []
        self._load()

    def _load(self):
        if self._path.exists():
            try:
                data = json.loads(self._path.read_text(encoding="utf-8"))
                self.tasks = data.get("tasks", [])
                self.history = data.get("history", [])
            except (json.JSONDecodeError, OSError):
                self.tasks, self.history = [], []

    def save(self):
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(
            json.dumps(
                {"tasks": self.tasks, "history": self.history},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

    def add_task(self, title):
        task = {
            "id": uuid.uuid4().hex,
            "title": title,
            "done": False,
            "created_at": datetime.now().isoformat(timespec="seconds"),
        }
        self.tasks.append(task)
        self.save()
        return task

    def toggle_task(self, task_id):
        for task in self.tasks:
            if task["id"] == task_id:
                task["done"] = not task["done"]
                self.save()
                return task
        return None

    def remove_task(self, task_id):
        self.tasks = [t for t in self.tasks if t["id"] != task_id]
        self.save()

    def record_focus(self, task_id, task_title, minutes):
        record = {
            "id": uuid.uuid4().hex,
            "task_id": task_id,
            "task_title": task_title,
            "minutes": minutes,
            "finished_at": datetime.now().isoformat(timespec="seconds"),
        }
        self.history.append(record)
        self.save()
        return record
