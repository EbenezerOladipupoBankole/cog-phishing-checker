# Running Inbox Guard on PowerShift Tapas

Local use is unchanged: `pixi run serve` and `python3 ui/serve_ui.py`, with
`model.json` pointing at Gemma through Ollama.

On Tapas, one start command runs both parts:

```
pixi run python deploy/tapas_start.py --port={{.Port}} --base-url={{.BaseURL}}
```

- pixi installs the locked environment from `pixi.toml` / `pixi.lock` on the
  first start (takes a few minutes).
- The cog's web API runs inside the app on `127.0.0.1:8093` and is never exposed.
- The web page listens on all addresses at the app's port and serves under the
  app's base path (`/u/<user>/<app>/`), passing checks to the cog.

## Model (current setup: Google Gemini)

PowerShift's own model gateway is not available to this app: model access is
turned off for the "Custom command" template (`modelAccessAvailable: false`).
The app therefore uses the Gemini API through its OpenAI-compatible endpoint.

1. Create a key at aistudio.google.com (Get API key). Never paste it in a file
   or chat.
2. In PowerShift, Settings → Secrets: add it as `GEMINI_API_KEY`.
3. On the app, Change variables:

   | Name | Value |
   |---|---|
   | `COG_MODEL_ENDPOINT` | `https://generativelanguage.googleapis.com/v1beta/openai` |
   | `COG_MODEL_NAME` | `gemini-3.5-flash-lite` |
   | `COG_MODEL_API_KEY` | secret → `GEMINI_API_KEY` |

4. Restart the app.

Note: `gemini-2.5-flash` is no longer offered to new Gemini users (404).
The free tier may use submitted text to improve Google's models, so use only
the invented example emails.

### Switching to the PowerShift gateway later

If an admin enables model access for the template or the app, remove the
three variables above and turn model access on. The launcher then uses
`$JAVO_URL/api/ai/openai/v1` with the app's own `JAVO_TOKEN`, model
`moonshotai/kimi-k3` by default. Calls are billed to the app's owner, and
anyone the app is shared with can make it spend.

## App settings

- Template: Custom command. File: `deploys/inbox-guard/COG.md` (any top-level
  file; the command runs in that file's folder). Size: Small.
- API access: None. Stop when idle: 60 minutes.
- Sharing: team only (people added, or Anyone signed in), never
  "Anyone with the link": every check is paid for by the key's owner.

## Uploading or updating

The browser cannot upload folders, so upload from Ubuntu with a short-lived
PowerShift API token (Settings → API tokens), then delete the token:

```
cd ~/cog-phishing-checker
tar czf ~/inbox-guard.tar.gz --exclude=.git --exclude=.pixi --exclude=__pycache__ --exclude=runs --exclude=model.json --exclude=results.md .
read -s -p "Paste token: " T; echo; curl -sS -X PUT -H "Authorization: Bearer $T" -H "X-Javo-Request: 1" -H "Content-Type: application/gzip" --data-binary @$HOME/inbox-guard.tar.gz "https://powershift.openteams.app/api/files/archive?path=deploys/inbox-guard&replace=true" -w "\nResult: %{http_code}\n"; unset T
```

Paste the token only at the `Paste token:` prompt. Result 201 = new upload,
200 = replaced. Then press Restart on the app. A git commit alone does not
change the live app.
