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
- G0-5 fail-closed isolation: workloads are ``trust_level="untrusted"`` by
  default. Executing an untrusted workload REQUIRES a real sandbox
  (bubblewrap user+mount+pid+ipc+uts namespaces, uid/gid mapped to nobody,
  read-only system binds, writable cwd/tmp only, network namespace removed
  unless ``network_allowed=True``). If no sandbox is available the gateway
  REFUSES to execute (status REFUSED) instead of running unsandboxed.
- ``trust_level="trusted"`` is the explicit acknowledgement for first-party
  code: it may run with process isolation only (same OS user/filesystem,
  network restriction recorded not enforced) when no sandbox exists. When
  a sandbox IS available it is used for trusted workloads too
  (``isolation_mode="auto"``), so ``network_allowed=False`` is then really
  enforced by network-namespace removal.
- Process isolation alone is NOT a complete sandbox and is never labelled
  as one in provenance.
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
SANDBOX_NOTE = ("bubblewrap sandbox: user/mount/pid/ipc/uts namespaces, "
                "uid/gid=nobody, read-only system binds, writable cwd+tmp "
                "only, network namespace removed unless allowed; still "
                "shares the host kernel (not a VM/container boundary)")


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
    # G0-5 fail-closed: untrusted is the default; executing untrusted code
    # requires a real sandbox or the gateway refuses.
    trust_level: str = "untrusted"  # untrusted | trusted
    isolation_mode: str = "auto"  # auto | sandbox | process
    require_isolation: bool = False


