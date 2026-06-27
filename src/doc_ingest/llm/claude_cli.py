"""Claude Code CLI(`claude -p`) 서브프로세스 러너.

`claude -p --output-format json` 을 호출해 응답 텍스트(`result` 필드)를 돌려준다.
인증은 CLI 가 들고 있는 OAuth(Max 구독)를 그대로 쓴다 — API 키 불필요.

⚠️ `--bare` 는 쓰지 않는다: 도움말에 따르면 OAuth/키체인을 안 읽고
ANTHROPIC_API_KEY 만 본다 → Max 구독 인증이 깨진다.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field


class ClaudeCLIError(RuntimeError):
    """claude CLI 호출 실패 (비정상 종료·타임아웃·결과 파싱 실패)."""


# (cmd, stdin, timeout) -> (returncode, stdout, stderr) : 서브프로세스 실행 심.
# 테스트에서 실제 CLI 없이 갈아끼우는 주입 지점.
SpawnFn = Callable[[list[str], str, float], "tuple[int, str, str]"]


def _default_spawn(cmd: list[str], stdin: str, timeout: float) -> tuple[int, str, str]:
    # Windows 에선 PATH 의 bare 이름('claude')을 CreateProcess 가 PATHEXT 로
    # 풀지 못한다 → which 로 실제 실행 파일(claude.cmd 등)을 먼저 찾는다.
    exe = shutil.which(cmd[0])
    if exe is None:
        raise ClaudeCLIError(f"claude CLI 를 찾을 수 없습니다: {cmd[0]}")
    try:
        proc = subprocess.run(
            [exe, *cmd[1:]],
            input=stdin,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=timeout,
        )
    except FileNotFoundError as e:  # claude 미설치
        raise ClaudeCLIError(f"claude CLI 를 찾을 수 없습니다: {cmd[0]}") from e
    except subprocess.TimeoutExpired as e:
        raise ClaudeCLIError(f"claude CLI 타임아웃 ({timeout}s)") from e
    return proc.returncode, proc.stdout or "", proc.stderr or ""


@dataclass
class ClaudeCLI:
    """`claude -p` 호출 래퍼. run(prompt, system=...) → 응답 텍스트."""

    model: str | None = None  # 'opus' / 'sonnet' / 'haiku' 또는 풀네임
    cli: str = "claude"
    timeout: float = 300.0
    extra_args: tuple[str, ...] = ()
    _spawn: SpawnFn = field(default=_default_spawn, repr=False)

    def available(self) -> bool:
        """CLI 실행 파일이 PATH 에 있는가."""
        return shutil.which(self.cli) is not None

    def run(self, prompt: str, *, system: str | None = None) -> str:
        """프롬프트를 stdin 으로 넘겨 비대화형 1회 호출하고 응답 텍스트를 반환."""
        cmd = [self.cli, "-p", "--output-format", "json"]
        if self.model:
            cmd += ["--model", self.model]
        if system:
            cmd += ["--system-prompt", system]
        cmd += list(self.extra_args)

        code, out, err = self._spawn(cmd, prompt, self.timeout)
        if code != 0:
            raise ClaudeCLIError(
                f"claude CLI 비정상 종료(code={code}): {err.strip() or out.strip()}"
            )
        return _parse_result(out)


def _parse_result(stdout: str) -> str:
    """`--output-format json` 출력에서 assistant 텍스트(result)를 뽑는다."""
    try:
        data = json.loads(stdout)
    except json.JSONDecodeError as e:
        raise ClaudeCLIError(f"claude CLI 출력 JSON 파싱 실패: {stdout[:200]!r}") from e
    if isinstance(data, dict):
        if data.get("is_error") or data.get("subtype") not in (None, "success"):
            raise ClaudeCLIError(f"claude CLI 결과 오류: {data.get('result') or data}")
        result = data.get("result")
        if isinstance(result, str):
            return result
    raise ClaudeCLIError(f"claude CLI 출력에 result 가 없습니다: {stdout[:200]!r}")
