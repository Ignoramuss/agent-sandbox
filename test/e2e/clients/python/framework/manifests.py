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

import os

# Paths are relative to the repo root, which is the working directory the
# suite runs from (see dev/tools/test-e2e).
TEST_MANIFESTS_DIR = "test/e2e/clients/python/test_manifests"
TEMPLATE_YAML_PATH = os.path.join(TEST_MANIFESTS_DIR, "sandbox_template.yaml")
WARMPOOL_YAML_PATH = os.path.join(TEST_MANIFESTS_DIR, "sandbox_warmpool.yaml")

ROUTER_YAML_PATH = (
    "clients/python/agentic-sandbox-client/sandbox-router/sandbox_router.yaml"
)
GATEWAY_YAML_PATH = (
    "clients/python/agentic-sandbox-client/gateway-kind/gateway-kind.yaml"
)

TEMPLATE_NAME = "python-sdk-test-template"
WARMPOOL_NAME = "python-sdk-warmpool"
COLDPOOL_NAME = "python-sdk-coldpool"
ROUTER_DEPLOYMENT_NAME = "sandbox-router-deployment"
GATEWAY_NAME = "kind-gateway"


def get_image_tag(env_var="IMAGE_TAG", default="latest"):
    """Retrieves the image tag from environment variable or returns default"""
    return os.environ.get(env_var, default)


def get_image_prefix(env_var="IMAGE_PREFIX", default="kind.local/"):
    """Retrieves the image prefix from environment variable or returns default"""
    return os.environ.get(env_var, default)


def load_router_manifest(image_prefix, image_tag):
    """Reads the router manifest with the image substituted"""
    router_image = f"{image_prefix}sandbox-router:{image_tag}"
    with open(ROUTER_YAML_PATH, "r") as f:
        manifest = f.read().replace("${ROUTER_IMAGE}", router_image)
    # Enable unauthenticated mode for local E2E test execution
    return manifest.replace('value: "false"', 'value: "true"')


def load_gateway_manifest():
    """Reads the gateway manifest"""
    with open(GATEWAY_YAML_PATH, "r") as f:
        return f.read()


def load_template_manifest(image_prefix, image_tag):
    """Reads the sandbox-template manifest with image placeholders substituted"""
    with open(TEMPLATE_YAML_PATH, "r") as f:
        return f.read().format(image_prefix=image_prefix, image_tag=image_tag)


def load_warmpool_manifest():
    """Reads the warmpool manifest"""
    with open(WARMPOOL_YAML_PATH, "r") as f:
        return f.read()


def build_coldpool_manifest(template_name):
    """Builds a zero-replica warmpool manifest for cold start tests"""
    return f"""apiVersion: extensions.agents.x-k8s.io/v1beta1
kind: SandboxWarmPool
metadata:
  name: {COLDPOOL_NAME}
spec:
  replicas: 0
  sandboxTemplateRef:
    name: {template_name}
"""
