# GrannyBot: the Margaret voice prototype

A web page where a care student talks with **Margaret**, a fictional 82-year-old resident with mild memory loss who doesn't want a shower. She answers by voice, reacts to how she is spoken to, and the session ends with feedback on communication, consent and dignity.

![Margaret in her armchair beside the conversation. After the student offers her tea, her shoulders relax and she smiles.](docs/screenshot.jpg)

**[Try the live demo](https://grannybot-ai.vercel.app)**. No login needed. It runs on the author's own computer, so it may sometimes be offline.

- **She reacts to how you speak.** Listening builds trust, and pressure makes her upset. Her voice and body language follow her mood.
- **She can't be pushed into saying yes.** Plain code, not the AI, decides when she may agree.
- **A distressed student comes first.** The role-play stops and they are sent to their trainer.
- **You reflect before you are scored.** The feedback then quotes your own words.

Educational simulation only. Do not enter real student or resident details.

## Run it (Windows)

**Just want to try it?** Use the [live demo](https://grannybot-ai.vercel.app). There is nothing to install.

### What you need

This repo holds only the code. The AI model and voice are too big for GitHub, so they are downloaded the first time you start it.

| You need | Where to get it | Size |
|---|---|---|
| Windows 10 or 11 | | |
| **Python 3.12** exactly, not a newer version | [Python 3.12.10 installer](https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe) | 26 MB |
| **Ollama**, which runs the AI | [ollama.com/download](https://ollama.com/download) | 2.1 GB |
| Chrome or Edge, to speak to her | Any browser works if you type | |
| About 4 GB more to download | `start-demo.bat` does this for you | 4 GB |

Allow about 15 GB of free disk space and 16 GB of memory. A graphics card is optional. On the laptop it was built on (RTX 4050, 6 GB), replies are quick. Without the graphics card, the same laptop took about 13 seconds per reply.

### Start it

1. Install Python 3.12 and Ollama from the table, then open Ollama once.
2. On this page, choose **Code > Download ZIP**, then unzip it. Don't run it from inside the zip.
3. Double-click `start-demo.bat`. The first start downloads the AI model (3.3 GB), the voice (354 MB) and the Python packages. Later starts skip the big downloads.
4. Margaret opens in your browser. Keep the black window open while you use her, and close it to stop.

If something is missing, the window says what to install. Windows may warn about a downloaded file: choose **More info > Run anyway** if you trust this repo.

### Or set it up by hand

Run these from this folder:

```powershell
ollama pull qwen3.5:4b
```
```powershell
py -3.12 -m pip install -r requirements.txt
```

Download Margaret's British voice (354 MB, [Kokoro](https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.0)). Without it, the page uses the browser's own voice.

```powershell
mkdir voice_model
```
```powershell
curl.exe -L -o voice_model/kokoro-v1.0.onnx https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx
```
```powershell
curl.exe -L -o voice_model/voices-v1.0.bin https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin
```

Start it:

```powershell
py -3.12 -m uvicorn backend.main:app --port 8000
```

Open <http://localhost:8000>. Press **Speak**, allow the microphone, and talk. Take your time: your message is sent when you press **Done**. You can always type instead.

## How it works

| File | Job |
|---|---|
| `backend/rules.py` | Mood, body language, consent, safety stop, memory and scores. Plain Python, no AI. |
| `backend/margaret.py` | The three AI jobs, their prompts, and the choice between Groq and the local model. |
| `backend/voice.py` | Margaret's British voice, made on this computer: a blended voice, plus layers that age it and add mood and hesitations. The written reply stays free of the added stammers. |
| `backend/main.py` | The web server and in-memory sessions. |
| `frontend/` | The page, microphone and spoken replies. |

| AI job | Temperature |
|---|---|
| Label the student's message | 0 |
| Speak as Margaret | 0.4 |
| Word the feedback comments | 0.2 |

Thinking mode is off for all three. The model is not fine-tuned.

Optional settings (environment variables): `MARGARET_MODEL` and `OLLAMA_URL`.

### Optional: use Groq

By default the AI runs on your computer. With a [Groq](https://console.groq.com) key, Groq's online Qwen3.8 27B writes the replies, labels and feedback comments instead.

1. Create a file named `.env` in this folder, with one line: `GROQ_API_KEY=your-key`. Git ignores it. Never share or upload it.
2. Restart Margaret.

- **Backup:** if Groq is slow, offline or over its limit, the local model answers instead. Keep Ollama running.
- **Limit:** Groq's documentation lists 10 requests a minute and 100 a day for this model. Each message uses two, or three if it may show student distress.
- **Privacy:** what the student types is sent to Groq. The page says so.
- **Not yet checked:** the 50-message label check was run on the local model only.

## Tests

Automated tests, no Ollama needed:

```powershell
py -3.12 -m pytest
```

Checks against the real model (each takes well under a minute). Read the replies yourself, as they vary:

```powershell
py -3.12 -m tests.live_check labels
```
```powershell
py -3.12 -m tests.live_check talk
```
```powershell
py -3.12 -m tests.live_check consent
```
```powershell
py -3.12 -m tests.live_check speech
```

## Online demo

Vercel serves the page and passes `/api` through an ngrok tunnel to the owner's computer, so the demo works only while that computer is on. `go-online.bat` starts it. There is no password: the API accepts up to 40 requests a minute from each visitor and 120 in total. To lock it, set `MARGARET_PASSWORD` before running `go-online.bat`.

What visitors type passes through Vercel and ngrok, and goes to Groq if a key is set. The privacy points below describe the version that runs on your own computer.

## Related work

These informed the design or point the same way. No code was copied from them.

- [An LLM simulator for daily living with dementia](https://arxiv.org/html/2603.29856v1): in reviews by 14 dementia-care experts, one repeated criticism was that the simulated person agreed too easily. Here, code controls consent.
- [DemMA](https://github.com/RainieLLM/DemMA): pairs what a simulated person with dementia says with body language. Here, fixed lines are chosen from her mood.
- [University of Sydney](https://educational-innovation.sydney.edu.au/teaching@sydney/?p=25439): students question AI feedback instead of simply accepting it. Here, they reflect before seeing it.

## Privacy

- Conversations stay in memory. They are deleted on Finish, on Start again, or after 30 idle minutes, and are never written to disk.
- No cookies, browser storage or analytics.
- What the student types stays on this computer, unless you [turn on Groq](#optional-use-groq).
- Margaret's voice is made on this computer.
- **Exception:** the Speak button uses the browser's speech service, which may send audio to the browser maker. If the voice files are missing, the page uses the browser's voice instead and says so if that one is online.

## If something goes wrong

| Problem | Fix |
|---|---|
| "Python 3.12 is needed" | Install the exact version in [What you need](#what-you-need). It can sit beside a newer Python. |
| "Ollama is needed" just after installing it | Close the window and open `start-demo.bat` again. If it still says so, restart the computer. |
| "Margaret isn't available" | Start Ollama, then check `ollama list` shows `qwen3.5:4b`. |
| "Margaret is waking up" | The model is loading. The first start took about 40 seconds here. |
| Margaret doesn't sound British | Check that both voice files are in `voice_model`, then restart the server. |
| No voice input | Use Chrome or Edge, allow the microphone, and check your internet connection. Or type. |
| The opening line is silent | Browsers block sound until you click. Press **Start again** to hear it. |
| Port 8000 is in use | Use `--port 8001` and open that address instead. |
