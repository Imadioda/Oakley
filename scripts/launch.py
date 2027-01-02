"""Loopback launcher for Linux, WSL and machines without a native shell."""
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import webbrowser


def main():
    root=Path(__file__).resolve().parents[1]
    token=secrets.token_urlsafe(32)
    process=subprocess.Popen([sys.executable,"-u","-m","oakley.server"],cwd=root,
        stdout=subprocess.PIPE,text=True,env={**os.environ,"OAKLEY_TOKEN":token})
    try:
        port=int(process.stdout.readline())
        url=f"http://127.0.0.1:{port}/#{token}"
        if os.getenv("WSL_DISTRO_NAME") and shutil.which("powershell.exe"):
            subprocess.run(["powershell.exe","-NoProfile","-Command",f"Start-Process '{url}'"],check=True)
        elif not webbrowser.open(url):
            raise RuntimeError("Could not start the system browser.")
        print("Oakley · Ctrl+C to stop the local service.",flush=True)
        return process.wait()
    except KeyboardInterrupt:
        return 0
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait()


if __name__=="__main__":
    sys.exit(main())

