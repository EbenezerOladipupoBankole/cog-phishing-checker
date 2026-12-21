"""Start Inbox Guard on PowerShift Tapas: the cog's web API and the web page.

Tapas runs one start command, without a shell, and expects the app on all
addresses at its port, under its base path. Start command on Tapas:

    pixi run python deploy/tapas_start.py --port={{.Port}} --base-url={{.BaseURL}}

(--port / --base-url fall back to $PORT / $BASE_URL.) This launcher:

  1. points the cog at the platform's model gateway, using only values the
     platform provides at start-up (no key is ever written to a file);
  2. starts the cog web API on 127.0.0.1:8093 (internal only) and waits until
     it answers;
  3. starts the web page on 0.0.0.0:$PORT, passing checks to the cog;
  4. stops both if either one exits.

Not used locally: `pixi run serve` + `python3 ui/serve_ui.py` work as before.

Settings (app environment variables on Tapas; all optional):
  COG_MODEL_NAME        model to ask (default: moonshotai/kimi-k3)
  COG_MODEL_ENDPOINT    gateway URL (default: $JAVO_URL/api/ai/openai/v1)
  COG_MODEL_API_KEY     set this only by pointing it at a Tapas *secret*
  INBOX_GUARD_TOKEN_VAR name of the platform-provided variable holding the
                        app's model token, used when COG_MODEL_API_KEY is
                        unset (default: JAVO_TOKEN)

Standard library only.
"""
import argparse
import os
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COG_URL = "http://127.0.0.1:8093"  # the manifest's declared web-api endpoint
DEFAULT_MODEL = "moonshotai/kimi-k3"
HEALTH_WAIT_S = 60


def model_env():
    """Environment for the cog: COG_MODEL_* filled from platform values."""
    env = dict(os.environ)
    if not env.get("COG_MODEL_ENDPOINT"):
        base = env.get("JAVO_URL", "").rstrip("/")
        if not base:
            sys.exit("tapas_start: no model gateway — set COG_MODEL_ENDPOINT "
                     "or turn on model access for the app (provides JAVO_URL)")
        env["COG_MODEL_ENDPOINT"] = base + "/api/ai/openai/v1"
    env.setdefault("COG_MODEL_NAME", DEFAULT_MODEL)
    if not env.get("COG_MODEL_API_KEY"):
        token_var = env.get("INBOX_GUARD_TOKEN_VAR", "JAVO_TOKEN")
        token = env.get(token_var, "")
        if not token:
            sys.exit(f"tapas_start: no model token — ${token_var} is empty; "
                     "turn on model access or set INBOX_GUARD_TOKEN_VAR")
        env["COG_MODEL_API_KEY"] = token
    return env


def wait_listening(proc):
    """True once the cog answers HTTP at all. Its /health also checks the
    model, which may be slow or briefly down; the page shows that status
    itself, so it must not stop the page from starting."""
    deadline = time.time() + HEALTH_WAIT_S
    while time.time() < deadline:
        if proc.poll() is not None:
            return False
        try:
            with urllib.request.urlopen(COG_URL + "/health", timeout=3):
                return True
        except urllib.error.HTTPError:
            return True          # answered (e.g. 503: model not reachable yet)
        except Exception:
            pass
        time.sleep(1)
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", default=os.environ.get("PORT"))
    ap.add_argument("--base-url", default=os.environ.get("BASE_URL", ""))
    args = ap.parse_args()
    port = args.port
    if not port:
        sys.exit("tapas_start: no port (pass --port={{.Port}}); this launcher is for Tapas")

    cog_env = model_env()
    print(f"tapas_start: model {cog_env['COG_MODEL_NAME']} at "
          f"{cog_env['COG_MODEL_ENDPOINT']}", flush=True)

    cog = subprocess.Popen([sys.executable, str(ROOT / "src" / "cog_api.py")],
                           cwd=ROOT, env=cog_env)
    procs = [cog]

    def stop(*_):
        for p in procs:
            if p.poll() is None:
                p.terminate()
        for p in procs:
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                p.kill()

    signal.signal(signal.SIGTERM, lambda *a: (stop(), sys.exit(0)))

    if not wait_listening(cog):
        print("tapas_start: the cog web API did not start", flush=True)
        stop()
        sys.exit(1)

    # The page server does not need the model token, so it doesn't get it.
    ui_env = {k: v for k, v in os.environ.items()
              if k not in ("COG_MODEL_API_KEY", "JAVO_TOKEN",
                           os.environ.get("INBOX_GUARD_TOKEN_VAR", "JAVO_TOKEN"))}
    ui_env.update(INBOX_GUARD_HOST="0.0.0.0", INBOX_GUARD_PORT=str(port),
                  INBOX_GUARD_COG=COG_URL,
                  INBOX_GUARD_BASE_PATH=args.base_url.rstrip("/"))
    ui = subprocess.Popen([sys.executable, str(ROOT / "ui" / "serve_ui.py")],
                          cwd=ROOT, env=ui_env)
    procs.append(ui)

    try:
        while all(p.poll() is None for p in procs):
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    code = next((p.returncode for p in procs if p.returncode), 1)
    print("tapas_start: a process exited; stopping both", flush=True)
    stop()
    sys.exit(code)


if __name__ == "__main__":
    main()
