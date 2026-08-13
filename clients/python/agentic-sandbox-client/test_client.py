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

"""Compatibility wrapper that runs the unified Python SDK E2E suite.

The pytest suite at test/e2e/clients/python/ is the single source of
truth for SDK behavioral tests. This script preserves the historical
CLI surface so existing docs, helper scripts (notably
gateway-kind/run-test-kind.sh), and developer muscle memory keep
working. New invocations should prefer pytest directly:

    pytest test/e2e/clients/python --external-cluster --namespace=<ns>

See clients/python/agentic-sandbox-client/README.md#testing.
"""

import argparse
import pathlib
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(
        description="Run the Python SDK E2E suite against an existing cluster."
    )
    parser.add_argument(
        "--warmpool-name",
        default="python-sandbox-pool",
        help="The name of the sandbox warm pool to use for the test.",
    )
    parser.add_argument(
        "--gateway-name",
        default=None,
        help="The name of the Gateway resource. If omitted, defaults to local port-forward mode.",
    )
    parser.add_argument(
        "--api-url",
        default=None,
        help="Direct URL to router (e.g. http://localhost:8080). If set, runs in direct mode.",
    )
    parser.add_argument(
        "--namespace",
        default="default",
        help="Namespace to create sandboxes in.",
    )
    parser.add_argument(
        "--server-port",
        type=int,
        default=8888,
        help="Port the sandbox container listens on.",
    )
    parser.add_argument(
        "--router-namespace",
        default="default",
        help="Namespace where the Router service resides.",
    )
    parser.add_argument(
        "--enable-tracing",
        action="store_true",
        help="Enable OpenTelemetry tracing in the agentic-sandbox-client.",
    )
    args = parser.parse_args()

    repo_root = pathlib.Path(__file__).resolve().parents[3]
    cmd = [
        sys.executable,
        "-m",
        "pytest",
        "-v",
        str(repo_root / "test" / "e2e" / "clients" / "python"),
        "--external-cluster",
        f"--warmpool-name={args.warmpool_name}",
        f"--namespace={args.namespace}",
        f"--server-port={args.server_port}",
        f"--router-namespace={args.router_namespace}",
    ]
    if args.gateway_name:
        cmd.extend(["--mode=gateway", f"--gateway-name={args.gateway_name}"])
    elif args.api_url:
        cmd.extend(["--mode=direct", f"--api-url={args.api_url}"])
    if args.enable_tracing:
        cmd.append("--enable-tracing")

    sys.exit(subprocess.run(cmd, cwd=repo_root).returncode)


if __name__ == "__main__":
    main()
