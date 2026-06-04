
import sys
import os

# Ensure we can import from current directory
sys.path.append(os.getcwd())

try:
    print("1. Importing config...")
    import config
    print("✅ Config Import successful")
    
    # Check if settings exist and what they are
    if hasattr(config, 'settings'):
        print(f"Settings loaded: {config.settings}")
    else:
        print("config module has no 'settings' attribute")
        
except Exception as e:
    print(f"❌ Settings Import failed: {e}")
    import traceback
    traceback.print_exc()
