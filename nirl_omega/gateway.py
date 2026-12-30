"""Execution Gateway: the only sanctioned way to run a workload.

Safety model (read this before trusting it):

- Dry-run is the default. Nothing executes unless ``dry_run=False`` is set
  explicitly on the request.
- No arbitrary shell: the command must be an argv list whose executable is
  on an allowlist. String commands and shell metacharacters in any argument
  are rejected, and the process is spawned with ``shell=False``.
- Credential isolation: the child environment is built from a small
  allowlist; anything matching ``*_KEY`` / ``*_TOKEN`` / ``*_SECRET`` /
  ``*_PASSWORD`` (and every other non-allowlisted variable) is stripped.
  Stripped variable *names* are recorded in provenance, never values.
- Resource limits: a wall-clock timeout always applies; POSIX rlimits
  (CPU seconds, address space, file size, open files) are applied when
  requested and available.
- Network restriction is a recorded flag, NOT an enforced control: this
  gateway cannot block network syscalls. ``network_allowed=False`` is
  written into provenance so violations are auditable, nothing more.
- Process isolation here is NOT a complete sandbox. The child runs as the
  same OS user with the same filesystem access. Do not run untrusted code
  through this gateway and call it sandboxed; use a real sandbox (container,
  VM, seccomp/landlock policy) for that.
- Backends that do not exist here (gpu / cloud / hpc / quantum_simulator)
  return ``NOT_RUN`` honestly. They never fabricate output.
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field

try:
    import resource
except ImportError:  # non-POSIX platform
    resource = None  # type: ignore[assignment]

BACKENDS = ("local_cpu", "gpu", "cloud", "hpc", "quantum_simulator")
UNAVAILABLE_BACKENDS = ("gpu", "cloud", "hpc", "quantum_simulator")

# Executables that are shells/interpreters-of-strings are refused even if a
# caller puts them on the allowlist.
_SHELL_EXECUTABLES = {"sh", "bash", "zsh", "fish", "dash", "ksh", "csh",
                      "cmd", "cmd.exe", "powershell", "powershell.exe"}

_SHELL_METACHARACTERS = (";", "&", "|", "`", "$(", "${", ">", "<", "\n", "\r")

_ENV_ALLOWLIST = {"PATH", "LANG", "LC_ALL", "LC_CTYPE", "TZ", "HOME",
                  "TMPDIR", "SYSTEMROOT"}
_CREDENTIAL_PATTERN = re.compile(
    r"(_KEY|_TOKEN|_SECRET|_PASSWORD|_PASSWD|_CREDENTIAL|_AUTH)$", re.IGNORECASE)

ISOLATION_NOTE = ("process isolation only (argv allowlist, sanitized env, "
                  "rlimits, timeout); NOT a complete sandbox: same OS user, "
                  "same filesystem, network restriction recorded not enforced")


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


@dataclass
class WorkloadRequest:
    argv: list[str]
    backend: str = "local_cpu"
    dry_run: bool = True
    timeout_seconds: float = 30.0
    env: dict[str, str] | None = None
    network_allowed: bool = False
    cwd: str | None = None
    cpu_seconds_limit: int | None = None
    memory_limit_mb: int | None = None
    purpose: str = ""


@dataclass
class ExecutionResult:
    status: str  # DRY_RUN | COMPLETED | FAILED | TIMEOUT | CANCELLED | NOT_RUN
    executed: bool
    exit_code: int | None
    stdout: str
    stderr: str
    provenance: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"status": self.status, "executed": self.executed,
                "exit_code": self.exit_code, "stdout": self.stdout,
                "stderr": self.stderr, "provenance": self.provenance}


class ExecutionHandle:
    """A running local_cpu workload that can be cancelled or awaited."""

    def __init__(self, gateway: ExecutionGateway, request: WorkloadRequest,
                 proc: subprocess.Popen, provenance: dict, started: float):
        self._gateway = gateway
        self._request = request
        self._proc = proc
        self._provenance = provenance
        self._started = started
        self._cancelled = threading.Event()
        self._result: ExecutionResult | None = None

    @property
    def pid(self) -> int:
        return self._proc.pid

    def cancel(self) -> None:
        self._cancelled.set()
        if self._proc.poll() is None:
            self._proc.terminate()

    def wait(self, timeout: float | None = None) -> ExecutionResult:
        if self._result is not None:
            return self._result
        limit = self._request.timeout_seconds if timeout is None else timeout
        status = None
        try:
            stdout, stderr = self._proc.communicate(timeout=limit)
        except subprocess.TimeoutExpired:
            self._proc.kill()
            stdout, stderr = self._proc.communicate()
            status = "TIMEOUT"
        if status is None:
            status = "CANCELLED" if self._cancelled.is_set() else (
                "COMPLETED" if self._proc.returncode == 0 else "FAILED")
        provenance = dict(self._provenance)
        provenance.update({
            "finished_at": _now(),
            "duration_seconds": round(time.monotonic() - self._started, 3),
            "exit_code": self._proc.returncode,
            "status": status,
        })
        self._result = ExecutionResult(
            status=status, executed=True, exit_code=self._proc.returncode,
            stdout=stdout or "", stderr=stderr or "", provenance=provenance)
        return self._result


class ExecutionGateway:
    """Validates workloads, then runs them on local_cpu or refuses honestly.

    ``allowed_executables`` entries may be absolute paths or bare names
    (matched against the basename of argv[0]). The default allowlist is the
    current Python interpreter only.
    """

    def __init__(self, allowed_executables: list[str] | None = None):
        if allowed_executables is None:
            allowed_executables = [sys.executable]
        self.allowed_executables = list(allowed_executables)
        self._allowed_paths = {os.path.realpath(p) for p in self.allowed_executables
                               if os.path.sep in p}
        self._allowed_names = {os.path.basename(p) for p in self.allowed_executables}

    # -- validation --------------------------------------------------------
    def validate_argv(self, argv) -> list[str]:
        if isinstance(argv, (str, bytes)):
            raise ValueError("string commands are forbidden; pass an argv list")  # noqa: TRY004 - deliberate boundary, failure recorded not hidden
        if not isinstance(argv, (list, tuple)) or not argv:
            raise ValueError("argv must be a non-empty list of strings")
        argv = list(argv)
        for arg in argv:
            if not isinstance(arg, str) or not arg:
                raise ValueError("every argv element must be a non-empty string")
            for meta in _SHELL_METACHARACTERS:
                if meta in arg:
                    raise ValueError(
                        f"shell metacharacter {meta!r} rejected in argument {arg!r}")
        executable = argv[0]
        base = os.path.basename(executable)
        if base.lower() in _SHELL_EXECUTABLES:
            raise ValueError(f"shell executable {base!r} is forbidden")
        resolved = shutil.which(executable) if os.path.sep not in executable \
            else executable
        if resolved is None or not os.path.isfile(resolved):
            raise ValueError(f"executable not found: {executable!r}")
        if os.path.realpath(resolved) not in self._allowed_paths and \
                base not in self._allowed_names:
            raise ValueError(f"executable {executable!r} is not on the allowlist "
                             f"{self.allowed_executables}")
        return argv

    def build_env(self, extra: dict[str, str] | None = None) -> tuple[dict, list[str]]:
        """Sanitized child environment plus the names that were stripped."""
        source = dict(os.environ)
        if extra:
            source.update({str(k): str(v) for k, v in extra.items()})
        env: dict[str, str] = {}
        stripped: list[str] = []
        for key, value in source.items():
            if _CREDENTIAL_PATTERN.search(key) or key not in _ENV_ALLOWLIST:
                stripped.append(key)
            else:
                env[key] = value
        return env, sorted(stripped)

    def _provenance(self, request: WorkloadRequest, argv: list[str],
                    stripped_env: list[str]) -> dict:
        workload_id = "wl-" + hashlib.sha256(
            f"{argv}|{request.backend}|{time.time_ns()}".encode()).hexdigest()[:12]
        return {
            "workload_id": workload_id,
            "argv": list(argv),
            "backend": request.backend,
            "dry_run": request.dry_run,
            "purpose": request.purpose,
            "timeout_seconds": request.timeout_seconds,
            "cpu_seconds_limit": request.cpu_seconds_limit,
            "memory_limit_mb": request.memory_limit_mb,
            "network_allowed": request.network_allowed,
            "network_enforcement": "recorded only; not enforced by this gateway",
            "env_keys_kept": None,  # filled by caller
            "env_keys_stripped": stripped_env,
            "isolation": ISOLATION_NOTE,
            "submitted_at": _now(),
        }

    def _preexec(self, request: WorkloadRequest):
        if resource is None:
            return None
        cpu = request.cpu_seconds_limit
        mem = request.memory_limit_mb
        if cpu is None and mem is None:
            return None

        def apply_limits() -> None:  # runs in the child before exec
            if cpu is not None:
                resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu + 1))
            if mem is not None:
                nbytes = mem * 1024 * 1024
                resource.setrlimit(resource.RLIMIT_AS, (nbytes, nbytes))
            resource.setrlimit(resource.RLIMIT_FSIZE,
                               (64 * 1024 * 1024, 64 * 1024 * 1024))
            resource.setrlimit(resource.RLIMIT_NOFILE, (256, 256))

        return apply_limits

    # -- execution ---------------------------------------------------------
    def start(self, request: WorkloadRequest) -> ExecutionHandle | ExecutionResult:
        """Validate and either start the workload or return a terminal
        result (DRY_RUN / NOT_RUN) without executing anything."""
        if request.backend not in BACKENDS:
            raise ValueError(f"unknown backend {request.backend!r}; known: {list(BACKENDS)}")
        if request.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        if request.cwd is not None and not os.path.isdir(request.cwd):
            raise ValueError(f"cwd does not exist: {request.cwd!r}")
        argv = self.validate_argv(request.argv)
        env, stripped = self.build_env(request.env)
        provenance = self._provenance(request, argv, stripped)
        provenance["env_keys_kept"] = sorted(env)

        if request.backend in UNAVAILABLE_BACKENDS:
            provenance.update({"status": "NOT_RUN", "finished_at": _now(),
                               "reason": f"backend {request.backend!r} is not "
                                         "available in this environment"})
            return ExecutionResult("NOT_RUN", False, None, "", "", provenance)

        if request.dry_run:
            provenance.update({"status": "DRY_RUN", "finished_at": _now(),
                               "reason": "dry-run is the default; set "
                                         "dry_run=False to execute"})
            return ExecutionResult("DRY_RUN", False, None, "", "", provenance)

        started = time.monotonic()
        proc = subprocess.Popen(
            argv, shell=False, env=env, cwd=request.cwd,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            preexec_fn=self._preexec(request))  # noqa: PLW1509 - deliberate boundary, failure recorded not hidden
        provenance["pid"] = proc.pid
        return ExecutionHandle(self, request, proc, provenance, started)

    def execute(self, request: WorkloadRequest) -> ExecutionResult:
        """Run to completion (or timeout). Dry-run/NOT_RUN return at once."""
        handle = self.start(request)
        if isinstance(handle, ExecutionResult):
            return handle
        return handle.wait()
