# Conversation AI pipeline

A voice agent is a pipeline. Audio goes in. Audio comes out. Text sits in the middle so a chat model can think.

Four stages. Three of them are Sarvam models. LiveKit is the pipe around them.

| stage | job | in this project |
| --- | --- | --- |
| Transport | Move mic and speaker audio. Decide whose turn it is. | LiveKit room + `AgentSession` |
| STT | Speech to text, including partial text while the student is still talking. | Saaras realtime, `sarvam.STTRealtime` |
| LLM | Read the transcript and write a short reply. | `sarvam-105b-conversations` |
| TTS | Turn the reply into audio and stream it back. | Bulbul, `bulbul:v4-flash` |

```text
mic audio
  |  LiveKit room
  v
Saaras STT          saaras:v3-realtime
  |  transcript
  v
LLM                 sarvam-105b-conversations
  |  reply text
  v
Bulbul TTS          bulbul:v4-flash
  |  audio chunks
  v
speaker
```

One turn, in order:

1. The student speaks. LiveKit sends audio frames to Saaras.
2. Saaras emits partial transcripts. `stream_type="fast"` is about every 500 ms. Partials are what make barge-in work.
3. Silence lasts `vad_min_silence_ms` (400). Sarvam marks end of speech.
4. LiveKit holds the turn for `min_delay` (0.25 s) in case the student was only pausing.
5. The LLM writes the reply. With `preemptive_generation` it can start from the partial, before the final transcript.
6. Bulbul speaks the first sentence as soon as the LLM emits it. The rest follows.
7. If the student talks again, playout stops.

The pipeline object is one `AgentSession`. The plugin `livekit-plugins-sarvam` already calls the three APIs. You pass the models.

```python
session = AgentSession(
    stt=sarvam.STTRealtime(language="en-IN", stream_type="fast"),
    llm=sarvam.LLM(model="sarvam-105b-conversations"),
    tts=sarvam.TTS(model="bulbul:v4-flash", target_language_code="en-IN"),
    vad=None,  # Saaras already detects speech; a second detector would fight it
    turn_handling=TurnHandlingOptions(turn_detection="stt"),
)
```

`vad=None` and `turn_detection="stt"` belong together. Sarvam detects speech on the server. LiveKit trusts that end-of-speech event instead of running its own Silero detector.

**Test.** Point at each arrow and name the stage. A pass is four names: LiveKit, Saaras, 105B Conversations, Bulbul. The code block above is the same four, in the same order.

---

## 2. Keys

Base URL: `https://api.sarvam.ai`

Header on every Sarvam call:

```text
api-subscription-key: YOUR_SARVAM_API_KEY
```

Chat also accepts `Authorization: Bearer YOUR_SARVAM_API_KEY`. The LiveKit plugin reads `SARVAM_API_KEY` from the environment.

Three different LiveKit values. They are not interchangeable.

| name | what it is |
| --- | --- |
| `LIVEKIT_URL` | Project socket, `wss://<project>.livekit.cloud` |
| `LIVEKIT_API_KEY` | Public id of the key, looks like `API...` |
| `LIVEKIT_API_SECRET` | Shown once, when the key is created. The agent signs tokens with this. |
| join token | A short `eyJ...` string for one room. Dies in about 15 minutes. The agent does not use it. |

The dashboard masks the secret with dots after you leave the create screen. Dots are not the secret. If you missed it, revoke the key and create a new one.

```text
LIVEKIT_URL=wss://your-project.livekit.cloud
LIVEKIT_API_KEY=
LIVEKIT_API_SECRET=
SARVAM_API_KEY=
```

Put that in `.env.local`. Do not commit it. `.env.example` stays empty.

**Test.** Open `.env.local`. All four lines have real values, and none of them start with `eyJ`.

---

## 3. Speech to text (Saaras)

File upload is the small test. Live calls use a socket instead.

```bash
curl -X POST https://api.sarvam.ai/speech-to-text ^
  -H "api-subscription-key: %SARVAM_API_KEY%" ^
  -F "file=@question.wav" ^
  -F "model=saaras:v4" ^
  -F "language_code=en-IN" ^
  -F "mode=transcribe"
```

Read `transcript` in the JSON.

