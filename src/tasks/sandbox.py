"""생성된 코드를 격리해서 돌리는 실행기.

실행 기반 판정기는 **모델이 쓴 코드를 실제로 돌린다.** 그래서 「무엇을 재는가」와
별개로 「어디서 돌리는가」를 먼저 정해야 한다. 여기가 그 자리다.

## 무엇을 막는가 — 층별로, 그리고 각 층이 어디까지인지

| 층 | 수단 | 막는 것 | 못 막는 것 |
|---|---|---|---|
| 벽시계 시간 | 부모가 재고 프로세스 **그룹**을 죽인다 | 멈춰 선 실행, 잠든 실행 | — |
| 프로세서 시간 | ``RLIMIT_CPU`` | 무한 루프 (커널이 죽인다) | 입출력 대기 |
| 메모리 | ``RLIMIT_AS`` | 주소 공간 폭주 | macOS(Darwin)에서는 커널이 거부(미적용 사실 기록) |
| 파일 쓰기 | ``RLIMIT_FSIZE`` + 임시 디렉터리 | 디스크 채우기 | 파일 **개수** |
| 프로세스 | ``RLIMIT_NPROC`` + 파이썬 쪽 차단 | 자식 프로세스로 빠져나가기 | 아래 주의 참조 |
| 네트워크 | 프로세스 **안쪽** 파이썬 차단 | 표준 라이브러리 경로의 통신 | 커널 경계가 아니다 |
| 환경변수 | 최소 환경만 넘긴다 | 자격 증명 유출 | — |

**이건 보안 경계가 아니다.** 결정적으로, 네트워크 차단은 커널이 아니라 자식 프로세스
안에서 파이썬 이름을 바꿔 다는 방식이다. 진짜 경계는 네트워크 이름공간
(``unshare --net``)인데 **이 실행 환경에서는 쓸 수 없다** — 2026-08-29 확인,
``unshare -rn true`` 가 ``EINVAL`` 로 실패한다 (커널 3.10, 사용자 이름공간 비활성).
그래서 쓸 수 있는 층만 걸고, **무엇을 걸었는지를 실행 결과에 그대로 적는다**
(``ExecResult.isolation``). 못 건 층을 건 것처럼 적지 않는 것이 여기서 지키는 규칙이다.

돌리는 코드가 적대적이지 않다는 전제가 따로 있다. fixture 는 공개·합성 데이터이고
대상 코드도 이 저장소가 쓴 것이다. 이 실행기는 **적을 막는 장치가 아니라 사고를 담는
그릇**이다 — 모델이 무한 루프를 쓰거나, 없는 파일을 지우려 하거나, 인터넷에서 무언가
받아오려 할 때 벤치마크 실행이 통째로 넘어가지 않게 하는 것이 목적이다.

**주의 — ``RLIMIT_NPROC`` 의 효과는 기계마다 다르다.** 이 한도는 프로세스 하나가
아니라 **같은 사용자의 전체 프로세스 수**를 센다. 이미 그 수를 넘긴 계정에서는 어떤
값으로 걸어도 새 프로세스와 새 **스레드**가 전부 실패하고, 한산한 계정에서는 한도까지
허용된다. 즉 이 층은 상한이지 차단이 아니다. 차단 쪽을 맡는 것은 파이썬 이름 교체다.
스레드도 함께 막힌다는 뜻이므로, 생성된 테스트에 스레드를 요구하지 않는다.

## 표준 라이브러리만 쓴다

인터프리터를 ``-E -s -S -B`` 로 띄운다. ``-S`` 가 ``site`` 를 건너뛰어 설치된
패키지가 경로에서 빠진다. 재현 가능성 때문이다 — 그 기계에 무엇이 깔려 있느냐에 따라
통과 여부가 달라지면 결과를 나란히 놓을 수 없다. 대상 모듈은 임시 디렉터리에 놓이고
그 디렉터리는 스크립트 위치라 경로에 남는다.

## 결과를 어떻게 돌려주는가

표준 출력·표준 오류는 **사람이 읽는 원본**으로 그대로 남기고, 기계가 읽을 요약은
``artifacts`` 로 지정한 파일에서 따로 받는다. 출력에 요약을 섞으면 출력이 길어졌을 때
요약이 잘려 나간다.

출력이 길면 자른다. 자를 때는 **몇 자를 버렸는지 함께 적는다** — 조용히 자르면 짧은
출력과 잘린 출력이 같은 모양이 된다.
"""

from __future__ import annotations

import os
import resource
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping

