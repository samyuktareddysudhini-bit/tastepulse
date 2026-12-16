import os
import streamlit as st
from dotenv import load_dotenv
from hindsight_client import Hindsight
from groq import Groq
from sample_reviews import REVIEW_BATCHES

load_dotenv()

st.set_page_config(page_title="TastePulse — Restaurant Memory Agent", page_icon="🍽️", layout="wide")

st.title("🍽️ TastePulse: AI Restaurant Feedback Agent")
st.caption("Stores weekly customer reviews in Hindsight Memory and answers any manager question using historical + current context.")

hindsight_key = os.getenv("HINDSIGHT_API_KEY", "")
groq_key = os.getenv("GROQ_API_KEY", "")
bank_id = os.getenv("HINDSIGHT_BANK_ID", "tastepulse")

if not hindsight_key or not groq_key:
    st.warning("⚠️ Add your HINDSIGHT_API_KEY and GROQ_API_KEY inside the .env file to start.")
    st.stop()

hs = Hindsight(base_url="https://api.hindsight.vectorize.io", api_key=hindsight_key)
llm = Groq(api_key=groq_key)

def get_chat_model():
    preferred = ["llama-3.3-70b-versatile", "llama-3.1-8b-instant", "qwen/qwen3-32b", "mixtral-8x7b-32768", "gemma2-9b-it"]
    available = [m.id for m in llm.models.list().data if not any(k in m.id.lower() for k in ["whisper", "guard", "tts", "orpheus", "audio", "embed", "safeguard"])]
    for p in preferred:
        if p in available:
            return p
    return available[0] if available else "llama-3.1-8b-instant"

col1, col2 = st.columns([1.1, 1.1])

with col1:
    st.subheader("1. Store New Customer Reviews")
    preset = st.selectbox("Load a Demo Week (or choose Custom Input):", ["Custom Input"] + list(REVIEW_BATCHES.keys()))
    default_text = "" if preset == "Custom Input" else REVIEW_BATCHES[preset].strip()
    reviews_text = st.text_area("Customer Reviews Batch", value=default_text, height=200, placeholder="Paste new customer reviews here...")

    if st.button("💾 Save Reviews to Hindsight Memory"):
        if not reviews_text.strip():
            st.error("Please enter or select some reviews first.")
        else:
            with st.spinner("Saving reviews into Hindsight memory..."):
                try:
                    hs.retain(
                        bank_id=bank_id,
                        content=f"Restaurant Customer Reviews ({preset}):\n{reviews_text}",
                        context="restaurant_customer_reviews"
                    )
                    st.success(f"✅ Saved '{preset}' to Hindsight memory!")
                except Exception as e:
                    st.error(f"Could not save to Hindsight: {e}")

    st.divider()
    st.subheader("2. Ask Any Question About Your Restaurant")
    manager_question = st.text_input(
        "Your Question:",
        placeholder="e.g., Which dishes are getting spice complaints? or How did delivery times change from Week 1 to Week 3?"
    )

    if st.button("🧠 Ask TastePulse", type="primary"):
        if not manager_question.strip():
            st.error("Please type a question first.")
        else:
            with st.spinner("Searching Hindsight memory for relevant reviews..."):
                try:
                    recalled = hs.recall(
                        bank_id=bank_id,
                        query=manager_question,
                        limit=12
                    )
                    past_memories = [m.text for m in getattr(recalled, "results", [])]
                except Exception as e:
                    past_memories = []
                    st.warning(f"Memory recall note: {e}")

            with st.spinner("Answering your specific question..."):
                memory_block = "\n".join(f"- {m}" for m in past_memories) if past_memories else "No stored reviews found in Hindsight yet."
                current_box = reviews_text.strip() if reviews_text.strip() else "None provided in box."

                prompt = f"""You are TastePulse, an intelligent Restaurant Operations & Customer Feedback Analyst.

STORED HISTORICAL MEMORIES FROM HINDSIGHT:
{memory_block}

CURRENTLY VISIBLE REVIEWS IN EDITOR (IF ANY):
{current_box}

MANAGER'S SPECIFIC QUESTION:
{manager_question}

INSTRUCTIONS:
- Directly and specifically answer ONLY the manager's question above. Do NOT use a generic canned template.
- Cite exact customer names, dates, dishes, ratings, and week-over-week trends from the reviews as evidence.
- If the question asks for fixes or recommendations, tailor them strictly to the topic asked.
- If there is no data in the reviews about what the manager asked, say so clearly."""

                chat = llm.chat.completions.create(
                    model=get_chat_model(),
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0.3
                )
                st.session_state["last_question"] = manager_question
                st.session_state["last_report"] = chat.choices[0].message.content
                st.session_state["last_memories"] = past_memories

with col2:
    st.subheader("3. Answer & Recalled Memories")
    if "last_question" in st.session_state:
        st.markdown(f"**Question:** *{st.session_state['last_question']}*")
        st.markdown(st.session_state["last_report"])
        st.divider()
        with st.expander(f"🔍 Memories Recalled from Hindsight ({len(st.session_state['last_memories'])} items)", expanded=False):
            if st.session_state["last_memories"]:
                for item in st.session_state["last_memories"]:
                    st.markdown(f"- {item}")
            else:
                st.caption("No memories recalled yet—save a week of reviews on the left first!")
    else:
        st.info("1. Pick a demo week on the left and click **Save Reviews to Hindsight Memory**.\n\n2. Type any specific question below it and click **Ask TastePulse**!")
