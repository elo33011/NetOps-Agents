"""Start the simulated devices once for the whole test run (unless `make sim` already has)."""
import socket
import subprocess
import sys
import time

import pytest

from labtest import ROOT, change


def port_open(port):
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) == 0


@pytest.fixture(scope="session", autouse=True)
def simulator():
    process = None
    if not port_open(2201):
        process = subprocess.Popen([sys.executable, str(ROOT / "simulator" / "device_sim.py")],
                                   stdout=subprocess.DEVNULL)
        for _ in range(50):
            if port_open(2203):
                break
            time.sleep(0.1)
    change("reset")
    yield
    change("reset")
    if process:
        process.terminate()
