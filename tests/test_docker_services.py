"""
Tests — Day 19: the container scripts, really executed
========================================================
test_docker_config.py reads the Docker files. Here we run what the
containers run (entrypoints, servers, health probes), without Docker.
"""

import json
import os
import re
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DOCKER = ROOT / "docker"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def call(method, url, body=None):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data=data, method=method)
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


class Launcher:
    """Runs a service through its entrypoint, as a container would."""

    def __init__(self, tmp_path):
        self._tmp = tmp_path
        self._started = []
        # The containers call "python"; not every computer has that name
        (tmp_path / "bin").mkdir()
        (tmp_path / "bin" / "python").symlink_to(sys.executable)

    def spawn(self, service, **env):
        port = free_port()
        process = subprocess.Popen(
            ["sh", "./entrypoint.sh"],
            cwd=DOCKER / service,
            env={
                **os.environ,
                "PATH": f"{self._tmp / 'bin'}:{os.environ['PATH']}",
                "PYTHONPATH": str(ROOT / "src"),
                "PYTHONUNBUFFERED": "1",
                "PYTHONDONTWRITEBYTECODE": "1",
                "SERVICE_HOST": "127.0.0.1",
                "SERVICE_PORT": str(port),
                "BANKCORE_DATABASE_URL": f"sqlite:///{self._tmp / 'accounts.db'}",
                **env,
            },
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            start_new_session=True,
        )
        self._started.append(process)
        return process, f"http://127.0.0.1:{port}"

    def start(self, service, **env):
        process, url = self.spawn(service, **env)
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if process.poll() is not None:
                pytest.fail(f"{service} stopped:\n{process.stdout.read()}")
            try:
                call("GET", f"{url}/health")
                return process, url
            except OSError:
                time.sleep(0.05)
        pytest.fail(f"{service} never answered")

    def stop_all(self):
        for process in self._started:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGKILL)
            process.wait()
            process.stdout.close()


@pytest.fixture
def launcher(tmp_path):
    launcher = Launcher(tmp_path)
    yield launcher
    launcher.stop_all()


@pytest.fixture
def accounts(launcher):
    return launcher.start("account-service")


def open_account(url, owner, deposit):
    return call("POST", f"{url}/accounts", {
        "owner_name": owner, "initial_deposit": deposit,
    })[1]["account_id"]


class TestStartAndStop:

    def test_transfers_start_once_accounts_answer(self, launcher, accounts):
        _, url = launcher.start("transaction-service", ACCOUNT_SERVICE_URL=accounts[1])
        assert call("GET", f"{url}/ready")[0] == 200

    def test_stop_signal_lets_the_server_finish(self, accounts):
        process, _ = accounts
        process.send_signal(signal.SIGTERM)
        output, _ = process.communicate(timeout=5)
        assert process.returncode == 0
        assert "Server stopped" in output

    def test_can_be_stopped_while_waiting_for_accounts(self, launcher):
        process, _ = launcher.spawn(
            "transaction-service", ACCOUNT_SERVICE_URL=f"http://127.0.0.1:{free_port()}"
        )
        while "attempt 1/" not in process.stdout.readline():
            pass
        process.send_signal(signal.SIGTERM)
        assert process.wait(timeout=5) == 143

    @pytest.mark.parametrize("service, port", [
        ("account-service", 8001), ("transaction-service", 8002),
    ])
    def test_dockerfile_probe_tells_open_from_closed(self, accounts, service, port):
        dockerfile = (DOCKER / service / "Dockerfile").read_text()
        command = json.loads(re.search(r"CMD (\[.*\])", dockerfile).group(1))
        probe = command[-1]
        assert f"localhost:{port}/" in probe

        def run(address):
            code = probe.replace(f"http://localhost:{port}", address)
            return subprocess.run([sys.executable, "-c", code], capture_output=True).returncode

        assert run(accounts[1]) == 0
        assert run(f"http://127.0.0.1:{free_port()}") != 0


