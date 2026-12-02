"""IIIT Dharwad student help desk — a basic voice agent.

It runs in the terminal: your microphone in, your speakers out, no browser.

    uv run agent.py console

FIVE PARTS, FIVE JOBS. Every one of them is an argument to AgentSession below.

    1. VAD   Voice activity detection. Is this slice of audio speech or
             silence? It knows nothing about words. Runs inside Sarvam.
    2. STT   Speech to text, also called ASR. Audio in, words out, streamed:
             partial guesses arrive while the student is still talking.
    3. TURN  Who speaks next. Decides the student has finished and it is safe
             to answer, and cuts the agent off when the student talks over it.
    4. LLM   The only part that understands meaning. Reads the transcript plus
             the instructions below and writes one short reply.
    5. TTS   Text to speech. Turns that reply into audio, in chunks, so the
             first words play before the last words exist.

THE LATENCY BUDGET. A reply should start within 2.5 seconds of the student
stopping. Where that time goes, measured on this project:

    0.30s  Sarvam waits for this much silence before calling it end-of-speech
    0.20s  LiveKit holds the turn a little longer, in case it was only a pause
    0.31s  the chat model, measured time to its first word
    0.35s  the voice model, on a socket that is already open
           (a cold socket measured 0.87s, which is why prewarm() runs first)

The first two numbers are waiting we chose. The last two are work being done.
"""

# python-dotenv reads .env.local, so the keys never live in this file.
from dotenv import load_dotenv

from livekit import agents
from livekit.agents import Agent, AgentServer, AgentSession, TurnHandlingOptions

# One plugin, three models: Saaras listens, 105B answers, Bulbul speaks.
# It reads SARVAM_API_KEY from the environment by itself.
from livekit.plugins import sarvam

# Console mode needs only SARVAM_API_KEY. The three LIVEKIT_* values matter
# only when this agent serves real rooms (uv run agent.py dev).
load_dotenv(".env.local")


# The system prompt. The model is handed this text on every single turn, so
# every line costs a little time: keep it short.
#
# It is also the agent's entire knowledge. There is no database and no
# retrieval here, so a fact that is not written below does not exist. To
# change what the help desk knows, edit this string.
#
# Written for a voice, not a screen:
#   - one or two sentences, because a listener cannot skim
#   - no markdown, lists or emojis, because they would be read out loud
#   - addresses and numbers spelled phonetically, because punctuation is the
#     only pronunciation control we have ("dot ac dot in", "zero eight three")
#   - a rule against inventing details, because a wrong fee or hostel rule is
#     the one failure a help desk cannot afford
INSTRUCTIONS = """You are the IIIT Dharwad help desk on a phone call, giving a live demo.
Speak in plain English, one or two full sentences, then stop.
Answer the question they just asked. Do not greet again after the first hello.
If they say okay or yes, ask what they want next. If they say what, repeat the last answer in simpler words.
Never say only "the website." If you do not know, say "I don't have that detail" and name who to ask.
Do not invent building names, room locations, fees, or hostel rules.
No markdown, lists, or emojis.

Campus address: Ittigatti Road, near Sattur Colony, Dharwad, Karnataka 580009.
You do not have a map of blocks. If they ask where a block or room is, say you don't have the campus map and they should ask the security at the main gate.
Email: info at iiitdwd dot ac dot in. Admissions email: fic dot admissions at iiitdwd dot ac dot in.
Phone: zero eight three six, two two five, zero eight seven nine.
Office: Monday to Friday, 9 AM to 5:30 PM. Closed Saturday and Sunday.
B.Tech programmes: CSE, Data Science and Artificial Intelligence, ECE, and AI and Computing.
Admission for Indian students: qualify JEE Main, then take a seat through JoSAA or CSAB.
2026 physical reporting at the campus is 13 August to 18 August, with one extra day on 19 August.
Documents to bring: JoSAA or CSAB allotment letter, class 10 and class 12 mark sheets, JEE Main rank card or admit card, Aadhaar, two passport photos, the institute fee receipt, and a category or medical certificate only if it applies.
"""


class HelpDesk(Agent):
    """The persona: the instructions, plus any tools the agent may call later.

    The pipeline that carries it is the AgentSession, built further down. Keep
    the two ideas apart: this is WHO is talking, that is HOW it hears and
    speaks.
    """

    def __init__(self) -> None:
        super().__init__(instructions=INSTRUCTIONS)


# The worker process. It waits for a job — a room to join, or the fake room
# console mode creates — and runs the function below once per job.
server = AgentServer()


