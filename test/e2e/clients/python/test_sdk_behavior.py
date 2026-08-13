# Copyright 2025 The Kubernetes Authors.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import subprocess
import sys
import time
from unittest.mock import MagicMock

from test.e2e.clients.python.framework.connection import config_to_constructor_str

import pytest
from k8s_agent_sandbox import SandboxWarmPoolNotFoundError
from k8s_agent_sandbox.models import ExecutionResult

DELETION_POLL_TIMEOUT_SECONDS = 60
DELETION_POLL_INTERVAL_SECONDS = 2


def _wait_for_sandbox_deleted(client, claim_name, namespace):
    """Polls get_sandbox until it reports the sandbox is gone, up to the timeout"""
    start = time.monotonic()
    while True:
        try:
            client.get_sandbox(claim_name, namespace=namespace)
        except RuntimeError as e:
            assert "not found" in str(e), f"Unexpected RuntimeError: {e}"
            return
        if time.monotonic() - start > DELETION_POLL_TIMEOUT_SECONDS:
            raise AssertionError(
                f"Sandbox {claim_name} was not deleted within {DELETION_POLL_TIMEOUT_SECONDS}s"
            )
        time.sleep(DELETION_POLL_INTERVAL_SECONDS)


def test_creation_get_list_and_reattach(
    deploy_router, sandbox_coldpool, client, temp_namespace
):
    """Verifies multi-sandbox creation, list_active_sandboxes, and that get_sandbox returns the cached instance."""
    sandbox = client.create_sandbox(warmpool=sandbox_coldpool, namespace=temp_namespace)
    sandbox2 = client.create_sandbox(
        warmpool=sandbox_coldpool, namespace=temp_namespace
    )

    active = client.list_active_sandboxes()
    assert (sandbox.namespace, sandbox.claim_name) in active
    assert (sandbox2.namespace, sandbox2.claim_name) in active

    reattached = client.get_sandbox(sandbox.claim_name, namespace=temp_namespace)
    assert sandbox is reattached, "get_sandbox should return the cached instance"
    assert sandbox.connector.session is reattached.connector.session

    result = reattached.commands.run("echo 'Re-attached'")
    assert result.exit_code == 0
    assert result.stdout.strip() == "Re-attached"


def test_termination_and_delete_all(
    deploy_router, sandbox_coldpool, client, temp_namespace
):
    """Verifies terminate() removes a sandbox and delete_all() tears down the client's registry."""
    sandbox = client.create_sandbox(warmpool=sandbox_coldpool, namespace=temp_namespace)
    sandbox2 = client.create_sandbox(
        warmpool=sandbox_coldpool, namespace=temp_namespace
    )

    sandbox.terminate()
    _wait_for_sandbox_deleted(client, sandbox.claim_name, temp_namespace)

    status, _ = sandbox.status()
    assert status == "SandboxNotFound", f"Expected 'SandboxNotFound', got {status!r}"

    assert (sandbox2.namespace, sandbox2.claim_name) in client.list_active_sandboxes()

    client.delete_all()

    assert len(client.list_active_sandboxes()) == 0
    assert not sandbox2.is_active
    assert sandbox2.commands is None
    assert sandbox2.files is None

    _wait_for_sandbox_deleted(client, sandbox2.claim_name, temp_namespace)


def test_wrong_warmpool_name_raises(client, temp_namespace):
    """create_sandbox with an unknown warm pool name raises SandboxWarmPoolNotFoundError."""
    with pytest.raises(SandboxWarmPoolNotFoundError):
        client.create_sandbox(
            warmpool="this-warmpool-does-not-exist-123",
            namespace=temp_namespace,
        )


def test_explicit_close_connection_and_persistence(
    deploy_router, sandbox_coldpool, client, temp_namespace
):
    """close_connection() deactivates the handle but the sandbox persists; get_sandbox re-attaches with a fresh session."""
    sandbox = client.create_sandbox(warmpool=sandbox_coldpool, namespace=temp_namespace)
    claim = sandbox.claim_name

    sandbox.close_connection()
    assert not sandbox.is_active, "Sandbox should be inactive after close_connection()"
    assert (temp_namespace, claim) not in client.list_active_sandboxes()

    reattached = client.get_sandbox(claim, namespace=temp_namespace)
    assert reattached.is_active, "Reattached sandbox should be active"
    assert (temp_namespace, claim) in client.list_active_sandboxes()
    assert sandbox is not reattached, "Re-attach after close_connection must yield a new Sandbox object"
    assert (
        sandbox.connector.session is not reattached.connector.session
    ), "Re-attach must create a new requests.Session"

    reattached.terminate()


def test_pydantic_validation_defaults_and_invalid_types(
    deploy_router, sandbox_coldpool, client, temp_namespace, monkeypatch
):
    """Empty server responses fall back to ExecutionResult defaults; malformed FileEntry entries raise RuntimeError."""
    sandbox = client.create_sandbox(warmpool=sandbox_coldpool, namespace=temp_namespace)

    mock_response = MagicMock()
    mock_response.json.return_value = {}
    monkeypatch.setattr(
        sandbox.connector, "send_request", MagicMock(return_value=mock_response)
    )

    result = sandbox.commands.run("echo test")
    assert isinstance(result, ExecutionResult)
    assert result.exit_code == -1
    assert result.stdout == ""

    mock_response.json.return_value = [
        {
            "name": "bad_file",
            "size": 100,
            "type": "invalid_type",
            "mod_time": 12345.6,
        }
    ]
    with pytest.raises(RuntimeError, match="Server returned invalid file entry format"):
        sandbox.files.list(".")


@pytest.mark.slow
def test_client_cleanup_flag_subprocess(
    deploy_router, sandbox_coldpool, connection_config, client, temp_namespace
):
    """cleanup=True deletes the sandbox via atexit when the process exits; cleanup=False persists it."""
    conn_code = config_to_constructor_str(connection_config)

    script = (
        "import sys\n"
        "from k8s_agent_sandbox import SandboxClient\n"
        "from k8s_agent_sandbox.models import (\n"
        "    SandboxDirectConnectionConfig,\n"
        "    SandboxGatewayConnectionConfig,\n"
        "    SandboxLocalTunnelConnectionConfig,\n"
        ")\n"
        "cleanup_flag = sys.argv[1] == 'True'\n"
        f"sub_client = SandboxClient(connection_config={conn_code}, cleanup=cleanup_flag)\n"
        f"sb = sub_client.create_sandbox(warmpool={sandbox_coldpool!r}, namespace={temp_namespace!r})\n"
        "print(f'CLAIM_NAME:{sb.claim_name}')\n"
    )

    def _spawn_and_get_claim(cleanup_flag_value):
        result = subprocess.run(
            [sys.executable, "-c", script, cleanup_flag_value],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            raise AssertionError(
                f"Subprocess failed:\nstdout: {result.stdout}\nstderr: {result.stderr}"
            )
        for line in result.stdout.splitlines():
            if line.startswith("CLAIM_NAME:"):
                return line.split("CLAIM_NAME:", 1)[1].strip()
        raise AssertionError(
            f"Subprocess emitted no CLAIM_NAME.\nstdout: {result.stdout}\nstderr: {result.stderr}"
        )

    claim_with_cleanup = _spawn_and_get_claim("True")
    _wait_for_sandbox_deleted(client, claim_with_cleanup, temp_namespace)

    claim_without_cleanup = _spawn_and_get_claim("False")
    persisted = client.get_sandbox(claim_without_cleanup, namespace=temp_namespace)
    assert persisted.is_active, f"Sandbox {claim_without_cleanup} should still be active"
    persisted.terminate()