| mode | result |
| --- | --- |
| `transcribe` | Same language the student spoke |
| `translate` | Pushed toward English |
| `codemix` | English words stay English, Indic words stay in their script |
| `translit` | Roman letters |
| `verbatim` | Closest to the spoken words, fillers kept |

The tutor uses the realtime socket, not this file call.

```text
wss://api.sarvam.ai/speech-to-text-realtime/ws
model: saaras:v3-realtime   (fixed, you do not pass it)
```

```python
stt = sarvam.STTRealtime(
    language="en-IN",       # hi-IN for a Hindi lesson, auto to detect
    stream_type="fast",     # partial text about every 500 ms
    mode="transcribe",      # codemix when a sentence mixes Hindi and English
    endpointing="vad",      # Sarvam decides the student has stopped
    sample_rate=16000,
    vad_min_silence_ms=400,
)
```

`stream_type="fast"` is what lets the tutor stop when the student interrupts. `"balanced"` waits longer. On this API, Odia is `or-IN`.

**Test.** Record one sentence to `question.wav` and run the curl. A pass is JSON with your sentence in `transcript`. A wrong language means `language_code` does not match the audio.

---

## 4. Chat (the reply)

```bash
curl -X POST https://api.sarvam.ai/v1/chat/completions ^
  -H "api-subscription-key: %SARVAM_API_KEY%" ^
  -H "Content-Type: application/json" ^
  -d "{\"model\":\"sarvam-105b-conversations\",\"messages\":[{\"role\":\"user\",\"content\":\"What is a variable? Reply in two short sentences.\"}]}"
```

The words you want are `choices[0].message.content`.

| model | use |
| --- | --- |
| `sarvam-105b-conversations` | Voice. Short turns. 32K context. This is the tutor. |
| `sarvam-105b` | Harder reasoning. 128K context. Thinks before the first word, so it feels slower on a call. |

Same call in Python. Install `sarvamai` only for this test. The agent does not need it.

```python
from sarvamai import SarvamAI

client = SarvamAI(api_subscription_key="YOUR_SARVAM_API_KEY")
reply = client.chat.completions(
    model="sarvam-105b-conversations",
    messages=[{"role": "user", "content": "Explain a variable in one sentence."}],
)
print(reply.choices[0].message.content)
```

In the agent the plugin picks `/v1` for the conversational model. You only pass the model id.

```python
llm = sarvam.LLM(model="sarvam-105b-conversations")
```

**Test.** The curl prints one or two spoken sentences, not a markdown list. If the body is an auth error, `SARVAM_API_KEY` is empty or wrong.

---

## 5. Text to speech (Bulbul)

Bulbul turns one reply into audio. The plugin streams it, so the student hears the start of the sentence while the rest is still generating.

```python
tts = sarvam.TTS(
    model="bulbul:v4-flash",          # needs livekit-plugins-sarvam >= 1.8.6
    speaker="aparna_en_edtech",       # lowercase, must belong to this model
    target_language_code="en-IN",     # must match the text
    speech_sample_rate=24000,         # 8000 only on a phone line
    output_audio_codec="linear16",
    pace=0.95,                        # a bit slower for class
    min_buffer_size=30,
    max_chunk_length=150,
)
tts.prewarm()
```

`prewarm()` opens the connection before the greeting, so the first sentence is not cold.

| if this happens | switch to |
| --- | --- |
| v4 rejects the speaker | `model="bulbul:v3"` and a v3 name such as `shubh` |
| you want the v4 default voice | `shubh_enhi_ads` |
| Hindi lesson | `target_language_code="hi-IN"` and a Hindi persona such as `ritu_hi_customer` |