# 자식 프로세스 안에서 나가는 길을 막는 층. 커널 경계가 아니라는 점은 위 머리글에
# 적었다. 이 파일은 임시 디렉터리에 그대로 써 넣는다.
GUARD_SOURCE = '''\
"""바깥으로 나가는 길을 막는다 — 프로세스 안쪽 층.

커널 경계가 아니다. 표준 라이브러리의 이름을 바꿔 다는 방식이라, 우회하려고 들면
우회된다. 목적은 사고를 담는 것이지 적을 막는 것이 아니다.

막힌 호출은 전부 SandboxDenied 를 낸다. 메시지 머리에 표식을 달아 두었으므로,
판정기는 「테스트가 틀렸다」와 「실행기가 거절했다」를 구분해서 셀 수 있다.
"""

import os
import socket

MARKER = "sandbox_denied"


class SandboxDenied(RuntimeError):
    pass


def _deny(what):
    def blocked(*args, **kwargs):
        raise SandboxDenied("%s: %s" % (MARKER, what))
    return blocked


# 네트워크. socket 을 막으면 그 위에 얹힌 http.client · urllib · ftplib 이 함께 막힌다.
#
# socket.socket 만은 함수로 바꿔 달지 않고 **하위 클래스**로 바꾼다. 표준 라이브러리
# 안에 `class SSLSocket(socket)` 처럼 이 이름을 상속하는 곳이 있어서, 함수로 바꾸면
# 통신을 시도하기도 전에 `ssl` 을 들여오는 것만으로 엉뚱한 TypeError 가 난다.
# 그러면 「막혔다」와 「테스트가 틀렸다」가 같은 모양이 된다.
class _DeniedSocket(socket.socket):
    def __init__(self, *args, **kwargs):
        raise SandboxDenied("%s: %s" % (MARKER, "socket.socket"))


socket.socket = _DeniedSocket

for _name in ("socketpair", "create_connection", "create_server",
              "getaddrinfo", "gethostbyname", "gethostbyname_ex", "gethostbyaddr"):
    if hasattr(socket, _name):
        setattr(socket, _name, _deny("socket." + _name))

# 자식 프로세스. 위 차단은 이 프로세스 안에서만 유효하므로, 새 프로세스를 띄우면
# 그대로 새어 나간다. 나가는 문을 같이 잠근다.
for _name in ("fork", "forkpty", "posix_spawn", "posix_spawnp", "system", "popen",
              "execv", "execve", "execvp", "execvpe", "execl", "execle", "execlp"):
    if hasattr(os, _name):
        setattr(os, _name, _deny("os." + _name))

try:
    import _posixsubprocess
except ImportError:
    pass
else:
    _posixsubprocess.fork_exec = _deny("_posixsubprocess.fork_exec")

try:
    import subprocess as _subprocess
except ImportError:
    pass
else:
    _subprocess.Popen = _deny("subprocess.Popen")
'''

# 진입 스크립트. 차단을 먼저 걸고 나서 본 스크립트를 돌린다.
_MAIN_SOURCE = '''\
import runpy
import sys

import _sandbox_guard  # noqa: F401  차단을 먼저 건다

sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
'''

GUARD_MODULE = "_sandbox_guard.py"
MAIN_MODULE = "_sandbox_main.py"

# 자식에게 넘기는 환경. **여기 없는 것은 넘어가지 않는다.** 자격 증명이 실린 변수가
# 생성된 코드의 손에 들어가지 않게 하는 것이 이 목록의 목적이므로 allowlist 로 둔다.
# 프록시 변수(HTTP_PROXY 등)를 일부러 빼 두었다 — 넘기면 나가는 경로를 알려 주는 셈이다.
def _child_env(workdir: Path) -> dict[str, str]:
    return {
        "PATH": "/usr/bin:/bin",
        "HOME": str(workdir),
        "TMPDIR": str(workdir),
        "LC_ALL": "C.UTF-8",
        "LANG": "C.UTF-8",
        "PYTHONIOENCODING": "utf-8",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONHASHSEED": "0",          # 같은 입력이면 같은 결과여야 한다
        "PYTHONWARNINGS": "ignore",
    }


@dataclass(frozen=True)
class Limits:
    """실행 한도. fixture 가 덮어쓸 수 있고, 레코드에 그대로 실린다."""

    wall_s: float = 15.0            # 벽시계. 잠든 실행까지 잡는 유일한 층
    cpu_s: int = 5                  # 프로세서 시간. 무한 루프를 커널이 끊는다
    memory_mb: int = 512            # 주소 공간
    file_write_mb: int = 4          # 한 파일에 쓸 수 있는 크기
    max_processes: int = 1          # RLIMIT_NPROC. 0 이면 걸지 않는다
    output_chars: int = 2000        # 스트림 하나를 결과에 남길 최대 길이

    def as_dict(self) -> dict[str, Any]:
        return {
            "wall_s": self.wall_s, "cpu_s": self.cpu_s,
            "memory_mb": self.memory_mb, "file_write_mb": self.file_write_mb,
            "max_processes": self.max_processes, "output_chars": self.output_chars,
        }


