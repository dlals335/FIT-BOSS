"""
데이터 수집 가이드 - 단계별 안내

실행: python guide.py
"""
import os
import time

def clear_screen():
    os.system('cls' if os.name == 'nt' else 'clear')

def wait_enter():
    input("\n[Enter 키를 눌러 계속...]")

def main():
    clear_screen()
    print("=" * 60)
    print("       덤벨컬 이두박근 EMG 데이터 수집 가이드")
    print("=" * 60)
    print("""
    [수집 방식 선택]

    1. 동기화 녹화 (ESP32 + 카메라)  ← 권장
       - PC 시스템 시간 기준 자동 동기화
       - 실시간 EMG + 영상 수집

    2. 영상만 녹화 (카메라만)
       - EMG 센서 없이 영상만 수집
       - 나중에 수동 레이블링 필요
    """)
    wait_enter()

    # Step 1
    clear_screen()
    print("=" * 60)
    print("  STEP 1: 환경 준비")
    print("=" * 60)
    print("""
    [ ] 조명 확인 - 균일한 실내 조명, 역광 피하기
    [ ] 카메라 위치 - 정면 또는 45도 측면
    [ ] 카메라 높이 - 팔꿈치 높이 (허리~가슴)
    [ ] 거리 - 1.5~2.5m (상반신 전체 보이게)
    [ ] 배경 - 깔끔한 단색 배경 권장
    [ ] 의상 - 민소매 또는 반팔 (팔 노출)
    """)
    wait_enter()

    # Step 2
    clear_screen()
    print("=" * 60)
    print("  STEP 2: 피험자 정보 입력")
    print("=" * 60)
    print("""
    터미널에서 다음 명령어 실행:

    python create_session.py --subject S01 --weight 4kg

    - subject: 피험자 ID (S01, S02, ...)
    - weight: 덤벨 무게 (2kg, 4kg, 6kg, ...)
    """)
    wait_enter()

    # Step 3
    clear_screen()
    print("=" * 60)
    print("  STEP 3: 영상 녹화 시작")
    print("=" * 60)
    print("""
    터미널에서 다음 명령어 실행:

    python record_video.py --subject S01 --session 001 --weight 4kg

    [조작법]
    - 스페이스바: 녹화 시작/일시정지
    - 's' 키: 동기화 신호 마킹 (손뼉 칠 때)
    - 'q' 키: 종료
    """)
    wait_enter()

    # Step 4
    clear_screen()
    print("=" * 60)
    print("  STEP 4: 운동 수행 프로토콜")
    print("=" * 60)
    print("""
    ┌─────────────────────────────────────────────────────────┐
    │  [0:00] 스페이스바 눌러 녹화 시작                       │
    │                                                         │
    │  [0:05] 손뼉 1회 + 's' 키 (동기화 시작)                │
    │                                                         │
    │  [0:10] 준비 자세 - 팔 내린 상태로 5초 유지            │
    │                                                         │
    │  [0:15] 덤벨컬 시작 (10-15회 반복)                     │
    │         - 2초: 올리기 (수축)                            │
    │         - 1초: 상단 유지                                │
    │         - 2초: 내리기 (이완)                            │
    │         - 팔꿈치는 몸통 옆에 고정!                      │
    │                                                         │
    │  [1:30] 휴식 10초                                       │
    │                                                         │
    │  [1:40] 덤벨컬 2세트 (10-15회)                         │
    │                                                         │
    │  [3:00] 손뼉 1회 + 's' 키 (동기화 끝)                  │
    │                                                         │
    │  [3:05] 'q' 키로 종료                                   │
    └─────────────────────────────────────────────────────────┘
    """)
    wait_enter()

    # Step 5
    clear_screen()
    print("=" * 60)
    print("  STEP 5: 관절 데이터 추출")
    print("=" * 60)
    print("""
    녹화 완료 후 다음 명령어 실행:

    python extract_joints.py --subject S01 --session 001 --weight 4kg

    이 스크립트는:
    - 영상에서 MediaPipe 관절 좌표 추출
    - joints_all.npy (33개 전체 관절)
    - joints_upper.npy (9개 상체 관절)
    """)
    wait_enter()

    # Step 6
    clear_screen()
    print("=" * 60)
    print("  STEP 6: 다음 세션")
    print("=" * 60)
    print("""
    다른 무게로 반복:

    python create_session.py --subject S01 --weight 6kg
    python record_video.py --subject S01 --session 002 --weight 6kg
    python extract_joints.py --subject S01 --session 002 --weight 6kg

    다른 피험자로 반복:

    python create_session.py --subject S02 --weight 4kg
    ...
    """)
    wait_enter()

    # 완료
    clear_screen()
    print("=" * 60)
    print("  데이터 수집 가이드 완료!")
    print("=" * 60)
    print("""
    [파일 구조]
    덤벨컬_이두박근_데이터셋/
    └── raw/
        └── S01/
            ├── subject_info.json
            ├── session_001_4kg/
            │   ├── video.mp4
            │   ├── video_timestamps.csv
            │   ├── metadata.json
            │   ├── joints_all.npy
            │   └── joints_upper.npy
            └── session_002_6kg/
                └── ...

    [체크리스트]
    - 피험자당 3-5개 세션 (다른 무게)
    - 세션당 20-30회 반복
    - 총 5-10명 피험자 목표
    """)
    print("=" * 60)


if __name__ == '__main__':
    main()