@server.rtc_session()
async def help_desk(ctx: agents.JobContext) -> None:
    """One call.

    Everything in here is per-session, so two students would get two of each
    model, with separate sockets and separate conversation history.
    """

    # ---- 5. TTS: the voice ------------------------------------------------
    # Built first, so its connection can be opened before anyone speaks.
    tts = sarvam.TTS(
        model="bulbul:v4-flash",
        # v4 voice ids read name_language_style. Old v3 names (shubh, ritu)
        # are rejected by v4-flash, and the call fails at the first sentence.
        speaker="aparna_en_edtech",
        # Must match the language of the text being read. Change this and you
        # must change the STT language and the speaker in the same edit.
        target_language_code="en-IN",
        speech_sample_rate=24000,       # 24 kHz for a laptop, 8000 on a phone
        output_audio_codec="linear16",  # mulaw for telephony
        pace=1.0,                       # 0.95 is calmer if it sounds rushed
        min_buffer_size=30,             # how little text to start speaking on:
                                        # smaller starts sooner, sounds choppier
        max_chunk_length=120,           # how much text to send per request
    )
    # Open the socket now. DNS, TLS and auth cost about 0.87s cold and 0.35s
    # warm. Leave this out and the greeting lags while every later reply is
    # fine — that is the signature of a prewarm that ran too late.
    tts.prewarm()

    session = AgentSession(
        # ---- 2. STT: the ears, in words ----------------------------------
        stt=sarvam.STTRealtime(
            language="en-IN",        # hi-IN for Hindi, auto to detect
            stream_type="fast",      # partial text about every 500 ms;
                                     # "balanced" is steadier but slower.
                                     # Partials are what make barge-in and
                                     # preemptive generation possible.
            mode="codemix",          # English words stay English, Indic words
                                     # keep their own script
            # ---- 1. VAD: the ears ----------------------------------------
            endpointing="vad",       # Sarvam's server-side VAD decides when
                                     # the student has stopped
            sample_rate=16000,       # must match what the transport sends
            vad_min_silence_ms=300,  # silence that ends a turn. Raise to 500
                                     # if the agent talks over students.
        ),
        # ---- 4. LLM: the brain -------------------------------------------
        llm=sarvam.LLM(
            # The conversations model: 32K context, tuned for short spoken
            # turns, fast to its first word. Plain sarvam-105b reasons better
            # but thinks before speaking, which sounds like a dead line.
            model="sarvam-105b-conversations",
            temperature=0.2,         # low, so a help desk stays predictable
            max_tokens=160,          # hard ceiling on how long it can talk
        ),
        tts=tts,
        # LiveKit ships its own VAD (Silero). We switch it off because Sarvam
        # already runs one. Two detectors disagree about the exact end of a
        # turn, and the agent then either interrupts or stalls.
        vad=None,
        # ---- 3. TURN: the manners ----------------------------------------
        turn_handling=TurnHandlingOptions(
            # Trust the recogniser's end-of-speech event instead of running a
            # local detector. This line and vad=None always travel together:
            # drop it and startup fails with "turn detector requires a VAD".
            turn_detection="stt",
            endpointing={
                "mode": "fixed",
                # Extra quiet time ADDED ON TOP of vad_min_silence_ms above.
                # 0.30 + 0.20 is about half a second before the reply starts.
                "min_delay": 0.2,
                # The longest the turn may be held while waiting for more
                # words. After this the agent answers with what it has.
                "max_delay": 1.2,
            },
            interruption={
                "enabled": True,
                "mode": "vad",     # sound is enough; don't wait for words
                "min_words": 1,    # ignores a cough, still accepts "wait".
                                   # Raise to 2 in a noisy room.
                # If the interruption turns out to be nothing — a door slam —
                # pick the sentence back up, instead of leaving the student in
                # silence holding half an answer.
                "resume_false_interruption": True,
                "false_interruption_timeout": 1.2,
            },
            # Start writing the reply from the PARTIAL transcript, before the
            # final one arrives. If the final differs, the draft is thrown
            # away: wasted tokens bought most of a second of dead air.
            preemptive_generation={"enabled": True},
        ),
        # Acoustic echo cancellation needs about a second of audio to lock on.
        # Without it, on open speakers, the mic hears the agent's own voice,
        # the VAD calls that speech, and the agent interrupts itself in a
        # loop. Headphones avoid the problem entirely.
        aec_warmup_duration=1.0,
    )

    # Wire the pipeline to the room's audio and start listening.
    await session.start(room=ctx.room, agent=HelpDesk())

    # The agent speaks first, so the student is not left wondering whether the
    # line is live. A one-off instruction, separate from INSTRUCTIONS above.
    await session.generate_reply(
        instructions="Greet the student in one sentence as the IIIT Dharwad help desk, "
        "and ask what they need."
    )


if __name__ == "__main__":
    # The CLI. `console` talks to you locally; `dev` joins real LiveKit rooms
    # and reloads on edits; `start` is the same as dev without the reloading.
    agents.cli.run_app(server)