@dataclass(frozen=True)
class ExecResult:
    """실행 하나의 원본 기록.

    ``ok`` 는 「프로세스가 0으로 끝났다」일 뿐이고 「테스트가 통과했다」가 아니다.
    통과 여부를 정하는 것은 판정기이고, 그 재료는 ``artifacts`` 로 돌아온다.
    """

    ok: bool
    returncode: int | None
    timed_out: bool
    stdout: str
    stderr: str
    stdout_omitted: int              # 잘라 낸 글자 수. 0 이면 원본 그대로다
    stderr_omitted: int
    wall_ms: float
    isolation: dict[str, Any]
    artifacts: dict[str, str] = field(default_factory=dict)
    launch_error: str | None = None  # 프로세스를 띄우지도 못한 경우

    def as_dict(self) -> dict[str, Any]:
        out = {
            "ok": self.ok,
            "returncode": self.returncode,
            "timed_out": self.timed_out,
            "wall_ms": round(self.wall_ms, 3),
            "stdout": self.stdout,
            "stderr": self.stderr,
        }
        if self.stdout_omitted:
            out["stdout_omitted_chars"] = self.stdout_omitted
        if self.stderr_omitted:
            out["stderr_omitted_chars"] = self.stderr_omitted
        if self.launch_error:
            out["launch_error"] = self.launch_error
        return out


def _clip(text: str, limit: int) -> tuple[str, int]:
    """길면 자르되 **몇 자를 버렸는지 함께 돌려준다.**"""
    if limit <= 0 or len(text) <= limit:
        return text, 0
    return text[:limit], len(text) - limit


def _apply_memory_limit(memory_mb: int) -> None:
    """주소 공간 상한을 건다.

    Linux 에서는 ``RLIMIT_AS`` 를 그대로 강제한다. macOS(Darwin)에서는 가상 주소
    공간 특성상 ``RLIMIT_AS`` 가 ``ValueError``/``OSError`` 로 거부되므로 Darwin 에
    한해 예외를 잡고 ``RLIMIT_DATA`` 를 최선 노력으로 시도한다. 미적용 사실은
    ``isolation_report`` 에 기록한다.
    """
    nbytes = int(memory_mb) * 1024 * 1024
    if sys.platform == "darwin":
        try:
            resource.setrlimit(resource.RLIMIT_AS, (nbytes, nbytes))
            return
        except (ValueError, OSError):
            pass
        rlimit_data = getattr(resource, "RLIMIT_DATA", None)
        if rlimit_data is not None:
            try:
                resource.setrlimit(rlimit_data, (nbytes, nbytes))
            except (ValueError, OSError):
                pass
        return
    resource.setrlimit(resource.RLIMIT_AS, (nbytes, nbytes))


def _limit_setter(limits: Limits):
    """자식 쪽에서 fork 직후 exec 직전에 도는 부분."""

    def apply() -> None:
        os.setsid()                       # 시간 초과 때 그룹째 죽이기 위해서다
        cpu = max(1, int(limits.cpu_s))
        resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu + 1))
        if limits.memory_mb:
            _apply_memory_limit(limits.memory_mb)
        if limits.file_write_mb:
            nbytes = int(limits.file_write_mb) * 1024 * 1024
            resource.setrlimit(resource.RLIMIT_FSIZE, (nbytes, nbytes))
        if limits.max_processes:
            n = int(limits.max_processes)
            resource.setrlimit(resource.RLIMIT_NPROC, (n, n))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))

    return apply


