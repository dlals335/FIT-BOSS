from fastapi import FastAPI
from fastapi.testclient import TestClient
from unittest.mock import MagicMock

# main.py의 무거운 의존성 대신 필요한 라우터만 가져옴
from routers import adapter_router
from db.database import get_db
from routers.account_router import get_current_user
from db.models import User

# ---------- Mock Setup ----------
def mock_get_current_user():
    return User(user_id=1, email="test@test.com")

def override_get_db():
    yield MagicMock()

# 테스트용 격리된 앱 생성
app = FastAPI()
app.include_router(adapter_router.router)

app.dependency_overrides[get_current_user] = mock_get_current_user
app.dependency_overrides[get_db] = override_get_db

client = TestClient(app, raise_server_exceptions=True)

# ---------- Test Script ----------
import sys
import traceback

# ... (앞부분 생략)

def run_test():
    print("🚀 Verifying Adapter API (Mock User ID: 1)...")
    sys.stdout.flush()

    try:
        # 0. 초기 상태 확인 (삭제)
        print("[0] Cleaning up...")
        client.delete("/api/v1/adapter/delete") 

        # 1. 상태 조회 (없어야 함)
        res = client.get("/api/v1/adapter/status")
        if res.status_code != 200:
            raise Exception(f"[1] Status Failed ({res.status_code}): {res.text}")
        
        data = res.json()
        print(f"[1] Status Check (Empty): {data['has_adapter']} (Expected: False)")
        if data['has_adapter']:
            raise Exception("❌ [1] Adapter still exists!")

        # 2. 어댑터 파일 업로드
        fake_adapter_content = b"fake_pytorch_weights"
        fake_metrics_content = b'{"loss": 0.1}'
        
        files = {
            'adapter_file': ('adapter.pth', fake_adapter_content, 'application/octet-stream'),
            'metrics_file': ('metrics.json', fake_metrics_content, 'application/json')
        }
        
        res = client.post("/api/v1/adapter/upload", files=files)
        if res.status_code != 200:
            raise Exception(f"[2] Upload Failed ({res.status_code}): {res.text}")
        
        print(f"[2] Upload: {res.json()['success']} (Expected: True)")
        
        # 3. 상태 조회 (있어야 함)
        res = client.get("/api/v1/adapter/status")
        if res.status_code != 200:
            raise Exception(f"[3] Status Failed ({res.status_code}): {res.text}")
            
        data = res.json()
        print(f"[3] Status Check (Exists): {data['has_adapter']} (Expected: True)")
        if not data['has_adapter']:
            raise Exception("❌ [3] Adapter not found after upload!")

        # 4. 파일 다운로드
        res = client.get("/api/v1/adapter/download")
        if res.status_code != 200:
           raise Exception(f"[4] Download Failed ({res.status_code}): {res.text}")
           
        downloaded_content = res.content
        print(f"[4] Download Match: {downloaded_content == fake_adapter_content}")
        if downloaded_content != fake_adapter_content:
            raise Exception("❌ [4] Download content mismatch!")
        
        # 5. 삭제
        res = client.delete("/api/v1/adapter/delete")
        if res.status_code != 200:
             raise Exception(f"[5] Delete Failed ({res.status_code}): {res.text}")
        print(f"[5] Delete: {res.json()['success']}")
        
        # 6. 최종 확인
        res = client.get("/api/v1/adapter/status")
        if res.status_code != 200:
            raise Exception(f"[6] Final Status Failed ({res.status_code}): {res.text}")
            
        print(f"[6] Final Check: {res.json()['has_adapter']} (Expected: False)")
        if res.json()['has_adapter']:
             raise Exception("❌ [6] Adapter still exists after delete!")
        
        print("\n✅ All Adapter API Tests Passed!")

    except Exception as e:
        print(f"\n❌ TEST FAILED: {e}")
        traceback.print_exc()
        sys.exit(1)
        
    finally:
        sys.stdout.flush()

if __name__ == "__main__":
    run_test()
