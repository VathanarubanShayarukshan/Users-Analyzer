# 📊 Users Analyzer

உங்கள் apps-ன் பயனர்களை கண்காணிக்கும் **Python analytics tool**. App பெயரை enter செய்தால் HTML tracking code கிடைக்கும் — அதை உங்கள் app-ல் ஒட்டினால் போதும். பயனர் எண்ணிக்கை, பயன்பாட்டு நேரம் (time duration), நாடு (country) ஆகியவை உங்கள் VPS-ல் சேமிக்கப்படும். Web dashboard-ல் analyze செய்து dataset-ஐ CSV/JSON ஆக download செய்யலாம்.

**GitHub Repo:** https://github.com/VathanarubanShayarukshan/Users-Analyzer

---

## ✨ அம்சங்கள் (Features)

- 🏷️ **App பெயர் → HTML code**: `python analyzer.py new "My App"` — உடனே tracking snippet கிடைக்கும்
- 🍪 **Cookie-based unique users**: ஒவ்வொரு user-க்கும் அவரது browser-ல் **ஒரே common `ua_uid` cookie** (2 வருடம்) — எல்லா apps-க்கும் ஒரே user ID, **duplicate user data இல்லை**
- ⏱️ **Usage time tracking**: tab visible + activity இருக்கும் நேரம் மட்டும் கணக்கிடப்படும் (idle 60s-க்கு மேல் pause)
- 🌍 **Country detection**: server-ல் IP-மூலம் நாடு கண்டறியப்படும் (ip-api.com, cache உடன்)
- 📈 **Web dashboard**: apps list, unique users, sessions, மொத்த/சராசரி நேரம், நாடுகள் chart, தினசரி chart, top pages
- ⬇️ **Dataset download**: Sessions/Users data-வை CSV அல்லது JSON ஆக export
- 🔄 **update.sh**: GitHub-லிருந்து clone/pull செய்து VPS-ல் ஒரே command-ல் update

---

## 🧠 எப்படி வேலை செய்கிறது?

```
[உங்கள் App browser]                [உங்கள் VPS]
 HTML snippet (tracker.js)   POST   Flask server (server.py)
 ├─ cookie: ua_uid (common)  ─────► ├─ /api/track  → SQLite (data/analyzer.db)
 ├─ session id (ஒவ்வொரு visit)      ├─ IP → Country
 ├─ active time counter             ├─ /          → Dashboard
 └─ 15s heartbeat + pagehide        └─ /export/…  → CSV / JSON download
```

- **முதல் visit**: browser-ல் UUID cookie உருவாக்கப்படும் → server-ல் புதிய user பதிவு
- **அடுத்த visits**: அதே cookie → அதே user (duplicate இல்லை), புதிய session மட்டும் சேரும்
- **Time duration**: 15 வினாடிக்கு ஒரு heartbeat; page மூடும்போது `sendBeacon` மூலம் கடைசி நேரமும் சேரும்
- Cookie அழிந்தால் localStorage backup-லிருந்து மீட்கப்படும்; இரண்டும் அழிந்தால் மட்டும் புதிய user ஆவார்

---

## 🚀 VPS-ல் Install (ஒரே command)

Ubuntu/Debian VPS-ல்:

```bash
sudo apt update && sudo apt install -y git python3 python3-venv
curl -fsSL https://raw.githubusercontent.com/VathanarubanShayarukshan/Users-Analyzer/main/update.sh -o update.sh
bash update.sh
```

இது GitHub-லிருந்து clone செய்து `~/Users-Analyzer`-ல் install செய்து server-ஐ port `5000`-ல் இயக்கும்.

Dashboard: `http://உங்கள்_VPS_IP:5000/`

> ⚠️ Firewall-ல் port 5000 open செய்யவும்: `sudo ufw allow 5000`

### systemd service ஆக இயக்க (பரிந்துரைக்கப்படுகிறது — reboot ஆனாலும் தானே start ஆகும்)

```bash
bash update.sh --service
```

### Port மாற்ற

```bash
PORT=8080 bash update.sh
```

---

## 🔄 Update செய்வது எப்படி?

GitHub-ல் புதிய code push செய்த பிறகு, VPS-ல்:

```bash
bash ~/Users-Analyzer/update.sh
```

அல்லது முதல் முறை download செய்த script மறுபடி இயக்கினாலும் போதும் — அது `git pull` + dependencies install + server restart செய்யும்.

---

## 🏷️ புதிய App-க்கு HTML Code பெறுவது

உங்கள் PC-லோ VPS-லோ:

```bash
python analyzer.py new "My Super App" --server http://உங்கள்_VPS_IP:5000
```

அல்லது interactive ஆக:

```bash
python analyzer.py new
# App பெயர் என்ன? : My Super App
# Server URL [http://localhost:5000]: http://உங்கள்_VPS_IP:5000
```

- Terminal-ல் HTML code print ஆகும் + `snippets/my-super-app.html` file-ல் சேமிக்கப்படும்
- அந்த code-ஐ உங்கள் app HTML-ன் `</body>` tag-க்கு **முன்** ஒட்டவும்
- App தானாக server-ல் பதிவாகிவிடும் — முதல் visit வந்தவுடன் dashboard-ல் தெரியும்

