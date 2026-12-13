"""Isolated code execution.

User code is never imported or evaluated inside the API process. The Docker
runner starts a throwaway container with no network, no host mounts, a
read-only root filesystem, dropped capabilities and hard CPU/memory/time
limits. When Docker is not explicitly enabled, execution is unavailable.
"""
from __future__ import annotations

import asyncio
import io
import logging
import tarfile
from dataclasses import dataclass

from app.core.config import get_settings

logger = logging.getLogger(__name__)

SUPPORTED_LANGUAGES = {"python", "javascript", "typescript", "java", "cpp", "go"}
MAX_CODE_BYTES = 64 * 1024
MAX_OUTPUT_BYTES = 64 * 1024

# Fixed container images and run commands. The submitted code is written to a
# file inside the container; it is never interpolated into a shell command.
LANGUAGE_CONFIG = {
    "python": {
        "image": "python:3.12-slim",
        "filename": "main.py",
        "run": "python main.py < input.txt",
    },
    "javascript": {
        "image": "node:22-slim",
        "filename": "main.js",
        "run": "node main.js < input.txt",
    },
    "typescript": {
        "image": "denoland/deno:2.1.4",
        "filename": "main.ts",
        "run": "deno run --no-prompt main.ts < input.txt",
    },
    "java": {
        "image": "eclipse-temurin:21-jdk",
        "filename": "Main.java",
        "run": "javac Main.java && java Main < input.txt",
    },
    "cpp": {
        "image": "gcc:14",
        "filename": "main.cpp",
        "run": "g++ -O2 -std=c++20 -o program main.cpp && ./program < input.txt",
    },
    "go": {
        "image": "golang:1.23",
        "filename": "main.go",
        "run": "go run main.go < input.txt",
    },
}


class SandboxUnavailable(RuntimeError):
    pass


class SandboxRejected(ValueError):
    pass


@dataclass
class SandboxResult:
    stdout: str
    stderr: str
    exit_code: int
    timed_out: bool = False
    output_truncated: bool = False

    @property
    def ok(self) -> bool:
        return self.exit_code == 0 and not self.timed_out


def _build_archive(language: str, code: str, stdin_data: str) -> bytes:
    config = LANGUAGE_CONFIG[language]
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as archive:
        for name, content, mode in (
            (config["filename"], code, 0o644),
            ("input.txt", stdin_data, 0o644),
            ("run.sh", config["run"] + "\n", 0o755),
        ):
            data = content.encode("utf-8")
            info = tarfile.TarInfo(name=name)
            info.size = len(data)
            info.mode = mode
            info.uid = 65534
            info.gid = 65534
            archive.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


class DockerSandbox:
    async def run(self, *, language: str, code: str, stdin_data: str = "",
                  timeout_seconds: int | None = None) -> SandboxResult:
        settings = get_settings()
        if not settings.CODING_SANDBOX_ENABLED:
            raise SandboxUnavailable("Code execution is not enabled on this deployment.")
        if language not in SUPPORTED_LANGUAGES:
            raise SandboxRejected("Unsupported language.")
        code_bytes = code.encode("utf-8")
        if not code_bytes or len(code_bytes) > MAX_CODE_BYTES:
            raise SandboxRejected("Code must be between 1 byte and 64 KiB.")
        if len(stdin_data.encode("utf-8")) > MAX_CODE_BYTES:
            raise SandboxRejected("Program input is too large.")
        config = LANGUAGE_CONFIG[language]
        timeout = min(timeout_seconds or settings.CODING_EXECUTION_TIMEOUT_SECONDS, 30)
        archive = _build_archive(language, code, stdin_data)

        command = [
            "docker", "run", "--rm", "-i",
            "--network", "none",
            "--read-only",
            # /tmp must allow execution so compilers can run their output.
            "--tmpfs", "/tmp:rw,exec,nosuid,size=64m",
            "--memory", settings.CODING_MEMORY_LIMIT,
            "--memory-swap", settings.CODING_MEMORY_LIMIT,
            "--cpus", settings.CODING_CPU_LIMIT,
            "--pids-limit", "128",
            "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges",
            "--user", "65534:65534",
            "-e", "HOME=/tmp",
            config["image"],
            "sh", "-c", "mkdir -p /tmp/w && tar -xf - -C /tmp/w && cd /tmp/w && sh run.sh",
        ]
        try:
            process = await asyncio.create_subprocess_exec(
                *command,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
        except (FileNotFoundError, PermissionError) as exc:
            raise SandboxUnavailable("The code execution runtime is not installed.") from exc

        timed_out = False
        try:
            stdout, stderr = await asyncio.wait_for(process.communicate(input=archive), timeout=timeout)
        except asyncio.TimeoutError:
            timed_out = True
            process.kill()
            stdout, stderr = await process.communicate()
        truncated = len(stdout) > MAX_OUTPUT_BYTES or len(stderr) > MAX_OUTPUT_BYTES
        return SandboxResult(
            stdout=stdout[:MAX_OUTPUT_BYTES].decode("utf-8", "replace"),
            stderr=stderr[:MAX_OUTPUT_BYTES].decode("utf-8", "replace"),
            exit_code=process.returncode if process.returncode is not None else -1,
            timed_out=timed_out,
            output_truncated=truncated,
        )


_sandbox = DockerSandbox()


def get_sandbox() -> DockerSandbox:
    return _sandbox