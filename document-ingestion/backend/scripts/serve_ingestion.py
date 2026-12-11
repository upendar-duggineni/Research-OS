"""Single-instance hosting entry point. Requires INGESTION_MODE=worker."""
import os
import subprocess
import sys
import time
from dotenv import load_dotenv

def main():
    load_dotenv()
    if os.getenv("INGESTION_MODE")!="worker":
        raise SystemExit("Set INGESTION_MODE=worker")
    processes=[]
    try:
        processes.append(subprocess.Popen([sys.executable,"-m","scripts.ingestion_worker"]))
        processes.append(subprocess.Popen([sys.executable,"-m","uvicorn","app.main:app","--host","0.0.0.0","--port",os.getenv("PORT","8000")]))
        while all(p.poll() is None for p in processes):
            time.sleep(1)
        raise SystemExit("A service process exited; inspect logs")
    except KeyboardInterrupt:
        pass
    finally:
        for p in processes:
            if p.poll() is None:
                p.terminate()
        for p in processes:
            try:
                p.wait(timeout=15)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()

if __name__=="__main__":
    main()
