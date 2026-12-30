# PeakCut (compact)

Turn long videos and live streams into captioned vertical clips, ready to post. It runs on your own computer, with
your own AI key.

Paste a YouTube, Twitch or Kick link (or upload a file) and PeakCut finds the moments worth clipping, cuts them to
9:16, adds word-by-word captions and a hook, and can post them to your connected accounts. It can also record a
live stream and clip the highlights while the stream is still running.

This is a smaller copy of [PeakCut by Haziq Qasmi](https://peakcut.live), cut down to clipping, live clipping, the
Studio editor and posting. Sign-in, the admin dashboard, campaigns, Discover, feedback, the public pages, the
update checker and the server (Docker) setup were taken out.

## What it does

- **Clips from any video.** Transcribes the audio, asks an AI which moments would hold a stranger's attention, and
  renders each one with captions in one of 23 ready-made styles, or a style of your own. Let it decide how many clips,
  how long and how good, or set that yourself, and tell the AI in your own words what to look for.
- **Layouts for every video.** Fill the screen, split two people, game with the facecam on top, or follow the speaker.
- **Fix it by hand.** Mark a part of the video to clip it yourself, re-trim a clip in seconds, or open it in the Studio
  for cuts, text and music.
- **Live clipping.** Records a stream into a rolling buffer and clips as it happens, using loudness, chat activity
  and the transcript. Clip any part from the live timeline, or pause the AI while the stream keeps recording.
- **Several languages.** Hears English, Arabic and Russian. Captions can be translated into other languages, with fonts
  for Urdu, Hindi, Cyrillic and Vietnamese.
- **Workspaces per creator.** Channels, clip settings, posting rules and an activity log for each creator you clip.
- **Posting.** Paste one [Zernio][zernio] key to post to YouTube, Instagram, TikTok, X, LinkedIn and Threads, or use
  your own developer apps. Then queue or auto-post finished clips, with spacing and daily caps (see
  [Posting your clips](#posting-your-clips)).
- **No sign-in.** It opens straight into the dashboard, on this computer only.
- **Your own AI.** Gemini, OpenAI, Grok, Groq, OpenRouter, Claude, a local model through Ollama, or anything that
  speaks the OpenAI chat format. A working AI key is needed: without one, no clips are made.

### Buffered quality review (optional)

Off by default. Turn it on for a streamer under their settings, **How the AI decides**. Instead of reacting to
jumps and phrases, PeakCut waits for a batch of 10 to 15 minutes, looks at frames and the transcript together, and
makes at most one clip, only when two checks approve it. Many batches give no clip. It uses your own score,
length and clips-per-hour settings. It needs an AI model that can look at pictures, and sends frames of the stream
to your AI service, which usually costs more per check than words alone. The AI sees still frames, not video, so it
can miss quick or quiet moments. A moment already clipped by hand is not clipped again.

## Quick start

You need Python 3.10 or newer and `ffmpeg`. On Windows: `winget install Gyan.FFmpeg`. On a Mac: `brew install ffmpeg`.
On Linux: `sudo apt install ffmpeg`. PeakCut finds it by itself and tells you in the dashboard if it is missing.

Put PeakCut in a short folder that stays put: `C:\peakcut` on Windows, `~/peakcut` on a Mac or Linux. Not inside a
temporary folder or an AI assistant's workspace: those get cleaned up, and on Windows a folder that deep stops the
speech model from loading (Windows can't open files whose full path is over 260 characters). If an AI assistant
installs it for you, it should ask you where to put it first ([AGENTS.md](AGENTS.md) tells it to).

On Windows:

```bash
git clone <this repository> C:\peakcut
```

```bash
cd C:\peakcut
```

On a Mac or Linux:

```bash
git clone <this repository> ~/peakcut
```

```bash
cd ~/peakcut
```

```bash
pip install -r requirements.txt
```

Start the server:

```bash
python -m studio.server
```

The first start downloads the speech model by itself (about 480 MB, once).

Open http://127.0.0.1:8765. There is no sign-in: it opens straight into the dashboard. Open the **AI** page (the AI card at the bottom of the sidebar), choose
your AI service, paste your key and press **Save and test** (see [Choose your AI](#choose-your-ai)).

## Choose your AI

PeakCut needs a chat model that can return JSON. The easy way is in the dashboard: the **AI** page. Pick the
service, paste your key, press **Find models** to choose from the service's own list, then **Save and test**. The
key is kept in the data folder on your machine and is never shown again.

If you prefer a file (or run a server), the same three things can go in `.env`. What is saved in the dashboard wins:

```ini
PEAKCUT_AI_PROVIDER=gemini
PEAKCUT_AI_MODELS=gemini-3.5-flash-lite,gemini-3.1-flash-lite
PEAKCUT_AI_KEY=your-key-here
```

**Which Gemini model.** Older models may be refused for new keys: on the **AI** page, press **Find models** to see what
yours can use.

| `PEAKCUT_AI_PROVIDER` | Service | Where to get a key |
|---|---|---|
| `gemini` | Google Gemini | https://aistudio.google.com/apikey |
| `openai` | OpenAI | https://platform.openai.com/api-keys |
| `xai` | Grok (xAI) | https://console.x.ai |
| `groq` | Groq | https://console.groq.com/keys |
| `openrouter` | OpenRouter (many models, one key) | https://openrouter.ai/keys |
| `anthropic` | Claude | https://console.anthropic.com |
| `deepseek` | DeepSeek | https://platform.deepseek.com/api_keys |
| `mistral` | Mistral | https://console.mistral.ai/api-keys |
| `together`, `fireworks`, `cerebras`, `nvidia` | Hosted open models | each service's own site |
| `moonshot`, `qwen` | Kimi, Qwen | each service's own site |
| `lmstudio` | A model on your own machine, no key | https://lmstudio.ai |
| `ollama` | A model on your own machine, no key | https://ollama.com |
| `custom` | Any OpenAI-compatible address: also set `PEAKCUT_AI_BASE_URL` | |

- `PEAKCUT_AI_MODELS` is the model id exactly as the service names it. Model names change often, so check the
  service's current list. Several ids separated by commas are tried in order, which gives you a fallback.
- A fast, inexpensive model is the right choice. A one-hour video is read in about four requests.
- You pay the AI service directly for what you use. The **AI** page in the app shows how many requests and
  tokens each video took.
- Speech to text does not use the AI service. It runs on your own machine, so audio never leaves it.

### Videos in Arabic

PeakCut hears English by default. To clip videos in Arabic, add the Arabic speech model once in
**Settings → Speech models** (about 107 MB), or choose **Arabic** under Options when adding a video and PeakCut
offers to download it. Set a creator's language on their Setup page so their live recordings use it too.
It understands Modern Standard Arabic and everyday dialects, and the AI turns English words said in between
back into English. Captions on the clips are in English.

### Videos and streams in Russian

Choose **Russian** in the same places (Options, a creator's Setup, or **Settings → Speech models**). Russian is
heard with GigaAM v3 by Sber (about 170 MB), which also puts in punctuation and capital letters. Captions, headings,
titles and hashtags stay in Russian, in Cyrillic letters. A caption font without Cyrillic letters is swapped for the
closest one that has them (Montserrat, Oswald or Russo One), for Russian text only. On a live stream, saying
"клипни", "клипайте", "заклипайте" and the like works like "clip it". "Клип" on its own does not, since it can mean
a music video.

## Settings

Everything is set through environment variables, normally in a `.env` file next to this README.
[`.env.example`](.env.example) lists every setting with a short explanation. The ones that matter first:

| Setting | What it is for |
|---|---|
| `PEAKCUT_AI_PROVIDER`, `PEAKCUT_AI_MODELS`, `PEAKCUT_AI_KEY` | The AI that picks clips and writes titles (or set it in the dashboard) |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Optional: connecting YouTube |
| `PEAKCUT_DATA` | Where videos, clips and the database are kept (default `./data`) |
| `ZERNIO_API_KEY` | Post through Zernio with one key (see [Posting your clips](#posting-your-clips)) |

`.env`, the `secrets/` folder and all user data are ignored by git. Keep keys there, never in the code.

## Posting your clips

PeakCut can post finished clips for you, by hand, on a schedule, or by itself as they are made. There are two ways to
set it up. Both stay available, and you can use them side by side.

### Recommended: Zernio, one key for six networks

[Zernio][zernio] posts to YouTube, Instagram, TikTok, X, LinkedIn and Threads through one API
key, so you don't have to register a developer app with each network.

1. [Get a free key from Zernio][zernio]: https://zernio.com
