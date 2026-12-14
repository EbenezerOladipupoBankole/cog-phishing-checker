"""One-off patcher: adds the "Can't assess" verdict to ui/index.html and
declares every evals/*.fixture.yaml in pixi.toml. Safe to run twice."""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
ok = True

ui = ROOT / "ui" / "index.html"
s = ui.read_text()
anchor = "  const p = result.payload || {};"
block = """  const errs = (result.problems || []).filter(x => (x.severity || "error") === "error");
  if (result.ok === false || errs.length) {
    box.innerHTML = `<div class="verdict v-unsure"><h2>Can’t assess</h2><p>Inbox Guard’s own checks found a problem with this answer, so no verdict is shown. Try again, or judge the email yourself.</p></div>` +
      (errs.length ? `<div class="problems"><strong>Why:</strong><ul>` + errs.map(x => `<li>${esc(x.detail || x.check || x)}</li>`).join("") + `</ul></div>` : "");
    return;
  }
"""
if "Can’t assess" in s:
    print("ui/index.html: already has Can't assess")
elif anchor in s:
    ui.write_text(s.replace(anchor, block + anchor, 1))
    print("ui/index.html: added Can't assess")
else:
    ok = False
    print("ui/index.html: could not find where to add it; nothing changed", file=sys.stderr)

toml = ROOT / "pixi.toml"
t = toml.read_text()
m = re.search(r"^fixtures = \[(.*?)\]$", t, re.M)
wanted = sorted(f"evals/{p.name}" for p in (ROOT / "evals").glob("*.fixture.yaml"))
if m:
    t = t[:m.start()] + "fixtures = [" + ", ".join(f'"{w}"' for w in wanted) + "]" + t[m.end():]
    toml.write_text(t)
    print(f"pixi.toml: declared {len(wanted)} fixtures")
else:
    ok = False
    print("pixi.toml: no fixtures line found; nothing changed", file=sys.stderr)

sys.exit(0 if ok else 1)