v3 names (`shubh`, `ritu`) fail on `bulbul:v4-flash`. v4 ids look like `name_language_style`. Voice list: [Bulbul voices](https://docs.sarvam.ai/api/api-guides-tutorials/models/bulbul).

TTS languages include `en-IN`, `hi-IN`, `bn-IN`, `ta-IN`, `te-IN`, `kn-IN`, `ml-IN`, `mr-IN`, `gu-IN`, `pa-IN`, `od-IN`. When you change language, change STT `language`, TTS `target_language_code`, and the speaker together.

**Test.** Start the agent (section 7). The greeting is speech, not silence. If the first line is slow and later lines are fine, `prewarm()` did not run before `session.start`.

---

## 6. Install

- Python 3.10 or newer
- [uv](https://docs.astral.sh/uv/getting-started/installation/)
- LiveKit CLI on Windows: `winget install LiveKit.LiveKitCLI`
- A [LiveKit Cloud](https://cloud.livekit.io) project
- A [Sarvam](https://dashboard.sarvam.ai) key

Stay on Agents 1.x. Agents 2.0 is beta and renames `AgentSession`.

```toml
# pyproject.toml
dependencies = [
    "livekit-agents[sarvam]>=1.8.6,<2",
    "python-dotenv>=1.0",
]
```

```powershell
lk cloud auth
copy .env.example .env.local
uv sync
```

**Test.** `uv run python -c "import livekit.plugins.sarvam as s; print(s.__name__)"` prints `livekit.plugins.sarvam`.

---

## 7. The agent

Whole file: `agent.py`. Read it in the blocks below.

### Lesson text

The model sees this every turn. Keep it short. Two or three sentences, then one question. No markdown, lists, or emojis, because those would be spoken. One hint on a wrong answer, then wait. Change the subject by editing `LESSON` only.

```python
LESSON = "variables in Python: a name that stores a value"

TUTOR_INSTRUCTIONS = f"""You are a patient voice tutor for first-year college students.
Today's lesson is: {LESSON}.

Speak in short sentences, two or three at a time, then ask one small check question.
Use simple words a first-year student already knows.
If the student speaks Hindi, answer in simple Hindi. If they speak English, answer in simple English.
When they are wrong, say what was close, give one hint, and let them try again.
When they are right, say so, then take one small step forward.
Stay on this lesson. If they wander off, bring them back with one friendly sentence.
Do not use markdown, lists, asterisks, or emojis. Everything you write will be spoken aloud.
"""


class Tutor(Agent):
    def __init__(self) -> None:
        super().__init__(instructions=TUTOR_INSTRUCTIONS)
```

Other lessons:

```python
LESSON = "Ohm's law: voltage equals current times resistance"
LESSON = "the difference between a list and a tuple in Python"
```

### Server

One join runs `tutor()` once. `agent_name` is the name a phone dispatch rule will use later.

```python
server = AgentServer()

@server.rtc_session(agent_name="first-year-tutor")
async def tutor(ctx: agents.JobContext) -> None:
    ...
```

### Session

Ears, brain, and voice from the notes above. Two settings belong together:

- `vad=None` so LiveKit does not also start its Silero detector. Two detectors disagree about when the student stopped.
- `turn_detection="stt"` inside `turn_handling`, so LiveKit trusts Sarvam's end-of-speech.

`min_delay` is extra quiet time after Sarvam already heard silence. 400 ms plus 0.25 s is about 0.65 s before the tutor answers. Raise both if the tutor cuts students off. Lower `min_delay` toward 0.2 if it feels slow.

`min_words: 1` ignores a cough and still accepts "wait".

```python
session = AgentSession(
    stt=sarvam.STTRealtime(
        language="en-IN",
        stream_type="fast",
        mode="transcribe",
        endpointing="vad",
        sample_rate=16000,
        vad_min_silence_ms=400,
    ),
    llm=sarvam.LLM(model="sarvam-105b-conversations"),
    tts=tts,
    vad=None,
    turn_handling=TurnHandlingOptions(
        turn_detection="stt",
        endpointing={"mode": "fixed", "min_delay": 0.25, "max_delay": 2.0},
        interruption={
            "enabled": True,
            "mode": "vad",
            "min_words": 1,
            "resume_false_interruption": True,
            "false_interruption_timeout": 1.5,
        },
        preemptive_generation={"enabled": True},
    ),
    aec_warmup_duration=3.0,  # browser mic + speakers; echo cancellation needs a moment
)
```

### Greeting

The tutor speaks first.

```python
await session.start(room=ctx.room, agent=Tutor())
await session.generate_reply(
    instructions="Greet the student by name only if they already said it. "
    "Welcome them, say today's lesson in one sentence, and ask if they are ready."
)
```

### Run

```python
if __name__ == "__main__":
    agents.cli.run_app(server)
```

```powershell
uv run agent.py dev
```

Open the console link. Start a session. Allow the microphone. Ctrl+C stops it.

`uv run agent.py start` keeps a production-style process on your machine. `dev` is the one to use while the prompt is changing. Leaving your laptop is [Deploy to LiveKit Cloud](https://docs.livekit.io/agents/ops/deployment/).

**Test.** Three spoken checks.

1. Ask what a variable is. The answer is short and ends with a question.
2. Give a wrong definition. You get one hint, not the full answer.
3. Interrupt the tutor mid-sentence. It stops.

---

## 8. Hindi

Change listening, speaking, and the lesson text together.

```python
stt = sarvam.STTRealtime(language="hi-IN", stream_type="fast", mode="transcribe")

tts = sarvam.TTS(
    model="bulbul:v4-flash",
    speaker="ritu_hi_customer",
    target_language_code="hi-IN",
)
```

Mixed Hindi and English in one sentence: keep `language="en-IN"` or `"hi-IN"`, and set `mode="codemix"`.

**Test.** Say one Hindi sentence. The transcript and the spoken reply are Hindi. English words in the reply mean the instructions still say "answer in English", or the TTS language code is still `en-IN`.

---

## 9. Browser session and a phone call

This session is a LiveKit room. The student publishes a mic track. The agent publishes a speaker track. No phone company is in the path.

A real call is the same agent plus a SIP trunk and a dispatch rule aimed at `agent_name="first-year-tutor"`. Phone audio changes:

```python
tts = sarvam.TTS(
    speech_sample_rate=8000,
    output_audio_codec="mulaw",
    pace=0.92,
)
# and on STT / turn handling:
# vad_min_silence_ms=500
# min_delay=0.3
```

Do the browser tutor first. Walkthrough: [LiveKit telephony](https://docs.livekit.io/telephony/).

---

## 10. When it feels wrong

| you hear | change |
| --- | --- |
| Tutor talks over the student | `vad_min_silence_ms=500`, `min_delay=0.35` |
| Long gap after the student stops | `stream_type="fast"`, `min_delay=0.2`, `prewarm()` before `start` |
| Noise stops the tutor | interruption `min_words=2` |
| Wrong transcript language | set STT `language`; `mode="codemix"` for mixed speech |
| Wrong spoken language | `target_language_code` must match the reply text |
| "turn detector requires a VAD" | `vad=None` is set, and `turn_detection="stt"` is missing inside `turn_handling` |
| Only the greeting is slow | `prewarm()` ran too late |

Sarvam bills each realtime speech connection. A dropped socket does not resume inside the same stream. The session opens a new one.

---

## 11. Not in this version

- No score, no saved transcript, no login. The room forgets the student on leave.
- No textbook file. The tutor knows the `LESSON` string plus the model.
- No phone number.
- One language per process. Switching Tamil and Hindi TTS inside one room needs a choice before the session starts.

---

## 12. Check yourself

Answer, then look.

1. Which Sarvam model listens, which one writes, which one speaks?
2. Why is `vad=None` set?
3. Why is a join token not enough to run `agent.py`?
4. Where do you change the subject of the class?
5. What is `min_delay` added to?

Answers.

1. Saaras realtime listens. `sarvam-105b-conversations` writes. Bulbul speaks.
2. Sarvam already detects speech. A second detector (Silero) would disagree about the end of the turn.
3. The agent signs its own tokens with `LIVEKIT_API_SECRET`. The `eyJ...` token is a 15-minute pass for one room.
4. The `LESSON` string in `agent.py`.
5. Sarvam's `vad_min_silence_ms`. Both are quiet time before the tutor replies.

---

## Links

- [Sarvam API introduction](https://docs.sarvam.ai/api-reference/introduction)
- [Saaras](https://docs.sarvam.ai/api/api-guides-tutorials/models/saaras)
- [Realtime speech to text](https://docs.sarvam.ai/api/api-guides-tutorials/speech-to-text/realtime-streaming)
- [Chat completions](https://docs.sarvam.ai/api/token-factory/chat-completions)
- [Bulbul](https://docs.sarvam.ai/api/api-guides-tutorials/models/bulbul)
- [Sarvam on LiveKit](https://docs.sarvam.ai/api/integration/livekit-production-best-practices)
- [LiveKit Sarvam STT](https://docs.livekit.io/agents/models/stt/sarvam/)
- [LiveKit Sarvam TTS](https://docs.livekit.io/agents/models/tts/sarvam/)
- [LiveKit Sarvam LLM](https://docs.livekit.io/agents/models/llm/sarvam/)
- [Voice AI quickstart](https://docs.livekit.io/agents/start/voice-ai/)
