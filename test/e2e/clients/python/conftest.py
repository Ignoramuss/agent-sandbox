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

from test.e2e.clients.python.framework import manifests
from test.e2e.clients.python.framework.connection import (
    MODE_GATEWAY,
    MODE_LOCAL_TUNNEL,
    VALID_MODES,
    build_connection_config,
)
from test.e2e.clients.python.framework.context import TestContext

import pytest
from k8s_agent_sandbox import SandboxClient
from k8s_agent_sandbox.models import SandboxTracerConfig


def pytest_configure(config):
    """Registers custom markers so pytest does not warn on @pytest.mark.slow"""
    config.addinivalue_line(
        "markers",
        "slow: tests that take over ~30s (e.g. subprocess-based atexit verification)",
    )


def pytest_addoption(parser):
    """Registers CLI flags so the suite can run against a pre-provisioned cluster"""
    group = parser.getgroup("agent-sandbox")
    group.addoption(
        "--external-cluster",
        action="store_true",
        default=False,
        help="Skip provisioning fixtures; assume the cluster is already set up.",
    )
    group.addoption(
        "--mode",
        default=None,
        choices=list(VALID_MODES),
        help="Force a specific SandboxClient connection mode.",
    )
    group.addoption(
        "--warmpool-name",
        default="python-sandbox-pool",
        help="Existing SandboxWarmPool name (used with --external-cluster).",
    )
    group.addoption(
        "--gateway-name",
        default=None,
        help="Gateway resource name (used when --mode=gateway).",
    )
    group.addoption(
        "--api-url",
        default=None,
        help="Direct router URL (used when --mode=direct).",
    )
    group.addoption(
        "--router-namespace",
        default="default",
        help="Namespace of the router Service (used with --external-cluster).",
    )
    group.addoption(
        "--namespace",
        default=None,
        help="Namespace to use instead of creating a temp one (with --external-cluster).",
    )
    group.addoption(
        "--server-port",
        type=int,
        default=8888,
        help="Port the sandbox container listens on.",
    )
    group.addoption(
        "--enable-tracing",
        action="store_true",
        default=False,
        help="Enable OpenTelemetry tracing on the SandboxClient.",
    )


def _external(request):
    return request.config.getoption("--external-cluster")


@pytest.fixture(scope="module")
def tc():
    """Provides the required kubernetes api for E2E tests"""
    context = TestContext()
    yield context


@pytest.fixture(scope="function")
def temp_namespace(request, tc):
    """Creates a temporary namespace, or yields the user-supplied one in external mode"""
    if _external(request):
        yield request.config.getoption("--namespace") or "default"
        return
    namespace = tc.create_temp_namespace(prefix="py-sdk-e2e-")
    yield namespace
    tc.delete_namespace(namespace)


@pytest.fixture(scope="function")
def deploy_router(request, tc, temp_namespace):
    """Deploys the sandbox router; a no-op when --external-cluster is set"""
    if _external(request):
        return
    image_tag = manifests.get_image_tag()
    image_prefix = manifests.get_image_prefix()
    print(f"Using router image: {image_prefix}sandbox-router:{image_tag}")

    manifest = manifests.load_router_manifest(image_prefix, image_tag)

    print(f"Applying router manifest to namespace: {temp_namespace}")
    tc.apply_manifest_text(manifest, namespace=temp_namespace)

    print("Waiting for router deployment to be ready...")
    tc.wait_for_deployment_ready(
        manifests.ROUTER_DEPLOYMENT_NAME, namespace=temp_namespace
    )


@pytest.fixture(scope="function")
def deploy_gateway(request, tc, temp_namespace):
    """Deploys the sandbox gateway; a no-op when --external-cluster is set"""
    if _external(request):
        return
    print(f"Applying gateway manifest to namespace: {temp_namespace}")
    tc.apply_manifest_text(manifests.load_gateway_manifest(), namespace=temp_namespace)
    print("Waiting for gateway to get an address...")
    tc.wait_for_gateway_address(manifests.GATEWAY_NAME, namespace=temp_namespace)


@pytest.fixture(scope="function")
def sandbox_template(request, tc, temp_namespace):
    """Deploys the sandbox template and returns its name; a no-op when --external-cluster is set"""
    if _external(request):
        return None
    manifest = manifests.load_template_manifest(
        manifests.get_image_prefix(), manifests.get_image_tag()
    )
    tc.apply_manifest_text(manifest, namespace=temp_namespace)
    return manifests.TEMPLATE_NAME


@pytest.fixture(scope="function")
def sandbox_warmpool(request, tc, temp_namespace, sandbox_template):
    """Deploys the sandbox warmpool and returns its name; --warmpool-name in external mode"""
    if _external(request):
        return request.config.getoption("--warmpool-name")
    tc.apply_manifest_text(manifests.load_warmpool_manifest(), namespace=temp_namespace)
    print("Warmpool manifest applied.")

    tc.wait_for_warmpool_ready(manifests.WARMPOOL_NAME, namespace=temp_namespace)
    print("Warmpool is ready.")
    return manifests.WARMPOOL_NAME


@pytest.fixture(scope="function")
def sandbox_coldpool(request, tc, temp_namespace, sandbox_template):
    """Deploys a zero-replica warmpool for cold start tests; --warmpool-name in external mode"""
    if _external(request):
        return request.config.getoption("--warmpool-name")
    manifest = manifests.build_coldpool_manifest(sandbox_template)
    tc.apply_manifest_text(manifest, namespace=temp_namespace)
    print("Coldpool manifest applied.")
    return manifests.COLDPOOL_NAME


@pytest.fixture(scope="function")
def connection_config(request, temp_namespace):
    """Builds the SandboxClient connection config for the selected mode.

    When provisioning, defaults to local-tunnel against the router in the test
    namespace, or to gateway mode when the test deploys a gateway. In external
    mode the whole run uses one mode (local-tunnel unless --mode says
    otherwise), matching how the standalone script behaved. --mode overrides
    both.
    """
    external = _external(request)
    mode = request.config.getoption("--mode")
    if mode is None:
        if not external and "deploy_gateway" in request.fixturenames:
            mode = MODE_GATEWAY
        else:
            mode = MODE_LOCAL_TUNNEL
    return build_connection_config(
        mode,
        gateway_name=request.config.getoption("--gateway-name")
        or manifests.GATEWAY_NAME,
        gateway_namespace=None if external else temp_namespace,
        api_url=request.config.getoption("--api-url"),
        router_namespace=request.config.getoption("--router-namespace")
        if external
        else temp_namespace,
        server_port=request.config.getoption("--server-port"),
    )


@pytest.fixture(scope="function")
def tracer_config(request):
    """Builds a SandboxTracerConfig when --enable-tracing is set, else None"""
    if not request.config.getoption("--enable-tracing"):
        return None
    return SandboxTracerConfig(
        enable_tracing=True,
        trace_service_name="sandbox-client-test",
    )


@pytest.fixture(scope="function")
def client(connection_config, tracer_config):
    """Yields a SandboxClient and deletes all its sandboxes afterwards"""
    kwargs = {"connection_config": connection_config}
    if tracer_config is not None:
        kwargs["tracer_config"] = tracer_config
    sandbox_client = SandboxClient(**kwargs)
    try:
        yield sandbox_client
    finally:
        sandbox_client.delete_all()
