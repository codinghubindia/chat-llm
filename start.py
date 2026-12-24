"""Create an isolated Python environment on the first launch, then run the demo."""
from pathlib import Path
import os
import sys
import subprocess
import venv


def _stop_process_tree(proc):
    if proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/T", "/F", "/PID", str(proc.pid)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    else:
        proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()


def main():
    root = Path(__file__).resolve().parent
    os.chdir(root)
    if sys.version_info[:2] != (3, 12) or sys.maxsize < 2**32:
        sys.exit("Use Python 3.12 (64-bit). On Windows run py -3.12 start.py")
    env = root / ".venv"
    python = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not python.is_file():
        print("Creating the local Python environment...", flush=True)
        venv.create(env, with_pip=True)
    stamp = env / "installed.txt"
    requirements = (root / "requirements.txt").read_text()
    if not stamp.exists() or stamp.read_text() != requirements:
        subprocess.run([python, "-m", "pip", "install", "-r", "requirements.txt"], check=True)
        stamp.write_text(requirements)
    from download_model import MODEL
    if not MODEL.is_file():
        subprocess.run([python, "download_model.py"], check=True)
    kwargs = {}
    if os.name == "nt":
        # Keep Ctrl+C in start.py so Streamlit/click._winconsole doesn't raise Windows error 6.
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    proc = subprocess.Popen(
        [python, "-m", "streamlit", "run", "app.py", "--server.address=127.0.0.1"],
        **kwargs,
    )
    try:
        proc.wait()
    except KeyboardInterrupt:
        print("\nStopping People app...", flush=True)
    finally:
        _stop_process_tree(proc)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
