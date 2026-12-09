"""
Normal / rogue mode.

The dashboard button opens a pre-filled GitHub issue titled ROGUE or NORMAL. Only you (an owner or
member of the repo) can make one count. Gwolf checks for them about once a minute while working,
switches mode, replies on the issue and closes it.
"""
import json
import urllib.request

import config

NORMAL = {k: getattr(config, k) for k in config.ROGUE}   # snapshot of the normal settings
TRUSTED = {"OWNER", "MEMBER", "COLLABORATOR"}


def apply(mode):
    for k, v in (config.ROGUE if mode == "rogue" else NORMAL).items():
        setattr(config, k, v)


def _gh(method, path, body=None):
    req = urllib.request.Request(f"https://api.github.com/repos/{config.GITHUB_REPO}{path}", method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Accept": "application/vnd.github+json", "User-Agent": "lifeline-bot"})
    if config.GITHUB_TOKEN:
        req.add_header("Authorization", f"Bearer {config.GITHUB_TOKEN}")
    with urllib.request.urlopen(req, timeout=20) as r:
        t = r.read().decode()
        return json.loads(t) if t else None


def check_commands(state, log):
    """Looks for ROGUE / NORMAL issues and switches mode. Returns True if the mode changed."""
    try:
        issues = _gh("GET", "/issues?state=open&per_page=30&sort=created&direction=asc")
    except Exception as e:
        print(f"Mode check failed: {e}", flush=True)
        return False
    changed = False
    for i in issues or []:
        if "pull_request" in i:
            continue
        title = i["title"].strip().lower()
        want = "rogue" if "rogue" in title else "normal" if "normal" in title else None
        if not want:
            continue
        if i.get("author_association") not in TRUSTED:
            reply = "Only the owner of this bot can change its mode. Ignoring this."
        else:
            if state.get("mode", "normal") != want:
                state["mode"] = want
                apply(want)
                changed = True
                if want == "rogue":
                    log("mode", "😈 ROGUE MODE ON. Risking ~3% per trade, up to half my money in one trade, "
                                "up to 6% daily loss, and buying even when the market is weak. Stop losses stay on.")
                else:
                    log("mode", "😇 Back to normal mode. ~1% risk per trade, 2% daily loss limit, 10% cash cushion.")
            reply = ("😈 Rogue mode is ON. Gwolf is playing aggressive." if want == "rogue"
                     else "😇 Back to normal. Gwolf is playing it careful.")
        try:
            _gh("POST", f"/issues/{i['number']}/comments", {"body": reply})
            _gh("PATCH", f"/issues/{i['number']}", {"state": "closed"})
        except Exception as e:
            print(f"Couldn't close issue #{i['number']}: {e}", flush=True)
    return changed
