
import asyncio
import traceback
from unittest.mock import MagicMock
from routers.adapter_router import get_adapter_status
from pydantic import ValidationError

# Plain mock class instead of SQLAlchemy model
class MockUser:
    def __init__(self, user_id):
        self.user_id = user_id

async def run_debug():
    print("🚀 Debugging get_adapter_status with MockUser...")
    
    mock_db = MagicMock()
    mock_user = MockUser(user_id=1)
    
    try:
        print(f"User ID: {mock_user.user_id}")
        # Call the function
        res = await get_adapter_status(db=mock_db, current_user=mock_user)
        print("✅ Success!")
        print(f"Response: {res}")
    except ValidationError as e:
        print("❌ Validation Error:")
        print(e.json())
    except Exception as e:
        print(f"❌ Error caught: {e}")
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(run_debug())
