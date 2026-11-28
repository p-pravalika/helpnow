import os, math, time, uuid, json
import requests
from flask import Flask, jsonify, request, send_from_directory

app = Flask(__name__, static_folder="static")
ALERTS = {}
DEVICES = {}  # device id -> strikes for false alarms (prototype stand-in for verified accounts)
ESCALATE_AFTER = 60  # seconds, only used when auto-accept is off
AUTO_ACCEPT = int(os.environ.get("AUTO_ACCEPT_SECONDS", "4"))  # simulated responder reply, 0 = off

MEDICAL = ["chest pain", "ambulance", "bleeding", "accident", "unconscious", "heart", "breath",
           "fever", "medicine", "tablet", "insulin", "fainted", "pain", "एम्बुलेंस", "दर्द", "दवा",
           "सीने", "నొప్పి", "అంబులెన్స్", "మందు", "ஆம்புலன்ஸ்", "வலி", "ನೋವು", "ആംബുലൻസ്", "വേദന"]
POLICE = ["follow", "kidnap", "attack", "robbery", "thief", "assault", "threat", "harass", "stalk",
          "bachao", "बचाओ", "पुलिस", "पीछा", "अपहरण", "పోలీస్", "కిడ్నాప్", "వెంబడి", "போலீஸ்",
          "கடத்தல்", "ಪೊಲೀಸ್", "പോലീസ്"]
CRITICAL = ["chest pain", "unconscious", "bleeding", "kidnap", "attack", "assault", "heart", "breath",
            "सीने", "अपहरण", "కిడ్నాప్", "నొప్పి"]

PLACES = [  # name, kind, lat offset, lng offset (sample data placed near the user)
    ("City Hospital", "hospital", .006, .004), ("Care Plus Hospital", "hospital", -.010, .008),
    ("Green Cross Pharmacy", "pharmacy", .003, -.002), ("24x7 Medical Shop", "pharmacy", -.005, -.006),
    ("Town Police Station", "police", .008, -.003), ("Women Police Station", "police", -.004, .011),
]


def km(a, b, c, d):
    p = math.pi / 180
    x = math.sin((c - a) * p / 2) ** 2 + math.cos(a * p) * math.cos(c * p) * math.sin((d - b) * p / 2) ** 2
    return 12742 * math.asin(math.sqrt(x))


def nearest(kind, lat, lng, skip=()):
    found = [(km(lat, lng, lat + o, lng + p), n, k) for n, k, o, p in PLACES if k == kind and n not in skip]
    found.sort()
    return [{"name": n, "kind": k, "km": round(d, 1)} for d, n, k in found]


def classify_rules(text):
    t = text.lower()
    med = any(w in t for w in MEDICAL)
    pol = any(w in t for w in POLICE)
    crit = any(w in t for w in CRITICAL)
    if not text.strip() or not (med or pol):
        return {"type": "both", "urgency": "critical", "need": "unclear voice emergency", "source": "rules"}
    kind = "both" if med and pol else "medical" if med else "police"
    return {"type": kind, "urgency": "critical" if crit or pol else "normal",
            "need": "ambulance or medicine" if med else "police help", "source": "rules"}


def classify_ai(text):
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        return None
    prompt = ("Emergency message in any Indian language or a mix: " + text +
              '\nReply ONLY JSON: {"type":"medical|police|both","urgency":"critical|normal","need":"short English phrase"}')
    try:
        r = requests.post("https://api.anthropic.com/v1/messages", timeout=8,
                          headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
                          json={"model": os.environ.get("LLM_MODEL", "claude-haiku-5-5"), "max_tokens": 200,
                                "messages": [{"role": "user", "content": prompt}]})
        out = json.loads(r.json()["content"][0]["text"])
        out["source"] = "ai"
        return out
    except Exception:
        return None


def tick(a):
    """Prototype behaviour: the nearest responder accepts automatically after a few seconds."""
    if a["status"] == "sent" and AUTO_ACCEPT > 0 and time.time() - a["created"] >= AUTO_ACCEPT and a["targets"]:
        a["status"], a["accepted_by"] = "accepted", a["targets"][0]["name"]


@app.get("/")
def home():
    return send_from_directory("static", "index.html")


@app.get("/demo")
def demo():
    return send_from_directory("static", "demo.html")


@app.get("/responder")
def responder():
    return send_from_directory("static", "responder.html")


@app.get("/api/status")
def status():
    return jsonify(ai_key_set=bool(os.environ.get("ANTHROPIC_API_KEY")), wispr_key_set=bool(os.environ.get("WISPR_API_KEY")))


@app.post("/api/classify")
def classify():
    text = (request.json or {}).get("text", "")
    return jsonify(classify_ai(text) or classify_rules(text))


