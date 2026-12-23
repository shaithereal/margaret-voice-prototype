# Margaret voice prototype

A web page where a care student talks with **Margaret**, a fictional 82-year-old resident with mild memory loss who doesn't want a shower. She answers by voice, reacts to how she is spoken to, and the session ends with feedback on communication, consent and dignity.

Educational simulation only. Do not enter real student or resident details.

## Run it (Windows)

You need Python 3.12, [Ollama](https://ollama.com), and Chrome or Edge for voice. It was built and tested on an RTX 4050 laptop GPU with 6 GB; without a GPU, replies will be much slower.

**Easiest way:** install Python 3.12 and Ollama, download this repo (**Code > Download ZIP**, then unzip it), and double-click `start-demo.bat`. It downloads whatever is missing (about 4 GB the first time), starts Margaret and opens her in your browser. Close its window to stop. Windows may warn about a downloaded file: choose **More info > Run anyway** if you trust this repo.

**Or set it up by hand.** Run these from this folder:

```powershell
ollama pull qwen3.5:4b
```
```powershell
python -m pip install -r requirements.txt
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
python -m uvicorn backend.main:app --port 8000
```

Open <http://localhost:8000>. Press **Speak**, allow the microphone, and talk. Your message is sent when you stop. You can always type instead.

## How it works

| File | Job |
|---|---|
| `backend/rules.py` | Mood, consent, safety stop, memory and scores. Plain Python, no AI. |
| `backend/margaret.py` | The three Qwen jobs and their prompts. |
| `backend/voice.py` | Margaret's British voice, made on this computer: a blended voice, plus layers that age it and add mood and hesitations. The written reply stays free of the added stammers. |
| `backend/main.py` | The web server and in-memory sessions. |
| `frontend/` | The page, microphone and spoken replies. |

| Qwen job | Temperature |
|---|---|
| Label the student's message | 0 |
| Speak as Margaret | 0.4 |
| Word the feedback comments | 0.2 |

Thinking mode is off for all three. The model is not fine-tuned.

Optional settings (environment variables): `MARGARET_MODEL` and `OLLAMA_URL`.

## Tests

Automated tests, no Ollama needed:

```powershell
python -m pytest
```

Checks against the real model (each takes well under a minute). Read the replies yourself, as they vary:

```powershell
python -m tests.live_check labels
```
```powershell
python -m tests.live_check talk
```
```powershell
python -m tests.live_check consent
```
```powershell
python -m tests.live_check speech
```

## Privacy

- Conversations stay in memory. They are deleted on Finish, on Start again, or after 30 idle minutes, and are never written to disk.
- No cookies, browser storage, analytics or API keys.
- What the student types stays on this computer.
- Margaret's voice is made on this computer.
- **Exception:** the Speak button uses the browser's speech service, which may send audio to the browser maker. If the voice files are missing, the page uses the browser's voice instead and says so if that one is online.

## If something goes wrong

| Problem | Fix |
|---|---|
| "Margaret isn't available" | Start Ollama, then check `ollama list` shows `qwen3.5:4b`. |
| "Margaret is waking up" | The model is loading. The first start took about 40 seconds here. |
| Margaret doesn't sound British | Check that both voice files are in `voice_model`, then restart the server. |
| No voice input | Use Chrome or Edge, allow the microphone, and check your internet connection. Or type. |
| The opening line is silent | Browsers block sound until you click. Press **Start again** to hear it. |
| Port 8000 is in use | Use `--port 8001` and open that address instead. |
