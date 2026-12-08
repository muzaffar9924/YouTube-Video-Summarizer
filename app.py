# ---- Cell 1: Imports and settings ----
import re

import streamlit as st
from groq import Groq
from youtube_transcript_api import YouTubeTranscriptApi

# Chat models on Groq's free plan (update this list if Groq changes it)
FREE_MODELS = ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"]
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


def get_free_models(api_key):
    # Ask Groq which models exist now. This also checks that the key works.
    available = [m.id for m in Groq(api_key=api_key).models.list().data]
    return [m for m in FREE_MODELS if m in available]


def ask_groq(api_key, model, messages):
    client = Groq(api_key=api_key)
    response = client.chat.completions.create(
        model=model,
        messages=messages,
        temperature=0.3,
        max_completion_tokens=1500,
        reasoning_effort="low" if "gpt-oss" in model else "none",
    )
    return response.choices[0].message.content


# ---- Cell 4: Step 1 (API key), Step 2 (model), Step 3 (video) ----
with st.sidebar:
    st.header("⚙️ Configuration")
    api_key = st.text_input("Step 1: Enter your Groq API key", type="password").strip()
    st.markdown("[Get a free key](https://console.groq.com/keys)")

    model = None
    if api_key:
        try:
            models = get_free_models(api_key)
            if models:
                model = st.selectbox("Step 2: Select a free AI model", models)
                st.success("Ready!")
            else:
                st.error("No listed free model is available. Update FREE_MODELS.")
        except Exception as e:
            st.error(f"Could not connect to Groq: {e}")

if not model:
    st.info("👈 Enter your Groq API key in the sidebar to start.")
    st.stop()

st.subheader("Step 3: Summarize a video")
url = st.text_input("YouTube link")
pasted = st.text_area("...or paste a transcript here", height=150)


# ---- Cell 5: Make the summary ----
if st.button("Summarize", type="primary"):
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
            st.session_state.summary = ask_groq(api_key, model, [{"role": "user", "content": prompt}])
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
            with st.spinner("Thinking... (the free plan may make you wait)"):
                answer = ask_groq(api_key, model, [system, *recent, new_message])
            st.chat_message("assistant").markdown(answer)
            st.session_state.chat += [new_message, {"role": "assistant", "content": answer}]
        except Exception as e:
            st.error(f"Groq error: {e}")