@app.post("/api/alert")
def alert():
    d = request.json or {}
    lat, lng = float(d.get("lat", 17.385)), float(d.get("lng", 78.486))
    kind = d.get("type", "both")
    device = d.get("device", "anon")
    dev = DEVICES.setdefault(device, {"strikes": 0, "until": 0})
    if dev["strikes"] >= 3 or dev["until"] > time.time():   # paused after confirmed false alarms
        return jsonify(blocked=True, message="This device is paused because of false alerts. For a real emergency, please call 112.")
    targets = []
    if kind in ("medical", "both"):
        targets += nearest("hospital", lat, lng)[:1] + nearest("pharmacy", lat, lng)[:1]
    if kind in ("police", "both"):
        targets += nearest("police", lat, lng)[:1]
    aid = uuid.uuid4().hex[:8]
    ALERTS[aid] = {"id": aid, "text": d.get("text", ""), "need": d.get("need", ""), "type": kind,
                   "urgency": d.get("urgency", "critical"), "lang": d.get("lang", "en"),
                   "map": f"https://maps.google.com/?q={lat},{lng}", "targets": targets,
                   "status": "sent", "device": device, "profile": d.get("profile") or {}, "review": None, "action": "",
                   "accepted_by": None, "declined": [], "created": time.time()}
    return jsonify(ALERTS[aid])


def tick(a):
    """Prototype behaviour: the alerted responders accept by themselves after a few seconds."""
    age = time.time() - a["created"]
    if a["status"] == "sent" and AUTO_ACCEPT and age >= AUTO_ACCEPT:
        a["status"], a["accepted_by"] = "accepted", ", ".join(t["name"] for t in a["targets"])
    elif a["status"] == "sent" and not AUTO_ACCEPT and age > ESCALATE_AFTER:
        a["status"] = "escalated"
        a["targets"].append({"name": "112 Control Room", "kind": "112", "km": 0})
    return a


@app.get("/api/alert/<aid>")
def get_alert(aid):
    a = ALERTS.get(aid)
    if not a:
        return jsonify(error="not found"), 404
    tick(a)
    tick(a)
    return jsonify(a)


@app.get("/api/alerts")
def all_alerts():
    for x in ALERTS.values():
        tick(x)
    return jsonify(sorted((tick(a) for a in ALERTS.values()), key=lambda a: -a["created"]))


@app.post("/api/alert/<aid>/review")
def review(aid):
    """Responder marks an alert genuine or false. Only clear false alarms earn a strike."""
    a, d = ALERTS.get(aid), request.json or {}
    if not a or a["review"]:
        return jsonify(error="not found or already reviewed"), 404
    a["review"] = "false" if d.get("result") == "false" else "genuine"
    dev = DEVICES.setdefault(a["device"], {"strikes": 0, "until": 0})
    if a["review"] == "false" and a["need"] == "unclear voice emergency":
        a["action"] = "Unclear or silent alerts are never penalised"
    elif a["review"] == "false":
        dev["strikes"] += 1
        if dev["strikes"] == 2:
            dev["until"] = time.time() + 86400
        a["action"] = ["Warning recorded", "Suspended for 24 hours",
                       "Blocked; evidence log ready for the police"][min(dev["strikes"], 3) - 1]
    return jsonify(a)


@app.post("/api/alert/<aid>/respond")
def respond(aid):
    a, d = ALERTS.get(aid), request.json or {}
    if not a:
        return jsonify(error="not found"), 404
    if d.get("action") == "accept":
        a["status"], a["accepted_by"] = "accepted", d.get("target")
    else:
        a["declined"].append(d.get("target"))
    return jsonify(a)


WISPR_URL = "https://platform-api.wisprflow.ai/api/v1/dash/api"
TRANSLATED = {}


@app.post("/api/transcribe")
def transcribe():
    """Speech to text through Wispr Flow. The API key stays on the server."""
    key = os.environ.get("WISPR_API_KEY")
    if not key:
        return jsonify(error="WISPR_API_KEY not set"), 503
    try:
        r = requests.post(WISPR_URL, timeout=20, headers={"Authorization": "Bearer " + key},
                          json={"audio": (request.json or {}).get("audio", "")})
        return jsonify(r.json()), r.status_code
    except Exception as e:
        return jsonify(error=str(e)), 502


@app.post("/api/translate")
def translate():
    """Turn a short English reply into the user's language (needs the optional AI key, else English)."""
    d = request.json or {}
    text, lang, key = d.get("text", ""), d.get("lang", "en"), os.environ.get("ANTHROPIC_API_KEY")
    if lang == "en" or not key:
        return jsonify(text=text)
    if (text, lang) not in TRANSLATED:
        try:
            r = requests.post("https://api.anthropic.com/v1/messages", timeout=8,
                              headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
                              json={"model": os.environ.get("LLM_MODEL", "claude-haiku-5-5"), "max_tokens": 200,
                                    "messages": [{"role": "user", "content": f"Translate to the language with ISO code {lang}. Reply with the translation only: {text}"}]})
            TRANSLATED[(text, lang)] = r.json()["content"][0]["text"].strip()
        except Exception:
            TRANSLATED[(text, lang)] = text
    return jsonify(text=TRANSLATED[(text, lang)])


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True, ssl_context="adhoc" if os.environ.get("HTTPS") else None)
