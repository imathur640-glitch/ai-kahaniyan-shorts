# AI की कहानियाँ — Daily Automated YouTube Shorts

रोज़ **शाम 7:00 बजे IST** (`13:30 UTC`) GitHub Actions से अपने-आप:
1. नई हिंदी **AI की कहानी** चुनता/बनाता है (बिना दोहराए)
2. **फ्री नेचुरल हिंदी वॉइसओवर** (`edge-tts` — `hi-IN-MadhurNeural`, ElevenLabs की ज़रूरत नहीं)
3. **1080×1920, 30fps YouTube Shorts** वीडियो बनाता है (साइ-फाई न्यूरल-नेटवर्क बैकग्राउंड, साफ़ देवनागरी सबटाइटल्स, स्मूथ ज़ूम, प्रोग्रेस बार और कॉपीराइट-फ्री एंबियंट म्यूज़िक)
4. **Zapier Webhook** या **Direct YouTube Data API v3** से आपके चैनल पर अपलोड कर देता है

---

## सिर्फ 1 बार सेटअप करें (फिर 100% ऑटोमैटिक)

### 1) इस कोड को GitHub रिपॉजिटरी पर डालें
पब्लिक या प्राइवेट रिपॉजिटरी बनाएँ (पब्लिक रिपॉजिटरी में GitHub Actions पूरी तरह फ्री है और Zapier को MP4 का पब्लिक डाउनलोड लिंक भी अपने-आप मिल जाता है)।

### 2) अपलोड का तरीका चुनें (`Repo Settings → Secrets and variables → Actions → Secrets`)

#### विकल्प A: Zapier Webhook (आसान)
1. Zapier में नया Zap बनाएँ:
   - **Trigger:** `Webhooks by Zapier` → `Catch Hook` → **Webhook URL** कॉपी करें
   - **Action:** `YouTube` → `Upload Video` → अपना YouTube चैनल कनेक्ट करें
   - फ़ील्ड्स मैप करें:
     - **Video:** `video_url`
     - **Title:** `title`
     - **Description:** `description`
     - **Tags:** `tags`
     - **Privacy Status:** `privacy_status`
2. GitHub Secrets में यह Secret जोड़ें:
   - `ZAPIER_WEBHOOK_URL` = आपका Zapier Catch Hook URL

*(GitHub Actions हर बार वीडियो को public GitHub Release पर डालकर उसका सीधा डाउनलोड लिंक Zapier को भेज देता है — कोई अलग क्लाउड स्टोरेज नहीं चाहिए! नोट: इसके लिए रिपॉजिटरी **public** रखें ताकि Zapier उस MP4 लिंक को डाउनलोड कर सके।)*

#### विकल्प B: Direct YouTube Data API v3 (बेस्ट — 100% फ्री, बिना Zapier लिमिट के)
1. Google Cloud Console में नया प्रोजेक्ट बनाकर **YouTube Data API v3** enable करें।
2. OAuth Desktop Client बनाकर `client_secret.json` डाउनलोड करें और 1 बार चलाएँ:
   ```bash
   python scripts/get_youtube_token.py client_secret.json
   ```
3. GitHub Secrets में ये 3 Secrets डालें:
   - `YOUTUBE_CLIENT_ID`
   - `YOUTUBE_CLIENT_SECRET`
   - `YOUTUBE_REFRESH_TOKEN`

### 3) अनलिमिटेड रोज़ नई कहानियाँ (वैकल्पिक)
- बिना किसी API key के भी `data/stories.json` में **15 तैयार हिंदी AI कहानियाँ** शामिल हैं।
- अगर आप चाहते हैं कि **हमेशा नई-नई AI कहानियाँ** बनें, तो GitHub Secrets में `GEMINI_API_KEY` जोड़ दें — बस!

### 4) पहला टेस्ट रन
GitHub पर **Actions → Daily AI Stories YouTube Short (7 PM IST) → Run workflow** पर क्लिक करें (`dry_run: true` से पहले बिना अपलोड किए वीडियो चेक कर सकते हैं)।

---

## वॉइस या समय बदलना
- **आवाज़ बदलें:** GitHub Variables में `TTS_VOICE` सेट करें (`hi-IN-MadhurNeural` पुरुष आवाज़ | `hi-IN-SwaraNeural` महिला आवाज़)।
- **चैनल हैंडल:** `CHANNEL_HANDLE` (जैसे `@YourChannel`)
- **समय बदलें:** `.github/workflows/daily-shorts.yml` में `cron: "30 13 * * *"` (`13:30 UTC` = शाम 7:00 बजे IST)।

---

## लोकल टेस्ट
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python scripts/run_daily.py --dry-run --no-record --story-id ai-001
```
तैयार वीडियो `output/latest_short.mp4` और कवर `output/*_cover.png` में मिलेगा।
