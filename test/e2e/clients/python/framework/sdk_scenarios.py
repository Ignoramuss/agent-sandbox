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


def run_sdk_tests(sandbox):
    """Runs basic SDK operations to validate functionality"""
    status, _ = sandbox.status()
    assert status == "SandboxReady", f"Expected 'SandboxReady', got {status!r}"

    # Test execution
    result = sandbox.commands.run("echo 'Hello from SDK'")
    print(f"Run result: {result}")
    assert result.stdout == "Hello from SDK\n", f"Unexpected stdout: {result.stdout}"
    assert result.stderr == "", f"Unexpected stderr: {result.stderr}"
    assert result.exit_code == 0, f"Unexpected exit code: {result.exit_code}"

    # Test File Write / Read
    file_content = "This is a test file."
    file_path = "test.txt"  # Relative path inside the sandbox
    print(f"Writing content to '{file_path}'...")
    sandbox.files.write(file_path, file_content)

    print(f"Reading content from '{file_path}'...")
    read_content = sandbox.files.read(file_path).decode("utf-8")
    print(f"Read content: '{read_content}'")
    assert read_content == file_content, f"File content mismatch: {read_content}"

    # Test file existence checks and listing with size verification
    assert sandbox.files.exists(file_path), f"Expected '{file_path}' to exist"
    assert not sandbox.files.exists(
        "non_existent_file.txt"
    ), "Expected 'non_existent_file.txt' not to exist"

    listed = sandbox.files.list(".")
    entry = next((f for f in listed if f.name == file_path), None)
    assert entry is not None, f"Expected '{file_path}' in {[f.name for f in listed]}"
    assert entry.size == len(file_content), (
        f"Expected size {len(file_content)}, got {entry.size}"
    )
