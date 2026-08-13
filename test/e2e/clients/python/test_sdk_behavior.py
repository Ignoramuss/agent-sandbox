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

import time

import pytest
from k8s_agent_sandbox import SandboxWarmPoolNotFoundError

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
