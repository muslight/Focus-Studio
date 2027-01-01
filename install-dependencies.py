"""Install Focus's dependencies into its application-local runtime (not the system Python)."""
from pathlib import Path
import subprocess, sys, os, importlib.util
root = Path(__file__).resolve().parent
runtime = root / "runtime"
python = runtime / "python.exe"
target = runtime / "Lib" / "site-packages"
if Path(sys.executable).resolve() != python.resolve():
    raise SystemExit("Run this script with the Focus Studio runtime Python.")
target.mkdir(parents=True, exist_ok=True)
log_path = root / "install-dependencies.log"
env = dict(os.environ)
env["PIP_CONFIG_FILE"] = os.devnull
env["PYTHONNOUSERSITE"] = "1"
def run(args, log):
    command = [str(x) for x in args]
    print(">>", " ".join(command), flush=True)
    log.write((">> " + " ".join(command) + "\n").encode("utf-8"))
    log.flush()
    proc = subprocess.Popen(command, cwd=root, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    for line in iter(proc.stdout.readline, b""):
        log.write(line)
        log.flush()
        print(line.decode("utf-8", errors="replace").rstrip(), flush=True)
    if proc.wait():
        raise RuntimeError("Dependency command failed; see install-dependencies.log")
try:
    with log_path.open("wb") as log:
        # The wheels for pip and setuptools are included with upstream CPython's ensurepip.
        if importlib.util.find_spec("pip") is None:
            run([python, "-B", "-m", "ensurepip", "--upgrade"], log)
        run([python, "-B", "-m", "pip", "--isolated", "install", "--no-input",
             "--disable-pip-version-check", "--no-cache-dir", "--only-binary=:all:",
             "--index-url", "https://pypi.org/simple", "--target", target,
             "-r", root / "requirements.txt"], log)
        run([python, "-B", "-c",
             "import tkinter,numpy,scipy,sounddevice,cv2,mediapipe,pyvirtualcam,pedalboard; print('Runtime imports OK')"], log)
        run([root / "FocusStudio.exe", "--self-test"], log)
except (OSError, RuntimeError) as exc:
    print(f"Focus Studio: {exc}", file=sys.stderr)
    raise SystemExit(1)
print("Focus Studio dependencies installed.")