class TestBankSurvivesARestart:

    def test_accounts_and_closures_are_kept(self, launcher, accounts):
        process, url = accounts
        alice = open_account(url, "Alice", 500)
        bob = open_account(url, "Bob", 0)
        movement = {"amount": -80.0, "operation_id": "op-1"}
        call("POST", f"{url}/accounts/{alice}/movements", movement)
        assert call("DELETE", f"{url}/accounts/{bob}")[0] == 200
        process.send_signal(signal.SIGTERM)
        process.wait(timeout=5)

        _, url = launcher.start("account-service")
        assert call("GET", f"{url}/accounts/{alice}")[1]["balance"] == 420.0
        assert call("GET", f"{url}/accounts/{bob}")[1]["status"] == "CLOSED"
        # The number of the movement is remembered too
        again = call("POST", f"{url}/accounts/{alice}/movements", movement)[1]
        assert (again["applied"], again["balance"]) == (False, 420.0)
        assert call("GET", f"{url}/accounts")[1]["count"] == 1


class TestObservability:

    def test_one_transfer_has_one_number_in_both_journals(self, launcher, accounts):
        a_process, a_url = accounts
        t_process, t_url = launcher.start("transaction-service", ACCOUNT_SERVICE_URL=a_url)
        alice, bob = open_account(a_url, "Alice", 500), open_account(a_url, "Bob", 200)
        call("POST", f"{t_url}/transfers", {
            "from_account_id": alice, "to_account_id": bob, "amount": 100,
        })
        assert call("GET", f"{t_url}/metrics")[1]["counters"]["transfers_total"] == 1

        outputs = []
        for process in (t_process, a_process):
            process.send_signal(signal.SIGTERM)
            outputs.append(process.communicate(timeout=5)[0])
        transfer = next(l for l in outputs[0].splitlines() if "POST /transfers" in l)
        number = re.search(r"trace=(\S+)", transfer).group(1)
        assert number != "-"
        assert outputs[1].count(f"trace={number} ") == 3


    def test_circuit_trips_when_accounts_are_gone(self, launcher, accounts):
        process, a_url = accounts
        _, t_url = launcher.start("transaction-service", ACCOUNT_SERVICE_URL=a_url)
        process.kill()
        process.wait()

        def withdraw():
            return call("POST", f"{t_url}/withdrawals", {"account_id": "A", "amount": 5})[1]["code"]

        assert withdraw() == "NEEDS_ATTENTION"   # was sent, no answer
        assert withdraw() == "CIRCUIT_OPEN"      # never left
        assert call("GET", f"{t_url}/metrics")[1]["gauges"]["account_circuit_open"] == 1


class TestRequests:

    def test_filters_reach_the_accounts(self, accounts):
        _, url = accounts
        open_account(url, "Alice", 500)
        open_account(url, "Bob Martin", 200)
        found = call("GET", f"{url}/accounts?owner=Bob%20Martin")[1]["accounts"]
        assert [a["owner_name"] for a in found] == ["Bob Martin"]

    def test_transfer_filter_and_configured_limit(self, launcher, accounts):
        a_url = accounts[1]
        _, t_url = launcher.start(
            "transaction-service", ACCOUNT_SERVICE_URL=a_url, BANKCORE_MAX_TRANSFER="150"
        )
        alice, bob = open_account(a_url, "Alice", 500), open_account(a_url, "Bob", 200)
        carol = open_account(a_url, "Carol", 0)

        def transfer(amount):
            return call("POST", f"{t_url}/transfers", {
                "from_account_id": alice, "to_account_id": bob, "amount": amount,
            })

        assert transfer(100)[0] == 200
        assert transfer(200)[0] == 422
        assert call("GET", f"{a_url}/accounts/{alice}")[1]["balance"] == 400.0
        assert call("GET", f"{t_url}/transactions?account_id={alice}")[1]["count"] == 1
        assert call("GET", f"{t_url}/transactions?account_id={carol}")[1]["count"] == 0
