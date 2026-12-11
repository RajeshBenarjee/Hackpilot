"""HTML for GET /talk/{token}. Contains no leader data: the page fetches it on tap."""

from html import escape

VAPI_WEB_SDK = "https://esm.sh/@vapi-ai/web@3.1.1"

_STYLE = """
:root { color-scheme: light dark; }
* { box-sizing: border-box; }
body { margin: 0; min-height: 100vh; display: flex; align-items: center; justify-content: center;
  font: 17px/1.5 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
  background: #0f172a; color: #e2e8f0; }
main { width: min(92vw, 420px); text-align: center; padding: 24px; }
h1 { font-size: 1.5rem; margin: 0 0 8px; }
p { margin: 8px 0; color: #cbd5e1; }
button { width: 100%; margin-top: 24px; padding: 22px; border: 0; border-radius: 18px;
  font: 600 1.35rem system-ui, sans-serif; color: #fff; background: #16a34a; cursor: pointer;
  box-shadow: 0 8px 24px rgb(22 163 74 / 35%); }
button:disabled { opacity: .6; cursor: default; }
button.end { background: #dc2626; box-shadow: 0 8px 24px rgb(220 38 38 / 35%); }
#status { min-height: 3em; margin-top: 18px; }
.dot { display: inline-block; width: 12px; height: 12px; border-radius: 50%;
  background: #475569; margin-right: 6px; vertical-align: middle; transition: background .15s; }
.dot.on { background: #22c55e; }
small { display: block; margin-top: 28px; color: #64748b; }
"""

_SCRIPT = """
import Vapi from "%(sdk)s";
const token = location.pathname.split("/").filter(Boolean).pop();
const btn = document.getElementById("start");
const statusEl = document.getElementById("status");
const dot = document.getElementById("dot");
let vapi = null, inCall = false;
const say = (t) => { statusEl.textContent = t; };

async function post(path) {
  const r = await fetch(`/talk/${token}/${path}`, { method: "POST" });
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(body.detail || "This link cannot be used.");
  return body;
}

btn.addEventListener("click", async () => {
  if (inCall && vapi) { vapi.stop(); return; }
  btn.disabled = true;
  say("Connecting… please allow the microphone.");
  try {
    const s = await post("session");
    vapi = new Vapi(s.publicKey);
    vapi.on("call-start", () => {
      inCall = true; btn.disabled = false; btn.textContent = "End call"; btn.className = "end";
      say(`Connected, ${s.leaderName}. Please speak normally.`);
      post("started").catch(() => {});
    });
    vapi.on("speech-start", () => dot.classList.add("on"));
    vapi.on("speech-end", () => dot.classList.remove("on"));
    vapi.on("call-end", () => {
      inCall = false; btn.hidden = true; dot.classList.remove("on");
      say("Thank you! Your update has been sent. You can close this page.");
    });
    const fail = (e) => {
      console.error(e); inCall = false; btn.disabled = false;
      btn.textContent = "Try again"; btn.className = "";
      say("Could not start the call. Allow microphone access, or open this link in " +
          "Chrome / Safari (⋮ → Open in browser), then try again.");
    };
    vapi.on("error", fail);
    vapi.on("call-start-failed", fail);
    await vapi.start(s.assistantId, s.assistantOverrides);
  } catch (e) {
    btn.disabled = false; say(e.message || String(e));
  }
});
"""


def _page(title: str, body: str, script: str = "") -> str:
    module = f'<script type="module">{script}</script>' if script else ""
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow"><meta name="referrer" content="no-referrer">
<title>{escape(title)}</title><style>{_STYLE}</style></head>
<body><main>{body}</main>{module}</body></html>"""


def talk_page() -> str:
    body = """<h1>Travel check-in</h1>
<p>Tap the button and talk to our assistant for about a minute.</p>
<button id="start">🎙️ Start talking</button>
<p id="status"><span id="dot" class="dot"></span></p>
<small>Your microphone is used only during this call.</small>"""
    return _page("Travel check-in", body, _SCRIPT % {"sdk": VAPI_WEB_SDK})


def message_page(title: str, message: str) -> str:
    return _page(title, f"<h1>{escape(title)}</h1><p>{escape(message)}</p>")
