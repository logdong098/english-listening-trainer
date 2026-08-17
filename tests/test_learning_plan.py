"""Tests for the daily input/output/review workflow."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.learning.plan import build_daily_plan, next_task


def test_plan_orders_input_before_output_and_review():
    plan = build_daily_plan(set())
    assert [task["key"] for task in plan] == [
        "listen", "dictate", "expressions", "shadowing", "retell"
    ]
    assert next_task(plan)["key"] == "listen"


def test_plan_marks_completed_activities():
    plan = build_daily_plan({"listened", "dictated"})
    assert plan[0]["done"] is True
    assert plan[1]["done"] is True
    assert next_task(plan)["key"] == "expressions"


def test_plan_has_no_next_task_when_complete():
    plan = build_daily_plan({"listened", "dictated", "reviewed", "shadowed", "retold"})
    assert next_task(plan) is None


if __name__ == "__main__":
    test_plan_orders_input_before_output_and_review()
    test_plan_marks_completed_activities()
    test_plan_has_no_next_task_when_complete()
    print("All learning plan tests passed")