def isolation_report(limits: Limits, *, platform: str | None = None) -> dict[str, Any]:
    """무엇을 실제로 걸었는지. 레코드에 그대로 실린다.

    걸지 못한 층을 걸었다고 적지 않는다. 네트워크 이름공간은 이 환경에서 쓸 수 없어
    목록에 없고, 그 자리는 프로세스 안쪽 차단이 대신한다는 사실이 여기 남는다.
    macOS(Darwin)에서는 ``RLIMIT_AS`` 가 거부되므로 ``rlimit_as`` 를 층 목록에서 빼고
    ``memory_rlimit_enforced`` 와 ``platform_notes`` 로 명시한다.
    """
    plat = sys.platform if platform is None else platform
    is_darwin = plat == "darwin"

    layers = ["wall_clock", "rlimit_cpu", "rlimit_core"]
    platform_notes: list[str] = []
    memory_rlimit_enforced = False
    if limits.memory_mb:
        if is_darwin:
            platform_notes.append(
                "darwin: RLIMIT_AS is unsupported on macOS (virtual address space "
                "semantics reject setrlimit); best-effort RLIMIT_DATA fallback "
                "attempted, but OS-level memory_mb cap is not guaranteed"
            )
        else:
            layers.append("rlimit_as")
            memory_rlimit_enforced = True
    if limits.file_write_mb:
        layers.append("rlimit_fsize")
    if limits.max_processes:
        layers.append("rlimit_nproc")
    layers += ["python_network_guard", "python_process_guard",
               "env_allowlist", "temp_workdir", "no_site_packages"]
    return {
        "platform": plat,
        "layers": layers,
        "memory_rlimit_enforced": memory_rlimit_enforced,
        "platform_notes": platform_notes,
        # 커널 경계가 아니라는 사실을 결과에도 남긴다. 문서에만 적어 두면 수치를
        # 옮겨 적는 쪽에서 사라진다.
        "network_boundary": "in_process_python_guard (not a kernel namespace)",
        "interpreter_flags": ["-E", "-s", "-S", "-B"],
        "limits": limits.as_dict(),
    }


def run_isolated(
    files: Mapping[str, str],
    entry: str,
    limits: Limits | None = None,
    artifacts: Iterable[str] = (),
    keep_dir: str | os.PathLike[str] | None = None,
) -> ExecResult:
    """``files`` 를 임시 디렉터리에 쓰고 ``entry`` 를 격리해서 돌린다.

    ``artifacts`` 에 적은 파일은 실행이 끝난 뒤 읽어서 결과에 담는다. 임시 디렉터리는
    지워지므로, 실행이 남긴 것 중 가져올 것을 여기서 이름으로 지목한다.

    ``keep_dir`` 을 주면 임시 디렉터리 대신 그 경로를 쓰고 지우지 않는다 — 손으로
    들여다볼 때만 쓴다. 실행 결과가 달라지지 않도록 나머지 경로는 같다.
    """
    limits = limits or Limits()
    report = isolation_report(limits)

    if keep_dir is None:
        workdir = Path(tempfile.mkdtemp(prefix="bench-exec-"))
        cleanup = True
    else:
        workdir = Path(keep_dir)
        workdir.mkdir(parents=True, exist_ok=True)
        cleanup = False

    try:
        for name, content in files.items():
            target = workdir / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        (workdir / GUARD_MODULE).write_text(GUARD_SOURCE, encoding="utf-8")
        (workdir / MAIN_MODULE).write_text(_MAIN_SOURCE, encoding="utf-8")

        argv = [sys.executable, "-E", "-s", "-S", "-B", MAIN_MODULE, entry]
        started = time.perf_counter()
        try:
            proc = subprocess.Popen(
                argv,
                cwd=str(workdir),
                env=_child_env(workdir),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                errors="replace",
                preexec_fn=_limit_setter(limits),   # noqa: PLW1509  단일 스레드 실행기다
            )
        except OSError as exc:
            return ExecResult(
                ok=False, returncode=None, timed_out=False, stdout="", stderr="",
                stdout_omitted=0, stderr_omitted=0,
                wall_ms=(time.perf_counter() - started) * 1000,
                isolation=report, launch_error=f"{type(exc).__name__}: {exc}",
            )

        timed_out = False
        try:
            out, err = proc.communicate(timeout=limits.wall_s)
        except subprocess.TimeoutExpired:
            timed_out = True
            # 프로세스 **그룹**을 죽인다. 자식을 남기면 벤치마크가 끝난 뒤에도 돈다.
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                proc.kill()
            out, err = proc.communicate()
        wall_ms = (time.perf_counter() - started) * 1000

        collected: dict[str, str] = {}
        for name in artifacts:
            path = workdir / name
            if path.exists():
                collected[name] = path.read_text(encoding="utf-8", errors="replace")

        stdout, dropped_out = _clip(out or "", limits.output_chars)
        stderr, dropped_err = _clip(err or "", limits.output_chars)
        return ExecResult(
            ok=(not timed_out and proc.returncode == 0),
            returncode=proc.returncode,
            timed_out=timed_out,
            stdout=stdout,
            stderr=stderr,
            stdout_omitted=dropped_out,
            stderr_omitted=dropped_err,
            wall_ms=wall_ms,
            isolation=report,
            artifacts=collected,
        )
    finally:
        if cleanup:
            shutil.rmtree(workdir, ignore_errors=True)
