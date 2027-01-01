"""Token analysis check: usage is counted correctly. No model is called."""
import json
import subprocess
import sys

import pytest

from labtest import ROOT
from step4_agents import prompts
from extension_token_usage import batch, caveman, compare, many_tools, meter, report, router


def usage(fresh, written, read):
    return {"input_tokens": fresh, "cache_creation_input_tokens": written, "cache_read_input_tokens": read}


def assistant(number, block, numbers):
    return {"type": "assistant", "message": {"id": f"msg{number}", "usage": numbers, "content": [block]}}


STREAM = "\n".join(json.dumps(e) for e in [
    {"type": "system", "subtype": "init", "model": "some-model"},
    # one request that shows up as two events: it must be counted once
    assistant(1, {"type": "tool_use", "name": "mcp__netops__list_devices"}, usage(2, 100, 900)),
    assistant(1, {"type": "tool_use", "name": "mcp__netops__run_show_commands"}, usage(2, 100, 900)),
    {"type": "user", "message": {"content": [{"type": "tool_result", "content": [{"type": "text", "text": "12345"}]}]}},
    assistant(2, {"type": "text", "text": "MTU"}, usage(2, 500, 1002)),
    {"type": "result", "result": "MTU mismatch", "total_cost_usd": 0.01, "duration_ms": 2400,
     "modelUsage": {"some-model": {"inputTokens": 4, "cacheCreationInputTokens": 600,
                                   "cacheReadInputTokens": 1902, "outputTokens": 50}}},
])


def test_usage_is_read_from_the_stream():
    used = meter.parse(STREAM)
    assert used["input_tokens"] == 4 + 600 + 1902
    assert used["output_tokens"] == 50
    assert used["requests"] == 2 and used["input_per_request"] == [1002, 1504]
    assert used["tool_calls"] == 2 and used["tool_result_chars"] == 5


def test_a_cheap_answer_that_misses_a_fault_is_not_counted_as_correct():
    must_find = {"MTU mismatch": "MTU", "VLAN 30 missing": "VLAN ?30|allowed vlan add 30"}
    assert compare.missed("It is the MTU.", must_find) == ["VLAN 30 missing"]
    assert compare.missed("MTU; add it with switchport trunk allowed vlan add 30", must_find) == []


def test_the_lean_agent_has_no_more_tools_than_the_original():
    assert prompts.tool_names("network-operator-lean") <= prompts.tool_names("network-operator")


def test_command_sizes_need_no_model():
    out = subprocess.run([sys.executable, "-m", "extension_token_usage.sizes"], cwd=ROOT,
                         capture_output=True, text=True, check=True).stdout
    assert "show running-config" in out and "everything" in out


def test_the_final_counts_of_a_request_replace_the_early_ones():
    def part(kind, **more):
        return {"type": "stream_event", "event": {"type": kind, **more}}

    stream = "\n".join(json.dumps(e) for e in [
        {"type": "system", "subtype": "init", "model": "claude-sonnet-5-6"},
        part("message_start", message={"id": "msg1"}),
        assistant(1, {"type": "text", "text": "MTU"}, usage(2, 100, 900) | {"output_tokens": 3}),
        part("message_delta", usage=usage(2, 100, 900) | {"output_tokens": 250}),
        {"type": "result", "result": "MTU", "total_cost_usd": 0.002994, "duration_ms": 1000,
         "modelUsage": {"m": {"inputTokens": 2, "cacheCreationInputTokens": 100,
                              "cacheReadInputTokens": 900, "outputTokens": 250}}},
    ])
    only = meter.parse(stream)["per_request"]
    assert len(only) == 1 and only[0]["output"] == 250
    assert only[0]["cost"] == pytest.approx(0.002994)  # each kind of token times its price


def test_a_wrong_answer_makes_each_right_one_dearer():
    runs = [{"cost_usd": 0.01, "missed": []}, {"cost_usd": 0.01, "missed": ["VLAN 30 missing"]}]
    assert report.per_correct(runs) == pytest.approx(0.02)
    assert report.per_correct([{"cost_usd": 0.01, "missed": ["x"]}]) is None


def test_measured_runs_leave_out_the_project_instructions():
    assert "claudeMdExcludes" in " ".join(meter.command("network-operator"))
    assert "claudeMdExcludes" not in " ".join(meter.command("network-operator", claude_md=True))


def test_every_route_names_a_level_and_a_priced_model():
    assert {q["level"] for q in router.PLAN["questions"]} <= set(router.LEVELS)
    assert all({"model", "effort", "meaning"} <= set(level) for level in router.LEVELS.values())


def test_the_caveman_texts_are_shorter_and_keep_the_limits():
    assert len(caveman.SHORT) < 0.6 * len(caveman.FULL) and "read-only" in caveman.SHORT
    terse = (report.HERE / "caveman" / "project-instructions.md").read_text()
    assert len(terse) < 0.7 * len((ROOT / "CLAUDE.md").read_text())
    assert "never say applied" in terse


def test_the_many_tools_are_all_read_only_show_commands():
    tools = many_tools.tools()
    assert len(tools) > 30 and all(command.startswith("show ") for _, command in tools.values())


def test_batching_asks_every_question_once():
    assert len(batch.RELATED) == 3 and len(batch.UNRELATED) == 2
