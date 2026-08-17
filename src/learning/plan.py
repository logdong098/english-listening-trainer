"""Build a small, repeatable daily learning loop.

The workflow follows the input -> output -> feedback -> transfer pattern:
listen first, dictate, review useful expressions, shadow, and retell.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class StudyTask:
    key: str
    label: str
    instruction: str
    activity: str


DAILY_TASKS = (
    StudyTask("listen", "先听一遍", "不看文字，先抓住主题和整体意思。", "listened"),
    StudyTask("dictate", "听写并检查", "分段听写，再用 /check 查看漏听和错听。", "dictated"),
    StudyTask("expressions", "复习高价值表达", "只挑 5-10 个准备主动使用的表达。", "reviewed"),
    StudyTask("shadowing", "跟读", "按意群跟读，模仿重音、节奏和连读。", "shadowed"),
    StudyTask("retell", "主动复述", "不用看原文，用自己的话说出核心内容。", "retold"),
)


def build_daily_plan(completed_activities: set[str]) -> list[dict]:
    """Return ordered tasks with completion state for a lesson."""
    return [
        {
            "key": task.key,
            "label": task.label,
            "instruction": task.instruction,
            "activity": task.activity,
            "done": task.activity in completed_activities,
        }
        for task in DAILY_TASKS
    ]


def next_task(plan: list[dict]) -> dict | None:
    """Return the first unfinished task, if any."""
    return next((task for task in plan if not task["done"]), None)