@dataclass
class ExecutionResult:
    status: str  # DRY_RUN | COMPLETED | FAILED | TIMEOUT | CANCELLED | NOT_RUN | REFUSED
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
            "network_enforcement": "pending isolation decision",
            "trust_level": request.trust_level,
            "isolation_mode": request.isolation_mode,
            "require_isolation": request.require_isolation,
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


    # -- sandbox (G0-5) ----------------------------------------------------
    _sandbox_probe_cache: bool | None = None

    @classmethod
    def sandbox_available(cls) -> bool:
        """Probe bubblewrap once: user+net namespace creation must work."""
        if cls._sandbox_probe_cache is not None:
            return cls._sandbox_probe_cache
        ok = False
        bwrap = shutil.which("bwrap")
        if bwrap:
            try:
                cmd = [bwrap, "--unshare-user", "--uid", "65534", "--gid", "65534",
                       "--unshare-net", "--unshare-pid", "--ro-bind", "/usr", "/usr",
                       "--ro-bind-try", "/lib", "/lib",
                       "--ro-bind-try", "/lib64", "/lib64",
                       "--ro-bind-try", "/bin", "/bin", "--dev", "/dev",
                       "--tmpfs", "/tmp", "--die-with-parent"]  # nosec B108
                exe = os.path.realpath(sys.executable)
                if not exe.startswith(("/usr/", "/bin/")):
                    parent = os.path.dirname(exe)
                    root = os.path.dirname(parent) if os.path.basename(parent) == "bin" else parent
                    cmd += ["--ro-bind", root, root]
                cmd += [exe, "-c", "pass"]
                r = subprocess.run(cmd, check=False, capture_output=True, timeout=15)
                ok = r.returncode == 0
            except (OSError, subprocess.TimeoutExpired):
                ok = False
        cls._sandbox_probe_cache = ok
        return ok

    @classmethod
    def isolation_capabilities(cls) -> dict:
        """Honest capability report; never claims what was not probed."""
        return {
            "bubblewrap": shutil.which("bwrap"),
            "sandbox_probed_ok": cls.sandbox_available(),
            "docker": shutil.which("docker"),
            "podman": shutil.which("podman"),
            "unshare": shutil.which("unshare"),
            "rlimits": resource is not None,
            "euid": os.geteuid() if hasattr(os, "geteuid") else None,
            "note": "container/VM isolation NOT_RUN unless docker/podman "
                    "daemon verified; bubblewrap shares host kernel",
        }

    def _sandbox_argv(self, request: WorkloadRequest, argv: list[str],
                      env: dict) -> list[str]:
        bwrap = shutil.which("bwrap")
        assert bwrap  # caller probed availability
        cmd = [bwrap, "--unshare-user", "--uid", "65534", "--gid", "65534",
               "--unshare-ipc", "--unshare-uts", "--unshare-pid",
               "--die-with-parent", "--new-session", "--clearenv"]
        if not request.network_allowed:
            cmd.append("--unshare-net")
        for key, value in sorted(env.items()):
            cmd += ["--setenv", key, value]
        for src in ("/usr", "/lib", "/lib64", "/bin", "/sbin"):
            if os.path.isdir(src):
                cmd += ["--ro-bind-try", src, src]
        if request.network_allowed:
            for src in ("/etc/ssl", "/etc/resolv.conf", "/etc/hosts",
                        "/etc/nsswitch.conf"):
                if os.path.exists(src):
                    cmd += ["--ro-bind-try", src, src]
        cmd += ["--dev", "/dev", "--tmpfs", "/tmp"]  # nosec B108
        # Executable / script files outside the system binds: bind read-only
        # at their real path so argv stays valid inside the sandbox.
        bound: set[str] = set()
        for arg in argv:
            real = os.path.realpath(arg)
            if os.path.isfile(real) and not real.startswith(
                    ("/usr/", "/lib/", "/lib64/", "/bin/", "/sbin/")) \
                    and real not in bound:
                bound.add(real)
                # Bind the containing tree for venv interpreters (lib next
                # to bin) but only the file itself otherwise.
                parent = os.path.dirname(real)
                if os.path.basename(parent) == "bin" and os.path.isdir(
                        os.path.join(os.path.dirname(parent), "lib")):
                    root = os.path.dirname(parent)
                    cmd += ["--ro-bind", root, root]
                else:
                    cmd += ["--ro-bind", real, real]
        cwd = os.path.realpath(request.cwd) if request.cwd else "/tmp"  # nosec B108
        if request.cwd:
            cmd += ["--bind", cwd, cwd]
        # Resolve argv[0] symlink (e.g. venv python -> /usr/bin/python3.12)
        # so the executable path exists inside the sandbox binds.
        exec_argv = [os.path.realpath(argv[0])] + list(argv[1:])
        cmd += ["--chdir", cwd, "--"] + exec_argv
        return cmd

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

        if request.trust_level not in ("untrusted", "trusted"):
            raise ValueError("trust_level must be 'untrusted' or 'trusted'")
        if request.isolation_mode not in ("auto", "sandbox", "process"):
            raise ValueError("isolation_mode must be auto|sandbox|process")

        if request.dry_run:
            provenance.update({"status": "DRY_RUN", "finished_at": _now(),
                               "reason": "dry-run is the default; set "
                                         "dry_run=False to execute"})
            return ExecutionResult("DRY_RUN", False, None, "", "", provenance)

        # G0-5 fail-closed isolation decision.
        sandbox_ok = self.sandbox_available()
        want_sandbox = (request.isolation_mode == "sandbox"
                        or request.require_isolation
                        or request.trust_level == "untrusted"
                        or (request.isolation_mode == "auto" and sandbox_ok))
        if request.isolation_mode == "process" and \
                (request.require_isolation or request.trust_level == "untrusted"):
            want_sandbox = True  # process mode cannot override fail-closed
        if want_sandbox and not sandbox_ok:
            provenance.update({
                "status": "REFUSED", "finished_at": _now(),
                "isolation": "none available",
                "network_enforcement": "not executed",
                "reason": "fail-closed: untrusted/require_isolation workload "
                          "needs a real sandbox (bubblewrap user+net "
                          "namespaces) which is unavailable here; refusing "
                          "to execute unsandboxed. Set trust_level='trusted' "
                          "only for first-party code."})
            return ExecutionResult("REFUSED", False, None, "", "", provenance)

        started = time.monotonic()
        if want_sandbox:
            cmd = self._sandbox_argv(request, argv, env)
            provenance.update({
                "isolation": SANDBOX_NOTE,
                "network_enforcement": ("enforced: network namespace removed"
                                        if not request.network_allowed else
                                        "network allowed by request (shared netns)")})
            proc = subprocess.Popen(
                cmd, shell=False, env={}, cwd=request.cwd,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                preexec_fn=self._preexec(request))  # noqa: PLW1509
        else:
            provenance.update({
                "isolation": ISOLATION_NOTE,
                "network_enforcement": "recorded only; NOT enforced "
                                       "(trusted workload, no sandbox available)"})
            proc = subprocess.Popen(
                argv, shell=False, env=env, cwd=request.cwd,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                preexec_fn=self._preexec(request))  # noqa: PLW1509
        provenance["pid"] = proc.pid
        return ExecutionHandle(self, request, proc, provenance, started)

    def execute(self, request: WorkloadRequest) -> ExecutionResult:
        """Run to completion (or timeout). Dry-run/NOT_RUN return at once."""
        handle = self.start(request)
        if isinstance(handle, ExecutionResult):
            return handle
        return handle.wait()
