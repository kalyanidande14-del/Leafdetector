import os, json, time, requests
from flask import Flask, request, jsonify, send_from_directory

app = Flask(__name__, static_folder="static")
API_KEY = os.environ["ANTHROPIC_API_KEY"]          # set in Render dashboard
MODEL = os.environ.get("MODEL", "claude-sonnet-5-5")
DAILY_LIMIT = int(os.environ.get("DAILY_LIMIT_PER_IP", "15"))  # protects your cost
hits = {}

def allowed(ip):
    day = time.strftime("%Y-%m-%d")
    k = (ip, day)
    hits[k] = hits.get(k, 0) + 1
    return hits[k] <= DAILY_LIMIT

PROMPT = """You are an agronomist for Andhra Pradesh farmers. Look at the leaf photo{crop}. Return ONLY JSON, no markdown:
{{"healthy":bool,"crop":str,"disease":str,"confidence":"low|medium|high","symptoms":str,"cause":str,"medicines":[{{"name":str,"type":"chemical|organic","effectiveness":"high|medium|low","dose":str,"cost_per_acre_inr":str,"note":str}}],"prevention":[str],"see_expert":bool}}
Give 3 medicines, best-working first (2 chemical available in India, 1 organic like neem oil or Trichoderma). Use real Indian active-ingredient/brand names, safe label doses, approximate cost per acre in INR including spray. If unsure, say low confidence and set see_expert true. If not a plant leaf, set disease to "Not a leaf". Write all text values in {lang}."""

@app.post("/api/analyze")
def analyze():
    ip = request.headers.get("X-Forwarded-For", request.remote_addr).split(",")[0]
    if not allowed(ip):
        return jsonify(error="Daily limit reached. Try tomorrow."), 429
    d = request.get_json(force=True)
    img = d.get("image", "")
    if not img or len(img) > 4_000_000:
        return jsonify(error="Bad image"), 400
    crop = f" (crop: {d['crop'][:30]})" if d.get("crop") else ""
    lang = "Telugu (keep medicine names in English too)" if d.get("lang") == "te" else "simple English"
    body = {
        "model": MODEL, "max_tokens": 1200,
        "messages": [{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": img}},
            {"type": "text", "text": PROMPT.format(crop=crop, lang=lang)}]}]}
    r = requests.post("https://api.anthropic.com/v1/messages", json=body, timeout=60,
        headers={"x-api-key": API_KEY, "anthropic-version": "2023-06-01"})
    if r.status_code != 200:
        return jsonify(error="AI busy, try again"), 502
    text = "".join(b.get("text", "") for b in r.json()["content"])
    text = text.replace("```json", "").replace("```", "").strip()
    try:
        return jsonify(json.loads(text))
    except Exception:
        return jsonify(error="Could not read result, try a clearer photo"), 502

@app.get("/")
def index():
    return send_from_directory("static", "index.html")
