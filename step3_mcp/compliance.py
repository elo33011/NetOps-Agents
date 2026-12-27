"""Deterministic compliance check: the same input always gives the same verdict."""
import re
from pathlib import Path

import yaml

from step2_runner import runner
from step2_runner.redact import redact

STANDARDS = yaml.safe_load(Path(__file__).with_name("standards.yml").read_text())


def check(device: str) -> dict:
    platform = runner.platform_of(device)
    rules = STANDARDS["rules"][platform]
    ntp = rules["ntp"]
    # Rules see the raw text (a community name is itself what is tested); evidence is redacted.
    response = runner.execute(device, ["show running-config", ntp["command"], "show version"])
    if not response["ok"]:
        return response
    config, ntp_output, version = (r["output"] for r in response["results"])
    checks = []
    for name, pattern in rules["forbidden"].items():
        found = re.search(pattern, config, re.M)
        checks.append({"rule": name, "ok": not found,
                       "evidence": redact(found.group(0)) if found else "not present"})
    for name, pattern in rules["required"].items():
        found = re.search(pattern, config, re.M)
        checks.append({"rule": name, "ok": bool(found),
                       "evidence": redact(found.group(0)) if found else "missing"})
    synced = re.search(ntp["synced"], ntp_output, re.M)
    checks.append({"rule": "Clock synchronised to NTP", "ok": bool(synced), "evidence": ntp_output.strip()[:200]})
    approved = STANDARDS["approved_versions"][platform]
    ok = any(re.search(p, version) for p in approved)
    line = next((l.strip() for l in version.splitlines() if re.search(r"(?i)version.*\d+\.\d+", l)), "version not found")
    checks.append({"rule": "Approved software version", "ok": ok, "evidence": line})
    return {"device": device, "platform": platform, "ok": True,
            "compliant": all(c["ok"] for c in checks), "checks": checks}
