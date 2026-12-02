# Call Flow Students

A basic voice agent for first-year students. You talk in the terminal. [LiveKit](https://docs.livekit.io/agents/) runs the session. [Sarvam](https://docs.sarvam.ai/) listens (Saaras), answers (`sarvam-105b-conversations`), and speaks (Bulbul).

The agent is [agent.py](agent.py), commented block by block. The notes behind it are [docs/how-to-build-a-voice-tutor.md](docs/how-to-build-a-voice-tutor.md), also as a PDF: [docs/conversation-ai-pipeline.pdf](docs/conversation-ai-pipeline.pdf).

## What you need first

- **Python 3.10 or newer.** This project is on 3.13. Check with `python --version`; if that prints nothing, use `py --version`.
- **A Sarvam API key** from [dashboard.sarvam.ai](https://dashboard.sarvam.ai). One key covers speech-to-text, chat and text-to-speech.
- **A microphone and headphones.** Headphones matter: on open speakers the agent hears its own voice and interrupts itself.

Nothing else. Console mode does not touch LiveKit Cloud, so you do not need a LiveKit account to talk to the agent.

## Setup

The short way, in PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File setup.ps1
```

Or the same four steps by hand:

```powershell
python -m venv .venv                              # 1. make the environment
.venv\Scripts\python.exe -m pip install -r requirements.txt   # 2. install
copy .env.example .env.local                      # 3. keys
.venv\Scripts\python.exe agent.py console         # 4. talk to it
```

Open `.env.local` after step 3 and paste your key into `SARVAM_API_KEY=`. The install in step 2 pulls a few hundred megabytes and takes a couple of minutes.

### Activating, if you prefer short commands

Calling `.venv\Scripts\python.exe` directly always works and never needs activation. If you would rather type `python`, activate the environment first:

```powershell
.venv\Scripts\Activate.ps1      # PowerShell
.venv\Scripts\activate.bat      # cmd.exe
```

If PowerShell refuses with *running scripts is disabled on this system*, either allow it for this window with `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`, or skip activation and keep using the full path. Activation lasts for that one terminal window; `deactivate` ends it.

### Check the install

```powershell
.venv\Scripts\python.exe -c "import livekit.plugins.sarvam, dotenv; print('ok')"
```

## Run it

```powershell
.venv\Scripts\python.exe agent.py console
```

The agent greets you first. Talk; it answers. Ctrl+C hangs up.

Two other modes use the same code: `agent.py dev` joins real LiveKit rooms and reloads when you edit the file, and `agent.py start` is the same without reloading. Both need a [LiveKit Cloud](https://cloud.livekit.io) project and the three `LIVEKIT_*` values in `.env.local`. A dashboard join token (the long `eyJ...` string) is not the API secret.

## The files

| file | what it is |
| --- | --- |
| `agent.py` | The whole agent: prompt, the five models, turn handling |
| `requirements.txt` | The two packages to install |
| `requirements-lock.txt` | Every transitive package, pinned, for an identical environment |
| `setup.ps1` | The setup steps above, in one script |
| `.env.example` | Template for `.env.local`, which is git-ignored |
| `docs/` | The pipeline notes and their PDF |
| `pyproject.toml`, `uv.lock`, `.python-version` | Left over from the uv setup. Harmless; pip does not read them. |

## When something is wrong

| you see | fix |
| --- | --- |
| `python` is not recognised | Use `py` instead, or reinstall Python with *Add to PATH* ticked |
| `No module named livekit` | You are using system Python. Use `.venv\Scripts\python.exe`, or activate first |
| `running scripts is disabled` | `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`, or skip activation |
| An auth error on the first reply | `SARVAM_API_KEY` in `.env.local` is empty or wrong |
| The agent interrupts itself | Use headphones, or turn the speakers down |
| `turn detector requires a VAD` | `turn_detection="stt"` is missing from `turn_handling` in `agent.py` |

A turn is budgeted under 2.5 seconds after the student stops: 0.30s of silence, 0.20s of hold, then the chat and speech models. A direct test of the chat model reached the first word in 0.31s.