> 💡 Snippet generate செய்ய Flask தேவையில்லை — Python மட்டும் போதும்.

---

## 🔗 Public URL (`cf console.txt`) — tracking code-ல் embed ஆகும் URL

Web dashboard-ல் (`/create`, `/app/<id>/code`) HTML code உருவாக்கும்போது, snippet-ல் embed ஆகும் server URL ஒரு dedicated txt file-லிருந்து தானாக படிக்கப்படுகிறது:

```
Users-Analyzer/cf console.txt
```

அந்த file-ல் இயங்கும் public URL (Cloudflare quick-tunnel URL) paste செய்திருந்தால், snippet அந்த URL-ஐ உதவும். Cloudflare quick-tunnel reboot ஆகியவுடன் URL மாறும் — அப்போது `cf console.txt`-ல் URL மட்டும் புதுப்பிக்கவும்:

```text
cf quick tunnel — Users Analyzer (running public URL)
https://your-new-tunnel.trycloudflare.com
```

- URL இருந்தால்: snippet-ல் அந்த URL embed ஆகும்.
- URL இல்லையெனில்: server-ன் `request.host_url` (எ.கா. `http://உங்கள்_VPS_IP:5000`) fallback ஆகும்.
- Cloudflare tunnel URL உடன் வேறும் URLs இருந்தால், கடைசி Cloudflare URL-க்கு முன்னுரிமை.

> **Manual override:** `/create` + `/app/<id>/code` pages-ல் <em>Server URL</em> field இருக்கிறது. அங்கே URL enter செய்தால், txt file-ஐப் பாராமல் அந்த URL snippet-ல் embed ஆகும். (scheme இல்லாமல் `host` மட்டும் எழுதினால், `https://` தானாக சேர்க்கப்படும்.)

`CF_CONSOLE_FILE` environment variable மூலம் வேறு path-ல் உள்ள file-யும் சுட்டிக்காட்டலாம் (VPS-ல் `~/cf console.txt`).

---

## 🖥️ Server இயக்குவது (manual)

```bash
pip install -r requirements.txt
python analyzer.py serve --host 0.0.0.0 --port 5000
```

---

## 📈 Dashboard & Dataset Download

| URL | விளக்கம் |
|---|---|
| `/` | எல்லா apps-ன் overview |
| `/app/<app_id>` | ஒரு app-ன் முழு பகுப்பாய்வு (charts + tables) |
| `/export/<app_id>/sessions.csv` | Sessions dataset (CSV) |
| `/export/<app_id>/users.csv` | Users dataset (CSV) |
| `/export/<app_id>/sessions.json` | Sessions dataset (JSON) |
| `/export/<app_id>/users.json` | Users dataset (JSON) |
| `/healthz` | Server உயிரோடு உள்ளதா என சோதிக்க |

Dataset columns: `cookie_id`, `country`, `seconds` (duration), `started_at`, `last_seen`, `page`, `referrer` — Excel/Pandas-ல் நேரடியாக பயன்படுத்தலாம்.

---

## 📁 Project Structure

```
Users-Analyzer/
├── analyzer.py              # CLI: snippet generator + server runner
├── server.py                # Flask: tracking API + dashboard + export
├── templates/
│   ├── dashboard.html       # Apps overview
│   └── app.html             # Single app analytics + charts
├── requirements.txt
├── update.sh                # VPS install/update script (GitHub clone/pull)
├── cf console.txt           # public running URL (snippet-க்கு embed ஆகும்) — உங்கள் tunnel URL paste
├── users-analyzer.service   # systemd unit template
├── data/analyzer.db         # SQLite database (auto-உருவாகும், git-ல் இல்லை)
└── snippets/                # Generated HTML codes (git-ல் இல்லை)
```

---

## 🔒 பாதுகாப்பு குறிப்புகள்

- Dashboard-ல் இப்போது login இல்லை — உங்கள் VPS IP தெரிந்தவர்கள் பார்க்க முடியும். தேவைப்பட்டால் firewall-ல் உங்கள் IP-க்கு மட்டும் port 5000 allow செய்யவும், அல்லது nginx basic-auth பின்னால் வைக்கவும்.
- Raw IP address சேமிக்கப்படவில்லை — நாடு (country) மட்டும் தான் DB-ல் சேரும்.
- Tracking cookie first-party cookie; user cookie-ஐ அழித்தால் புதிய user ஆக தெரிவார் (browser-ன் இயல்பான வரம்பு).
- Country detection-க்கு ip-api.com (free, key தேவையில்லை) பயன்படுத்தப்படுகிறது; முடிவுகள் cache ஆகும்.

---

## 🛠️ Local Development (Windows)

```cmd
python -m venv venv
venv\Scripts\pip install -r requirements.txt
venv\Scripts\python analyzer.py serve --port 5000
```

பிறகு `http://localhost:5000/` திறக்கவும். Local traffic-க்கு country = `Local` என பதிவாகும்.

---

**Repo:** https://github.com/VathanarubanShayarukshan/Users-Analyzer
