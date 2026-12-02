"""IIIT Dharwad student help desk — a basic voice agent.

It runs in the terminal: your microphone in, your speakers out, no browser.
Sarvam listens, answers, and speaks. LiveKit drives the turn-taking.
A turn is budgeted to start within 2.5 seconds after the student stops:

- 0.30s  Sarvam end-of-speech silence
- 0.20s  LiveKit hold, in case they were only pausing
- 0.31s  chat model, measured time to the first word
- 0.35s  speech model once the socket is already warm
            (a cold socket measured 0.87s, which is why prewarm runs first)

Talk to it:  uv run agent.py console
"""

from dotenv import load_dotenv

from livekit import agents
from livekit.agents import Agent, AgentServer, AgentSession, TurnHandlingOptions
from livekit.plugins import sarvam

load_dotenv(".env.local")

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
    def __init__(self) -> None:
        super().__init__(instructions=INSTRUCTIONS)


server = AgentServer()


@server.rtc_session()
async def help_desk(ctx: agents.JobContext) -> None:
    tts = sarvam.TTS(
        model="bulbul:v4-flash",
        speaker="aparna_en_edtech",
        target_language_code="en-IN",
        speech_sample_rate=24000,
        output_audio_codec="linear16",
        pace=1.0,
        min_buffer_size=30,
        max_chunk_length=120,
    )
    tts.prewarm()

    session = AgentSession(
        stt=sarvam.STTRealtime(
            language="en-IN",
            stream_type="fast",
            mode="codemix",
            endpointing="vad",
            sample_rate=16000,
            vad_min_silence_ms=300,
        ),
        llm=sarvam.LLM(
            model="sarvam-105b-conversations",
            temperature=0.2,
            max_tokens=160,
        ),
        tts=tts,
        vad=None,
        turn_handling=TurnHandlingOptions(
            turn_detection="stt",
            endpointing={"mode": "fixed", "min_delay": 0.2, "max_delay": 1.2},
            interruption={
                "enabled": True,
                "mode": "vad",
                "min_words": 1,
                "resume_false_interruption": True,
                "false_interruption_timeout": 1.2,
            },
            preemptive_generation={"enabled": True},
        ),
        aec_warmup_duration=1.0,
    )

    await session.start(room=ctx.room, agent=HelpDesk())
    await session.generate_reply(
        instructions="Greet the student in one sentence as the IIIT Dharwad help desk, "
        "and ask what they need."
    )


if __name__ == "__main__":
    agents.cli.run_app(server)
