# services/ai_inference_service.py
"""
AI 추론 프로세스 관리 서비스

기능:
- 사용자별 AI 추론 프로세스 시작/종료
- 운동 타입에 맞는 모델 자동 로드
- 프로세스 상태 관리
"""

import os
import sys
import subprocess
import asyncio
import traceback
from typing import Dict, Optional
from dataclasses import dataclass
from datetime import datetime
import signal

# ============================================================
# Conda/Python 경로 설정
# ============================================================
# 사용자 환경에 맞는 Conda 기본 경로 (환경변수로 설정 가능)
CONDA_BASE_PATH = os.environ.get("CONDA_BASE_PATH", r"C:\Users\SSAFY\miniforge3")

def get_python_executable() -> str:
    """
    현재 실행 중인 Python 경로가 venv 내부인지 확인하거나 절대 경로 반환
    """
    # 1. 가상환경(venv) 내부에서 실행 중이라면 해당 경로 우선 사용
    current_python = sys.executable
    if "venv" in current_python:
        return current_python

    # 2. Linux 배포 환경의 특정 경로 확인 (사용자 로그 기반)
    linux_venv_python = "/var/lib/jenkins/workspace/test-BE-deploy/backend/venv/bin/python3"
    if os.name != 'nt' and os.path.exists(linux_venv_python):
        return linux_venv_python

    # 3. Windows 환경 (기존 로직 유지)
    conda_prefix = os.environ.get("CONDA_PREFIX")
    if conda_prefix:
        ext = ".exe" if os.name == 'nt' else ""
        python_path = os.path.join(conda_prefix, f"python{ext}")
        if os.path.exists(python_path):
            return python_path

    return current_python

@dataclass
class AIProcessInfo:
    """AI 프로세스 정보"""
    process: subprocess.Popen
    user_id: int
    exercise_type: str
    session_id: str
    started_at: datetime
    camera_index: int = 0
    log_handle: Optional[object] = None


