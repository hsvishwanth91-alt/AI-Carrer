"""Start backend (FastAPI) and frontend (Streamlit) together.  Usage: python run.py [--backend-only|--frontend-only]"""
import argparse
import subprocess
import sys
import time
from pathlib import Path

from backend.config import get_settings

ROOT = Path(__file__).resolve().parent


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--backend-only", action="store_true")
    parser.add_argument("--frontend-only", action="store_true")
    args = parser.parse_args()
    s = get_settings()

    procs: list[subprocess.Popen] = []
    if not args.frontend_only:
        procs.append(subprocess.Popen([sys.executable, "-m", "uvicorn", "backend.main:app",
                                       "--host", s.backend_host, "--port", str(s.backend_port)], cwd=ROOT))
    if not args.backend_only:
        procs.append(subprocess.Popen([sys.executable, "-m", "streamlit", "run", "frontend/app.py",
                                       "--server.port", str(s.frontend_port), "--server.headless", "true"], cwd=ROOT))
    print(f"Backend:  http://{s.backend_host}:{s.backend_port}/docs\nFrontend: http://localhost:{s.frontend_port}")
    try:
        while all(p.poll() is None for p in procs):
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        for p in procs:
            if p.poll() is None:
                p.terminate()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
