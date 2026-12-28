"""Token analysis check: usage is counted correctly. No model is called."""
import json
import subprocess
import sys

from labtest import ROOT
from step4_agents import prompts
from extension_token_usage import compare, meter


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
