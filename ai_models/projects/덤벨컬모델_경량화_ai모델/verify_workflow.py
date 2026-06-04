
import sys
import os
import shutil
import numpy as np
import torch
from unittest.mock import MagicMock

# ========== Mock cv2 to avoid GUI dependency ==========
sys.modules["cv2"] = MagicMock()
# ======================================================

# Add current directory to path
current_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.append(current_dir)

# Import mocks or actual modules
# Note: Since we mocked cv2, importing calibration_session is safe even if it opens windows (which it does not at top level)
from calibration_session import CalibrationSession
from train_adapter import train_adapter
from adapter_model import PersonalizedBicepModel, ADAPTERS_DIR, BACKEND_ADAPTERS_DIR

def run_verification():
    user_id = 999
    print(f"========== Adapter System Verification (User {user_id}) ==========")
    
    # 1. Mock Data Collection
    print("\n[Step 1] Creating dummy calibration data...")
    try:
        # Create session but don't start() it
        session = CalibrationSession(user_id=user_id)
        
        # Manually inject dummy data
        # Sequence: (10 sequences, 30 frames, 45 features)
        for _ in range(10):
            seq = np.random.rand(30, 45).astype(np.float32)
            session.sequences.append(seq)
            
            # Targets: (30 frames, 2 values)
            target = np.random.rand(30, 2).astype(np.float32)
            session.emg_targets.append(target)
            
        session.save_data()
        
        # Verify file existence
        user_data_dir = os.path.join(current_dir, 'calibration_data', f'user_{user_id}')
        if os.path.exists(user_data_dir) and len(os.listdir(user_data_dir)) > 0:
            print(f"  [SUCCESS] calibrated data saved to {user_data_dir}")
        else:
            print("  [FAIL] Data not saved.")
            return
    except Exception as e:
        print(f"  [ERROR] Step 1 failed: {e}")
        import traceback
        traceback.print_exc()
        return

    # 2. Training
    print("\n[Step 2] Training adapter...")
    try:
        model = train_adapter(user_id=user_id, epochs=2, verbose=False)
        if model:
            print("  [SUCCESS] Training finished and model returned.")
        else:
            print("  [FAIL] Training returned None.")
            return
    except Exception as e:
        print(f"  [ERROR] Step 2 failed: {e}")
        traceback.print_exc()
        return

    # 3. Model Loading & Sync
    print("\n[Step 3] Loading model and syncing to backend...")
    try:
        # Check local loading
        p_model = PersonalizedBicepModel(user_id=user_id)
        if p_model.adapter_loaded:
            print("  [SUCCESS] Local adapter loaded.")
        else:
            print("  [FAIL] Failed to load local adapter.")
        
        # Sync
        print("  -> Syncing to backend...")
        success = p_model.sync_to_backend()
        
        backend_path = os.path.join(BACKEND_ADAPTERS_DIR, f'user_{user_id}', 'adapter.pth')
        if success and os.path.exists(backend_path):
            print(f"  [SUCCESS] Sync succeeded. File found at: {backend_path}")
        else:
            print(f"  [FAIL] Sync failed or file not found.")
            
    except Exception as e:
        print(f"  [ERROR] Step 3 failed: {e}")
        traceback.print_exc()
        # cleanup attempts even if failed
    
    # Clean up
    print("\n[Cleanup] Removing test data...")
    try:
        # Remove calibration data
        if os.path.exists(user_data_dir):
            shutil.rmtree(user_data_dir)
            print("  -> Calibration data removed.")
            
        # Remove local adapter
        local_adapter = os.path.join(ADAPTERS_DIR, f'user_{user_id}_adapter.pth')
        if os.path.exists(local_adapter):
            os.remove(local_adapter)
            print("  -> Local adapter removed.")
            
        # Remove backend adapter
        backend_user_dir = os.path.join(BACKEND_ADAPTERS_DIR, f'user_{user_id}')
        if os.path.exists(backend_user_dir):
            shutil.rmtree(backend_user_dir)
            print("  -> Backend adapter data removed.")
            
    except Exception as e:
        print(f"  [Warning] Cleanup partial failure: {e}")

    print("\n========== Verification Complete ==========")

if __name__ == "__main__":
    run_verification()
