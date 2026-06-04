import sys
import os
from fastapi.routing import APIRoute

# backend 디렉토리를 경로에 추가
sys.path.append(os.path.join(os.getcwd(), 'backend'))

try:
    from backend.main import app
except ImportError:
    # backend 폴더 내부에서 실행될 경우를 대비
    sys.path.append(os.getcwd())
    from main import app

print(f"{'Method':<10} | {'Path':<50} | {'Name'}")
print("-" * 80)

routes = []
for route in app.routes:
    if isinstance(route, APIRoute):
        methods = ", ".join(route.methods)
        print(f"{methods:<10} | {route.path:<50} | {route.name}")
        routes.append({"path": route.path, "methods": list(route.methods)})
