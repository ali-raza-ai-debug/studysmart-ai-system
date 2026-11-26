# StudySmart AI: Lead Generation and Content Automation System

An end-to-end AI system I built and run for a real student-support brand ([@studysmart.uol](https://instagram.com/studysmart.uol)).
It **creates daily Instagram videos with a team of AI agents**, **captures leads with an AI chatbot**, and **sends every lead to Google Sheets and Gmail automatically**, all orchestrated with **n8n**.

🌐 Live website with AI chat: https://ali-raza-ai-debug.github.io/studysmart/

<!-- Screenshots: put images in a docs/ folder and they will show here -->
| Website and AI chat | n8n automation | AI agents running |
|---|---|---|
| ![Website](docs/website.png) | ![n8n](docs/n8n.png) | ![Agents](docs/agents.png) |

---

## What it does

| Part | What happens | Tools |
|---|---|---|
| **AI chatbot** | A visitor chats on the website. The bot asks what they need (subject, service), collects name and WhatsApp, and saves the lead | n8n AI Agent, Gemini, Chat Trigger |
| **Lead pipeline** | Every lead is cleaned, added to Google Sheets and sent to Gmail as an alert within seconds | n8n Webhook, Google Sheets, Gmail (OAuth) |
| **Daily video factory** | Every night, tomorrow's short and long Reels are written, reviewed and produced with voice, music and captions, then emailed | Python, Gemini, edge-tts, FFmpeg, Pillow |
| **Weekly planning team** | Every Sunday, AI agents analyse Instagram results, scout trends on the web and plan next week's topics | Gemini with Google Search grounding |

## The AI agent team

```
DAILY (10 pm)                          WEEKLY (Sunday 8 pm)
 Planner (content_plan.json)            Analyst     -> reads Instagram insights, finds what works
   -> Writer    : writes scripts        Trend scout -> searches the web for student trends
   -> Reviewer  : checks facts, hook,   Planner     -> plans next Mon to Sun from both reports
                  timing, brand rules,                 and updates the content plan
                  fixes and scores /10
   -> Producer  : renders 1080x1920 video
                  with voice + music
   -> Publisher : n8n emails the files
```

- **Writer** produces structured JSON scenes (title, point, bullets, prediction, call to action).
- **Reviewer** is a second model pass that acts as a strict editor: it fixes factual errors, weak hooks and timing, and enforces brand and ethics rules (tutoring and guidance only).
- **Analyst** combines plain maths (engagement rate per theme, weighted by saves, shares and DMs) with an LLM summary, so the numbers are never invented.
- **Trend scout** uses Gemini with Google Search grounding for current exam seasons and topics.
- **Planner** never overwrites topics the owner already chose.
- Every LLM call has model fallback and retries; scripts are validated before rendering.

## Tech stack

`Python` · `n8n` · `Google Gemini` · `LLM agents` · `Google Sheets API` · `Gmail API (OAuth2)` · `FFmpeg` · `Pillow` · `edge-tts` · `Cloudflare Tunnel` · `GitHub Pages` · `HTML/CSS/JS`

## Results

- From an idea to a live, working system (website, chatbot, lead pipeline and video automation) in under a week
- Daily content runs on its own: about 2 minutes of the owner's time per day instead of hours of scripting and editing
- Every enquiry is captured in one sheet, with no lost DMs

## Project structure

```
agents.py          the AI agents (writer, reviewer, trend scout, analyst, planner)
daily.py           daily pipeline: topic -> script -> review -> videos + captions
weekly_plan.py     weekly pipeline: analyst + trend scout + planner
videomaker.py      renders 1080x1920 videos with voice and music
content_plan.json  the content calendar
data/insights.csv  Instagram results, filled in weekly
n8n/               n8n workflows (leads, daily videos, weekly plan)
```

## Setup guide

## Part 1: Make videos on your laptop

### One-time setup (Windows)
1. Install **Python** from python.org (tick "Add Python to PATH").
2. Install **FFmpeg** (it builds the video). Open Command Prompt and run:
   ```
   winget install Gyan.FFmpeg
   ```
   Close and reopen Command Prompt, then check with `ffmpeg -version`.
3. In this folder, run:
   ```
   pip install pillow edge-tts
   ```
   `edge-tts` is a free AI voice (it needs internet). Without it, videos are made without a voice.

### Make a video
```
python videomaker.py videos/day01_short.py
python videomaker.py videos/day01_long.py --voice
```
The video appears in `output/`. `--voice` adds an English AI voiceover from each scene's `say` text.

### Background music
1. Download a free, royalty-free instrumental (e.g. Pixabay Music → "lofi" or "corporate", or the YouTube Audio Library).
2. Save it as `music/background.mp3`.
3. Add `--music`:
   ```
   python videomaker.py videos/day02_long.py --voice --music
   ```
   The music plays softly under the voice (fades in and out). Louder or quieter: `--music-volume 0.08` (quiet) to `0.2` (louder).

### Make a new video
Copy a script in `videos/`, rename it (e.g. `day02_long.py`) and change the text. Scene types:

| Type | What it shows |
|---|---|
| `title` | Small gold heading, big headline, optional gold second line and subtitle |
| `nested` | Boxes inside boxes (e.g. AI > ML > Deep Learning > LLMs) |
| `point` | Numbered point with explanation and an example card |
| `predict` | A sentence with a blank and bars for each answer |
| `bullets` | Heading and a list that appears line by line |
| `cta` | Logo, closing line and a "Link in bio" button |

`seconds` sets how long a scene stays on screen. Give people about 1 second per 3 words to read.

### Posting
Add the music **inside Instagram** when you post (low volume, about 10–20%). Never put a song into the video file.

---

## Part 2: n8n lead workflow

### Start n8n
1. Install **Node.js LTS** from nodejs.org.
2. In Command Prompt: `npx n8n` → type `y` → open http://localhost:5678 → create your account.
   Keep that window open while n8n runs.

### The leads sheet
1. Open Google Sheets → new sheet → name the file **StudySmart Leads**.
2. Rename the tab at the bottom to **Leads**.
3. File → Import → upload `n8n/leads_sheet_template.csv` → "Replace current sheet". Row 1 now has the column names.

### Import the workflow
In n8n: **Overview → Create workflow → ⋯ menu (top right) → Import from File** → choose `n8n/studysmart_new_lead.json`.

The workflow:
```
Form: add lead by hand  → Tidy form lead ─┐
                                          ├→ Save to Leads sheet → Email alert to Ali
Webhook: lead from bot  → Tidy bot lead  ─┘
```
- **Form**: until the AI bot is ready, you add each WhatsApp lead with a quick form.
- **Webhook**: the AI bot will send leads here automatically later.

### Connect Google Sheets (one time, free, no card needed)
1. Go to console.cloud.google.com → create a project "StudySmart n8n".
2. **APIs & Services → Library** → enable **Google Sheets API** and **Google Drive API**.
3. **OAuth consent screen** → External → app name "StudySmart n8n" → your email → add yourself under **Test users**.
4. **Credentials → Create credentials → OAuth client ID** → Web application.
   Authorized redirect URI: copy it from n8n (in the Google Sheets credential window; usually
   `http://localhost:5678/rest/oauth2-credential/callback`).
5. Copy the **Client ID** and **Client secret** into n8n's Google Sheets credential → **Sign in with Google**.
6. Open the **Save to Leads sheet** node → paste your sheet's link in **Document** → Sheet: **Leads**.

### Connect email alerts (Gmail)
1. Your Google account → Security → turn on 2-Step Verification → **App passwords** → create one for "n8n".
2. In the **Email alert to Ali** node → new SMTP credential:
   Host `smtp.gmail.com`, Port `465`, SSL on, User = your Gmail, Password = the app password.
3. Replace `YOUR_GMAIL@gmail.com` with your Gmail in **From** and **To**.

### Test it
- Form: open the **Form** node → **Test step** → fill it in → check that the sheet gets a row and you get an email.
- Webhook (as the bot will do it): click **Test workflow**, then in Command Prompt:
  ```
  curl -X POST http://localhost:5678/webhook-test/new-lead -H "Content-Type: application/json" -d "{\"name\":\"Test Student\",\"type\":\"Student\",\"subject\":\"Law\",\"whatsapp\":\"03000000000\",\"city\":\"Islamabad\",\"source\":\"Day 1 AI video\",\"message\":\"Need help with IRAC\"}"
  ```
When both work, click **Active** (top right) so it runs all the time while n8n is open.

**Never share or upload** your Google client secret, app password or n8n credentials.


---

## Part 3: Daily video robot (automatic)

`daily.py` reads today's topic from `content_plan.json`, asks Gemini to write both scripts,
builds the short and long videos with voice + music, and writes `output/<date>_captions.txt`.

One-time setup:
1. `pip install google-genai`
2. Copy `.env.example` to `.env` and put your Gemini key in it.
3. Test: `python daily.py` (or `python daily.py --date 2026-11-26`).

Automatic every morning (n8n):
1. Start n8n with `start_n8n.bat` (add your tunnel link after it if the website chat is running):
   `start_n8n.bat https://xxxx.trycloudflare.com/`
2. Import `n8n/studysmart_daily_videos.json`.
3. In **Email to Ali**, choose your Gmail credential and put your address in **To**.
4. Publish. Every night at 10 pm: tomorrow's videos are made and emailed to you (one email each for the short, long, captions and review files).

The laptop must be on, with n8n running, at 10 pm.


## Part 4: Your AI team (agents)

Every day `daily.py` runs two agents:

| Agent | Job |
|---|---|
| Writer | writes the short and long video scripts for today's topic |
| Reviewer | checks facts, the hook, timing and brand rules, fixes problems and gives a score out of 10 |

The reviewer's notes are saved in `output/<date>_review.txt`. Read them before posting.
To skip the reviewer: `python daily.py --no-review`.

Every Sunday `weekly_plan.py` runs three agents:

| Agent | Job |
|---|---|
| Analyst | reads `data/insights.csv` and finds which themes get the most saves, shares, follows and DMs |
| Trend scout | searches the web for exam seasons and topics students care about this week |
| Planner | plans next Monday to Sunday using the analyst and trend scout reports |

### Fill in your numbers (5 minutes every Sunday)

Open `data/insights.csv` in Excel. Add one row per post from Instagram Insights:

```
date,kind,theme,topic,views,likes,saves,shares,follows,dms
2026-11-24,short,CS and AI,ChatGPT predicts,1200,80,40,10,5,2
```

`kind` is short or long. `theme` must match the theme in content_plan.json. Save it as CSV.
If the file is empty, the planner still works using trends only.

### Run it

```
python weekly_plan.py            # read output/weekly_plan_<date>.md first
python weekly_plan.py --apply    # also add next week's topics to content_plan.json
```

Days you already planned are never replaced unless you add `--overwrite`.

### Automatic every Sunday

Import `n8n/studysmart_weekly_plan.json` in n8n, put your Gmail in the email node, choose your Gmail credential, then Publish.