class AIInferenceService:
    """AI 추론 프로세스 관리자"""

    def __init__(self):
        # 사용자별 활성 프로세스 관리
        self.active_processes: Dict[int, AIProcessInfo] = {}

        # AI 스크립트 경로 설정
        self.script_dir = self._find_ai_script_dir()

    def _find_ai_script_dir(self) -> str:
        """AI 스크립트 디렉토리 찾기"""
        # 가능한 경로들
        possible_paths = [
            # 개발 환경
            os.path.join(os.path.dirname(__file__), "..", "..", "ai_models", "realtime"),
            # 프로젝트 루트 기준
            os.path.join(os.getcwd(), "ai_models", "realtime"),
            # 절대 경로 (Windows)
            r"C:\Users\SSAFY\Desktop\FIT-BOSS\깃\S14P11E102\ai_models\realtime",
        ]

        for path in possible_paths:
            abs_path = os.path.abspath(path)
            script_path = os.path.join(abs_path, "realtime_exercise_runner.py")
            if os.path.exists(script_path):
                print(f"[AIService] Found script at: {abs_path}")
                return abs_path

        # 기본값 반환
        return possible_paths[-1]

    def _kill_orphan_processes(self, user_id: int):
        """
        고아(orphan) AI 프로세스 강제 종료

        백엔드 재시작 시 active_processes 딕셔너리가 초기화되어
        이전에 실행된 AI 프로세스를 추적할 수 없음.
        시스템 프로세스 목록에서 realtime_exercise_runner.py --user_id {user_id}를
        실행 중인 프로세스를 찾아 강제 종료.
        """
        try:
            if os.name == 'nt':
                # Windows: PowerShell로 프로세스 검색 및 종료
                ps_cmd = (
                    f"Get-CimInstance Win32_Process -Filter \"name='python.exe'\" | "
                    f"Where-Object {{ $_.CommandLine -like '*realtime_exercise_runner*--user_id {user_id}*' }} | "
                    f"ForEach-Object {{ Stop-Process -Id $_.ProcessId -Force; "
                    f"Write-Host \"Killed PID=$($_.ProcessId)\" }}"
                )
                result = subprocess.run(
                    ['powershell.exe', '-Command', ps_cmd],
                    capture_output=True, text=True, timeout=10
                )
                if result.stdout.strip():
                    for line in result.stdout.strip().split('\n'):
                        print(f"[AIService] {line.strip()}")
                else:
                    print(f"[AIService] No orphan processes found for user {user_id}")
            else:
                # Linux/Mac: pkill 사용
                subprocess.run(
                    ['pkill', '-f', f'realtime_exercise_runner.*--user_id {user_id}'],
                    timeout=5
                )
                print(f"[AIService] Sent pkill for orphan processes (user {user_id})")

        except subprocess.TimeoutExpired:
            print(f"[AIService] Orphan process search timed out for user {user_id}")
        except Exception as e:
            print(f"[AIService] Orphan cleanup warning: {e}")

    async def start_inference(
        self,
        user_id: int,
        exercise_type: str,
        session_id: str,
        camera_index: int = 0,
        target_reps: int = 3,
    ) -> Dict:
        """
        AI 추론 프로세스 시작

        Args:
            user_id: 사용자 ID
            exercise_type: 운동 타입 (squat, dumbbell_curl, side_lunge)
            session_id: 세션 ID
            camera_index: 카메라 인덱스 (기본 0)

        Returns:
            시작 결과
        """
        print(f"\n{'='*60}")
        print(f"[AIService] ===== AI 추론 시작 요청 =====")
        print(f"[AIService] user_id={user_id}, exercise={exercise_type}, session={session_id}")
        print(f"{'='*60}")

        # 로그 폴더 먼저 생성 (가장 먼저!)
        if os.name == 'nt':
            log_dir = r"C:\temp\fitboss_ai_logs"
        else:
            log_dir = "/tmp/fitboss_ai_logs"

        try:
            os.makedirs(log_dir, exist_ok=True)
            print(f"[AIService] Log directory created/verified: {log_dir}")
        except Exception as e:
            print(f"[AIService] ERROR: Failed to create log directory: {e}")
            return {
                "success": False,
                "message": f"로그 폴더 생성 실패: {str(e)}"
            }

        # 이미 실행 중인 프로세스가 있으면 종료
        if user_id in self.active_processes:
            print(f"[AIService] Stopping existing process for user {user_id}")
            await self.stop_inference(user_id)

        # [Fix] 고아 프로세스 강제 종료 (백엔드 재시작 후에도 이전 AI 프로세스 정리)
        print(f"[AIService] Checking for orphan AI processes for user {user_id}...")
        self._kill_orphan_processes(user_id)
        # 카메라 해제 대기 (프로세스 종료 후 카메라 핸들 해제에 시간 필요)
        await asyncio.sleep(1)

        # 스크립트 경로 확인
        script_path = os.path.join(self.script_dir, "realtime_exercise_runner.py")
        print(f"[AIService] Script path: {script_path}")
        print(f"[AIService] Script exists: {os.path.exists(script_path)}")

        if not os.path.exists(script_path):
            print(f"[AIService] ERROR: Script not found!")
            return {
                "success": False,
                "message": f"AI 스크립트를 찾을 수 없습니다: {script_path}"
            }

        try:
            # Python 실행 파일 경로 결정 (Conda 절대 경로 사용)
            python_exe = get_python_executable()
            print(f"[AIService] Python executable: {python_exe}")
            print(f"[AIService] Python exists: {os.path.exists(python_exe)}")

            # Python 실행 명령 구성
            cmd = [
                python_exe,  # Conda/가상환경 Python 절대 경로
                script_path,
                "--exercise", exercise_type,
                "--user_id", str(user_id),
                "--session_id", session_id,
                "--camera", "redis",
                "--target_reps", str(target_reps),
            ]

            print(f"[AIService] Command: {' '.join(cmd)}")

            # 환경 변수 복사 (현재 환경 전달)
            env = os.environ.copy()
            env["PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION"] = "python"
            # PYTHONIOENCODING 설정으로 한글 출력 문제 방지
            env["PYTHONIOENCODING"] = "utf-8"
            print(f"[AIService] CONDA_PREFIX: {env.get('CONDA_PREFIX', 'Not set')}")
            print(f"[AIService] PATH (first 200): {env.get('PATH', '')[:200]}...")

            log_file = os.path.join(log_dir, f"ai_user_{user_id}.log")
            print(f"[AIService] Log file: {log_file}")

            # 로그 파일 열기
            try:
                log_handle = open(log_file, "w", encoding="utf-8", buffering=1)  # line buffering
                print(f"[AIService] Log file opened successfully")
            except Exception as e:
                print(f"[AIService] ERROR: Failed to open log file: {e}")
                traceback.print_exc()
                return {
                    "success": False,
                    "message": f"로그 파일 열기 실패: {str(e)}"
                }

            # 서브프로세스 시작 (로그를 파일로 출력, 환경 변수 전달)
            print(f"[AIService] Starting subprocess...")
            process = subprocess.Popen(
                cmd,
                cwd=self.script_dir,
                stdout=log_handle,
                stderr=subprocess.STDOUT,  # stderr도 stdout으로 리디렉션
                env=env,  # 환경 변수 전달
                # 백그라운드 실행 (콘솔 창 없음)
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0,
            )
            print(f"[AIService] Subprocess created with PID: {process.pid}")

            # 프로세스 정보 저장 (log_handle 포함 - 종료 시 닫기 위해)
            self.active_processes[user_id] = AIProcessInfo(
                process=process,
                user_id=user_id,
                exercise_type=exercise_type,
                session_id=session_id,
                started_at=datetime.now(),
                camera_index=camera_index,
                log_handle=log_handle
            )

            print(f"[AIService] Process started for user {user_id}: PID={process.pid}")
            print(f"[AIService] Log file: {log_file}")

            # 프로세스 시작 직후 상태 체크 (즉시 실패하는지 확인)
            print(f"[AIService] Waiting 2 seconds to check if process survives...")
            await asyncio.sleep(2)

            poll_result = process.poll()
            print(f"[AIService] Process poll result: {poll_result} (None means still running)")

            if poll_result is not None:
                # 프로세스가 즉시 종료됨 - 에러 발생
                print(f"[AIService] ERROR: Process exited immediately with code: {poll_result}")
                try:
                    log_handle.close()
                except:
                    pass

                error_log = ""
                try:
                    with open(log_file, "r", encoding="utf-8") as f:
                        error_log = f.read()
                    print(f"[AIService] ===== PROCESS LOG START =====")
                    print(error_log[:2000] if error_log else "(empty log)")
                    print(f"[AIService] ===== PROCESS LOG END =====")
                except Exception as log_err:
                    print(f"[AIService] Could not read log file: {log_err}")

                del self.active_processes[user_id]
                return {
                    "success": False,
                    "message": f"AI 프로세스가 즉시 종료됨 (exit code: {poll_result}). 로그: {error_log[:300]}"
                }

            print(f"[AIService] ===== AI 프로세스 시작 성공 =====")
            return {
                "success": True,
                "message": f"AI 추론이 시작되었습니다 (PID: {process.pid})",
                "pid": process.pid,
                "exercise_type": exercise_type,
                "log_file": log_file
            }

        except FileNotFoundError as e:
            print(f"[AIService] FileNotFoundError: {e}")
            print(f"[AIService] This usually means Python executable not found!")
            traceback.print_exc()
            return {
                "success": False,
                "message": f"Python 실행 파일을 찾을 수 없습니다: {str(e)}"
            }

        except PermissionError as e:
            print(f"[AIService] PermissionError: {e}")
            traceback.print_exc()
            return {
                "success": False,
                "message": f"권한 오류: {str(e)}"
            }

        except Exception as e:
            print(f"[AIService] Unexpected error starting process: {e}")
            print(f"[AIService] Error type: {type(e).__name__}")
            traceback.print_exc()
            return {
                "success": False,
                "message": f"프로세스 시작 실패: {type(e).__name__}: {str(e)}"
            }

    async def stop_inference(self, user_id: int) -> Dict:
        """
        AI 추론 프로세스 종료

        Args:
            user_id: 사용자 ID

        Returns:
            종료 결과
        """
        if user_id not in self.active_processes:
            return {
                "success": True,
                "message": "실행 중인 AI 프로세스가 없습니다."
            }

        try:
            proc_info = self.active_processes[user_id]
            process = proc_info.process

            # 프로세스 종료 시도
            if process.poll() is None:  # 아직 실행 중이면
                print(f"[AIService] Terminating process {process.pid} for user {user_id}")

                # Windows와 Unix 모두 지원
                if os.name == 'nt':
                    process.terminate()
                else:
                    process.send_signal(signal.SIGTERM)

                # 3초 대기 후 강제 종료
                try:
                    process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()

            # 로그 파일 핸들 닫기
            if proc_info.log_handle:
                try:
                    proc_info.log_handle.close()
                except Exception:
                    pass

            # 목록에서 제거
            del self.active_processes[user_id]

            return {
                "success": True,
                "message": "AI 추론이 종료되었습니다."
            }

        except Exception as e:
            print(f"[AIService] Error stopping process: {e}")
            # 에러가 나도 목록에서는 제거
            if user_id in self.active_processes:
                proc_info = self.active_processes[user_id]
                if proc_info.log_handle:
                    try:
                        proc_info.log_handle.close()
                    except Exception:
                        pass
                del self.active_processes[user_id]
            return {
                "success": False,
                "message": f"프로세스 종료 중 오류: {str(e)}"
            }

    def get_status(self, user_id: int) -> Dict:
        """
        사용자의 AI 프로세스 상태 조회

        Args:
            user_id: 사용자 ID

        Returns:
            프로세스 상태 정보
        """
        if user_id not in self.active_processes:
            return {
                "running": False,
                "message": "실행 중인 프로세스 없음"
            }

        proc_info = self.active_processes[user_id]
        process = proc_info.process

        # 프로세스 상태 확인
        is_running = process.poll() is None

        if not is_running:
            # 종료된 프로세스 정리
            del self.active_processes[user_id]
            return {
                "running": False,
                "message": "프로세스가 종료됨",
                "exit_code": process.returncode
            }

        return {
            "running": True,
            "pid": process.pid,
            "exercise_type": proc_info.exercise_type,
            "session_id": proc_info.session_id,
            "started_at": proc_info.started_at.isoformat(),
            "camera_index": proc_info.camera_index
        }

    def get_all_active(self) -> Dict:
        """모든 활성 프로세스 조회"""
        result = {}
        for user_id, proc_info in list(self.active_processes.items()):
            status = self.get_status(user_id)
            if status.get("running"):
                result[user_id] = status
        return result


# 전역 인스턴스
ai_inference_service = AIInferenceService()
