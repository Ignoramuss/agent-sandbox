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

from typing import Optional, Union

from k8s_agent_sandbox.models import (
    SandboxDirectConnectionConfig,
    SandboxGatewayConnectionConfig,
    SandboxLocalTunnelConnectionConfig,
)

MODE_LOCAL_TUNNEL = "local-tunnel"
MODE_GATEWAY = "gateway"
MODE_DIRECT = "direct"
VALID_MODES = (MODE_LOCAL_TUNNEL, MODE_GATEWAY, MODE_DIRECT)

ConnectionConfig = Union[
    SandboxDirectConnectionConfig,
    SandboxGatewayConnectionConfig,
    SandboxLocalTunnelConnectionConfig,
]


def build_connection_config(
    mode: str,
    *,
    gateway_name: Optional[str] = None,
    gateway_namespace: Optional[str] = None,
    api_url: Optional[str] = None,
    router_namespace: Optional[str] = None,
    server_port: int = 8888,
) -> ConnectionConfig:
    """Builds a SandboxClient connection config for the requested mode"""
    if mode == MODE_LOCAL_TUNNEL:
        kwargs = {"server_port": server_port}
        if router_namespace is not None:
            kwargs["router_namespace"] = router_namespace
        return SandboxLocalTunnelConnectionConfig(**kwargs)
    if mode == MODE_GATEWAY:
        kwargs = {"gateway_name": gateway_name, "server_port": server_port}
        if gateway_namespace is not None:
            kwargs["gateway_namespace"] = gateway_namespace
        return SandboxGatewayConnectionConfig(**kwargs)
    if mode == MODE_DIRECT:
        return SandboxDirectConnectionConfig(api_url=api_url, server_port=server_port)
    raise ValueError(f"unknown connection mode {mode!r}")
