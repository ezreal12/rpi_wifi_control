#!/usr/bin/env python3
"""
Stop Hook: 작업 완료 시 /reflection 자동 강제 실행 + harness-auditor 연계

동작 원리:
1. stop_hook_active == true → exit 0 (공식 재귀 방지)
2. session_id 기반 플래그 파일로 세션 내 중복 방지
   - 플래그 경로: .claude/state/sessions/.reflection-done-<id>
   - (legacy .claude/logs/.reflection-done-<id> 감지 시 자동 migrate)
3. git 변경사항 감지 → 의미 있는 작업이 있었는지 확인
4. {"decision": "block"} 으로 Claude 정지 차단 → /reflection 강제 실행
5. reflection 플래그 존재 + observations ≥ 3 → additionalContext 힌트로
   harness-auditor (/propose-rule) 실행을 제안 (non-blocking)
"""

import json
import os
import subprocess
import sys
from glob import glob


def main():
    # stdin에서 hook 입력 JSON 읽기
    try:
        input_data = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        sys.exit(0)

    # 공식 재귀 방지: stop_hook_active가 true이면 즉시 종료
    if input_data.get("stop_hook_active", False):
        sys.exit(0)

    session_id = input_data.get("session_id", "")
    if not session_id:
        sys.exit(0)

    project_dir = os.environ.get("CLAUDE_PROJECT_DIR", ".")
    # 신규 경로: state tree 일관성
    flag_dir = os.path.join(project_dir, ".claude", "state", "sessions")
    os.makedirs(flag_dir, exist_ok=True)

    # 세션 기반 플래그 파일 (이름 규칙 유지: 선행 '.')
    flag_file = os.path.join(flag_dir, f".reflection-done-{session_id}")

    # Legacy 경로 (.claude/logs/.reflection-done-*) 호환 migration
    legacy_dir = os.path.join(project_dir, ".claude", "logs")
    if os.path.isdir(legacy_dir):
        for legacy in glob(os.path.join(legacy_dir, ".reflection-done-*")):
            try:
                basename = os.path.basename(legacy)
                new_path = os.path.join(flag_dir, basename)
                if not os.path.exists(new_path):
                    os.rename(legacy, new_path)
                else:
                    os.remove(legacy)
            except OSError:
                pass

    # 이미 이 세션에서 reflection을 실행했으면:
    # observations ≥ 3 인 경우 harness-auditor 힌트 출력 후 종료
    if os.path.exists(flag_file):
        try:
            obs_dir = os.path.join(project_dir, ".claude", "state", "observations")
            obs_count = 0
            if os.path.isdir(obs_dir):
                obs_count = len(glob(os.path.join(obs_dir, "*.md")))
            if obs_count >= 3:
                hint = {
                    "additionalContext": (
                        f"Reflection complete for session {session_id}. "
                        f"Observations count={obs_count} (>=3). "
                        f"Consider /propose-rule to run harness-auditor."
                    )
                }
                print(json.dumps(hint))
        except OSError:
            pass
        sys.exit(0)

    # 이전 세션 플래그 정리 (새 경로 기준)
    for old_flag in glob(os.path.join(flag_dir, ".reflection-done-*")):
        if old_flag != flag_file:
            try:
                os.remove(old_flag)
            except OSError:
                pass

    # git 변경사항 감지
    has_changes = False
    try:
        # unstaged changes
        result = subprocess.run(
            ["git", "-C", project_dir, "diff", "--stat", "HEAD"],
            capture_output=True, text=True, timeout=10
        )
        if result.stdout.strip():
            has_changes = True

        # staged changes
        if not has_changes:
            result = subprocess.run(
                ["git", "-C", project_dir, "diff", "--cached", "--stat"],
                capture_output=True, text=True, timeout=10
            )
            if result.stdout.strip():
                has_changes = True

        # today's commits
        if not has_changes:
            from datetime import date
            today = date.today().isoformat()
            result = subprocess.run(
                ["git", "-C", project_dir, "log", f"--since={today}", "--oneline"],
                capture_output=True, text=True, timeout=10
            )
            if result.stdout.strip():
                has_changes = True
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
        pass

    if not has_changes:
        sys.exit(0)

    # 플래그 생성 (이 세션에서 한 번만)
    try:
        with open(flag_file, "w") as f:
            f.write(session_id)
    except OSError:
        pass

    # Claude 정지 차단 + /reflection 강제 실행 지시
    output = {
        "decision": "block",
        "reason": (
            "[Stop Hook] 이 세션에서 코드 변경이 감지되었습니다. "
            "세션 종료 전 /reflection 스킬을 실행하세요. "
            "/reflection 실행 후 다시 작업 종료를 시도하세요."
        )
    }
    print(json.dumps(output))
    sys.exit(0)


if __name__ == "__main__":
    main()
