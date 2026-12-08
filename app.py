# ---- Cell 1: Imports and settings ----
import re

import streamlit as st
from groq import Groq
from youtube_transcript_api import YouTubeTranscriptApi

MODEL = "openai/gpt-oss-120b"
MAX_CHARS = 16000  # keeps us inside Groq's free token limit

st.set_page_config(page_title="YouTube Summarizer", page_icon="🎬")
st.title("🎬 YouTube Video Summarizer")


# ---- Cell 2: Get the transcript from a YouTube link ----
def get_video_id(url):
    match = re.search(r"(?:v=|youtu\.be/|shorts/|live/|embed/)([\w-]{11})", url)
    return match.group(1) if match else None


def get_transcript(video_id):
    api = YouTubeTranscriptApi()
    # Take English if it exists, otherwise the first available language
    available = list(api.list(video_id))
    chosen = next((t for t in available if t.language_code.startswith("en")), available[0])
    return " ".join(line.text for line in chosen.fetch())


# ---- Cell 3: Talk to Groq ----
def shorten(text):
    if len(text) <= MAX_CHARS:
        return text
    # Long video: take 8 equal pieces from start to end
    size = MAX_CHARS // 8
    step = (len(text) - size) // 7
    return " ... ".join(text[i * step : i * step + size] for i in range(8))


def ask_groq(api_key, messages):
    client = Groq(api_key=api_key)
    response = client.chat.completions.create(
        model=MODEL,
        messages=messages,
        temperature=0.3,
        max_completion_tokens=1500,
        reasoning_effort="low",
    )
    return response.choices[0].message.content


# ---- Cell 4: Sidebar and inputs ----
with st.sidebar:
    st.header("⚙️ Configuration")
    api_key = st.text_input("Enter your Groq API key", type="password")
    st.markdown("[Get a free key](https://console.groq.com/keys)")

url = st.text_input("YouTube link")
pasted = st.text_area("...or paste a transcript here", height=150)


# ---- Cell 5: Make the summary ----
if st.button("Summarize", type="primary"):
    if not api_key:
        st.error("Please enter your Groq API key in the sidebar.")
        st.stop()

    # Forget the previous video
    st.session_state.pop("summary", None)
    st.session_state.chat = []

    transcript = pasted.strip()
    if not transcript:
        video_id = get_video_id(url)
        if not video_id:
            st.error("Enter a valid YouTube link or paste a transcript.")
            st.stop()
        try:
            with st.spinner("Getting transcript..."):
                transcript = get_transcript(video_id)
        except Exception as e:
            st.error("Could not get the transcript. Please paste it in the box instead.")
            st.caption(str(e))
            st.stop()

    if len(transcript) > MAX_CHARS:
        st.info("Long video: the summary uses samples from across the transcript.")
    st.session_state.transcript = shorten(transcript)

    prompt = (
        "Summarize this video transcript in simple English. "
        "Use exactly these headings: ## Overview, ## Key Points (bullets), ## Conclusion.\n\n"
        + st.session_state.transcript
    )
    try:
        with st.spinner("Summarizing..."):
            st.session_state.summary = ask_groq(api_key, [{"role": "user", "content": prompt}])
    except Exception as e:
        st.error(f"Groq error: {e}")


# ---- Cell 6: Show the summary and answer follow-up questions ----
if "summary" in st.session_state:
    st.markdown(st.session_state.summary)
    st.divider()
    st.subheader("💬 Ask about the video")

    for msg in st.session_state.chat:
        st.chat_message(msg["role"]).markdown(msg["content"])

    question = st.chat_input("Your question")
    if question:
        st.chat_message("user").markdown(question)
        system = {
            "role": "system",
            "content": "Answer using only this video transcript. If the answer "
            "is not in it, say so.\n\n" + st.session_state.transcript,
        }
        new_message = {"role": "user", "content": question}
        recent = st.session_state.chat[-4:]  # remember the last 2 Q&As
        try:
            if not api_key:
                raise ValueError("Enter your API key in the sidebar.")
            with st.spinner("Thinking... (the free plan may make you wait)"):
                answer = ask_groq(api_key, [system, *recent, new_message])
            st.chat_message("assistant").markdown(answer)
            st.session_state.chat += [new_message, {"role": "assistant", "content": answer}]
        except Exception as e:
            st.error(f"Groq error: {e}")
