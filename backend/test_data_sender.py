import requests
import time
import random
import json

# 백엔드 API 주소 (로컬)
API_URL = "http://localhost:8000/api/v1/realtime/data"

def send_data():
    print(f"--- FIT-BOSS Test Data Sender ---")
    print(f"Target API: {API_URL}")
    
    # 사용자 ID 입력 받기
    try:
        user_input = input("Enter User ID to send data to (default: 1): ").strip()
        user_id = int(user_input) if user_input else 1
    except ValueError:
        print("Invalid ID, using default 1")
        user_id = 1
        
    session_id = str(int(time.time()))
    rep_count = 0
    
    print(f"\n[START] Sending data to User ID: {user_id}")
    print("Press Ctrl+C to stop.\n")

    try:
        while True:
            # 1. 가짜 데이터 생성
            left_emg = random.randint(20, 80)
            right_emg = random.randint(20, 80)
            accuracy = random.randint(70, 100)
            
            # 1초마다 반복 횟수 증가 확률
            if random.random() > 0.9:
                rep_count += 1
                print(f"[EVENT] Rep count increased: {rep_count}")

            payload = {
                "user_id": user_id,
                "session_id": session_id,
                "sports_id": 1,
                "left_emg": left_emg,
                "right_emg": right_emg,
                "accuracy": accuracy,
                "rep_count": rep_count,
                "set_count": 1,
                "is_valid_rep": True
            }

            # 2. 백엔드로 전송 (POST)
            response = requests.post(API_URL, json=payload)
            
            if response.status_code == 200:
                # 한 줄로 로그 출력 (깔끔하게)
                print(f"\r[SENDING] ID:{user_id} | EMG:{left_emg:02d} | ACC:{accuracy:03d} | REPS:{rep_count} ", end="")
            else:
                print(f"\n[ERROR] Status: {response.status_code}, Msg: {response.text}")

            # 0.5초 대기
            time.sleep(0.5)

    except KeyboardInterrupt:
        print("\n\nStopped.")

if __name__ == "__main__":
    send_data()
