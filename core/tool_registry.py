"""Small, permission-scoped tools exposed to Kiemaen's model.

Only account-owned planner actions are enabled initially. No arbitrary code,
shell, file-system, messaging, or device commands are exposed through this
registry.
"""
from __future__ import annotations

from typing import Any


TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "create_task",
            "description": "Add a task to the signed-in user's Kiemaen planner when they ask you to remember or track an action.",
            "parameters": {
                "type": "object",
                "properties": {"title": {"type": "string", "minLength": 1, "maxLength": 240}},
                "required": ["title"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_tasks",
            "description": "List the signed-in user's pending and completed Kiemaen planner tasks.",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": [],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "complete_task",
            "description": "Mark one of the signed-in user's planner tasks as completed using its task ID.",
            "parameters": {
                "type": "object",
                "properties": {"task_id": {"type": "integer", "minimum": 1}},
                "required": ["task_id"],
                "additionalProperties": False,
            },
        },
    },
]


def execute_tool(name: str, arguments: Any, user_id: int) -> tuple[dict, bool]:
    """Execute an allowlisted tool. Return (safe result, did_mutate_state)."""
    if not isinstance(user_id, int) or isinstance(user_id, bool) or user_id <= 0:
        return {"ok": False, "error": "Sign in before using personal planner tools."}, False
    if not isinstance(arguments, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}, False

    if name == "create_task":
        if set(arguments) != {"title"} or not isinstance(arguments.get("title"), str):
            return {"ok": False, "error": "create_task requires only a string title."}, False
        title = " ".join(arguments["title"].split())
        if not title or len(title) > 240:
            return {"ok": False, "error": "Task titles must contain 1 to 240 characters."}, False
        from core.auth import add_task
        add_task(user_id, title)
        return {"ok": True, "message": f"Added to your planner: {title}"}, True

    if name == "list_tasks":
        if arguments:
            return {"ok": False, "error": "list_tasks takes no arguments."}, False
        from core.auth import get_tasks
        tasks = get_tasks(user_id)
        return {
            "ok": True,
            "tasks": [
                {"id": item["id"], "title": item["title"], "status": item["status"]}
                for item in tasks
            ],
        }, False

    if name == "complete_task":
        task_id = arguments.get("task_id")
        if set(arguments) != {"task_id"} or isinstance(task_id, bool) or not isinstance(task_id, int) or task_id <= 0:
            return {"ok": False, "error": "complete_task requires a positive integer task_id."}, False
        from core.auth import complete_task
        completed = complete_task(user_id, task_id)
        if not completed:
            return {"ok": False, "error": "That task was not found in your planner."}, False
        return {"ok": True, "message": f"Task {task_id} marked as completed."}, True

    return {"ok": False, "error": "This tool is not available."}, False
