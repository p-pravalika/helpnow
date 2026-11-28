# HelpNow: hands-free voice emergency assistant

Say "Help me" in your own language. HelpNow understands the emergency, shares your location and alerts the nearest hospital, pharmacy or police station. Nothing is typed or tapped.

## Run
    docker compose up --build
Open http://localhost:5000 in Chrome (needs microphone permission, localhost is allowed).
Open http://localhost:5000/demo to see the user and the responder side by side on one page (or /responder alone).

## Keys
No key is needed. Without `ANTHROPIC_API_KEY` the app uses a multilingual keyword classifier and shows "AI key not set". With a key, an AI model understands mixed-language speech better.

## Modes
- Wake phrases: help me, madad, bachao, sahayam, udavi and equivalents in Telugu, Hindi, Tamil, Kannada, Malayalam.
- Serious words (chest pain, kidnap, attack...) alert instantly. Normal cases give a 5 second spoken "cancel" window.
- Silence or unclear speech after the wake phrase still sends an alert.
- If nobody accepts in 60 seconds, the alert escalates to the 112 control room.
- Responders and places are sample data placed near the user's location. Real 112 integration is future work.

## Wispr Flow voice (any language)
Set `WISPR_API_KEY` and the page records your voice, cuts it at silences and sends each phrase through the server to the Wispr Flow speech-to-text API, which detects the language. Replies are spoken in that language by the browser's text-to-speech. Without the key the app falls back to the browser's own speech recognition.
    WISPR_API_KEY=your-key docker compose up --build

## HTTPS
Docker also serves https://localhost:5443 (self-signed certificate: click Advanced, then Proceed once). http://localhost:5000 always works too.
Without Docker: `HTTPS=1 python app.py` (needs `pip install cryptography`) then open https://localhost:5000.

## Auto-accept
In this prototype the nearest responder accepts by itself after `AUTO_ACCEPT_SECONDS` (default 3). Set it to 0 to test the 60 second escalation to 112.

## Auto-accept
There is no Accept button. In this prototype the alerted responders accept automatically after `AUTO_ACCEPT_SECONDS` (default 4) and the user is told by voice. A real deployment would need a real confirmation from each hospital or station.

## Misuse protection (prototype)
Alerts are logged with text, location and the device id. A responder marks each alert genuine or false. Clear false alarms earn strikes: warning, then a 24 hour pause, then a block, with the evidence log ready to hand to the police, who decide any penalty. Silent or unclear alerts are never penalised. The prototype identifies a device by a browser id; the full version would use OTP-verified accounts.

Note: the http (5000) and https (5443) servers keep separate in-memory alerts, so open the user page and the responder page on the same port.
