import asyncio
import traceback
from unittest.mock import MagicMock
from routers.adapter_router import get_adapter_status
from db.models import User

async def run_debug():
    print("🚀 Debugging get_adapter_status directly...")
    
    # Mock 객체 생성
    mock_db = MagicMock()
    mock_user = User(user_id=1) # SQLAlchemy 모델 객체지만 속성 접근만 함
    
    from pydantic import ValidationError
    try:
        print(f"User ID check: {mock_user.user_id}")
        res = await get_adapter_status(db=mock_db, current_user=mock_user)
        print("✅ Success!")
        print(res)
    except ValidationError as e:
        print("❌ Validation Error:")
        print(e.json())
    except Exception:
        print("❌ Error caught:")
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(run_debug())
