PY = .venv/bin/python
PYTHON ?= python3

setup:
	$(PYTHON) -m venv .venv
	.venv/bin/pip install -r requirements.txt
sim:
	$(PY) simulator/device_sim.py
reset:
	$(PY) simulator/apply_change.py reset

# One checkpoint per learning step
test1:
	$(PY) -m pytest -q step1_playbooks
test2:
	$(PY) -m pytest -q step2_runner
test3:
	$(PY) -m pytest -q step3_mcp
test4:
	$(PY) -m pytest -q step4_agents
test5:
	$(PY) -m pytest -q step5_orchestration
test6:
	$(PY) -m pytest -q step6_identity
# Extension and side analysis: optional, after the steps
test-a2a:
	$(PY) -m pytest -q extension_a2a
test-tokens:
	$(PY) -m pytest -q side_token_usage
test:
	$(PY) -m pytest -q step1_playbooks step2_runner step3_mcp step4_agents step5_orchestration step6_identity extension_a2a side_token_usage
