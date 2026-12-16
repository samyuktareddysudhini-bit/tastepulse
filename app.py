import os
import inspect
import streamlit as st
from dotenv import load_dotenv
from groq import Groq

load_dotenv()

st.set_page_config(
    page_title="TastePulse — Restaurant Memory Agent",
    page_icon="🍽️",
    layout="wide",
)

def get_secret(name: str, default: str = "") -> str:
    val = os.getenv(name, "")
    if not val:
        try:
            val = st.secrets.get(name, "")
        except Exception:
            val = ""
    return str(val).strip().strip('"').strip("'")

HINDSIGHT_API_KEY = get_secret("HINDSIGHT_API_KEY")
GROQ_API_KEY = get_secret("GROQ_API_KEY")
HINDSIGHT_BANK_ID = get_secret("HINDSIGHT_BANK_ID", "tastepulse") or "tastepulse"
HINDSIGHT_BASE_URL = get_secret("HINDSIGHT_BASE_URL", "https://api.hindsight.vectorize.io")

DEFAULT_REVIEWS = {
    "Week 1": (
        "- Dine-in: Paneer butter masala was rich and flavorful, service was quick. (4.5/5)\n"
        "- Delivery: Gravy leaked slightly in the container during transit. (3/5)\n"
        "- Takeout: Garlic naan was soft and warm, very happy with the portion. (5/5)\n"
        "- Delivery: Order arrived 15 minutes late on Friday evening. (3/5)"
    ),
    "Week 2": (
        "- Delivery: Curry container lid came loose again and spilled into the bag. (2/5)\n"
        "- Dine-in: Starter presentation and staff friendliness were great. (4.5/5)\n"
        "- Delivery: Took 50 minutes on Saturday night; food was only lukewarm. (2.5/5)\n"
        "- Takeout: Biryani taste was spot-on, though raita cup leaked slightly. (4/5)"
    ),
    "Week 3": (
        "- Delivery: Major spill in the delivery bag—half the curry was lost. (1.5/5)\n"
        "- Delivery: Weekend delivery delays are getting worse, waited over an hour. (1.5/5)\n"
        "- Dine-in: Loved the dessert and ambiance, tables were clean. (4.5/5)\n"
        "- Delivery: Packaging seal feels weak for hot curries during busy hours. (2/5)"
    ),
}

if "local_memories" not in st.session_state:
    st.session_state["local_memories"] = []

def init_hindsight():
    if not HINDSIGHT_API_KEY:
        return None, "Missing HINDSIGHT_API_KEY in Secrets."
    try:
        from hindsight_client import Hindsight
        sig = inspect.signature(Hindsight.__init__)
        kwargs = {}
        if "api_key" in sig.parameters:
            kwargs["api_key"] = HINDSIGHT_API_KEY
        if "base_url" in sig.parameters:
            kwargs["base_url"] = HINDSIGHT_BASE_URL
        client = Hindsight(**kwargs)
        return client, None
    except Exception as e:
        return None, str(e)

def save_to_hindsight(week_label: str, review_text: str):
    content = f"[{week_label} Customer Reviews]\n{review_text.strip()}"
    # Always keep a local copy so multi-week demo never fails
    st.session_state["local_memories"] = [
        m for m in st.session_state["local_memories"] if not m.startswith(f"[{week_label} ")
    ]
    st.session_state["local_memories"].append(content)

    client, err = init_hindsight()
    if not client:
        return False, err

    try:
        # Ensure bank exists if method is available
        if hasattr(client, "create_bank"):
            try:
                client.create_bank(bank_id=HINDSIGHT_BANK_ID, name="TastePulse Restaurant Feedback")
            except Exception:
                pass

        retain_sig = inspect.signature(client.retain)
        params = retain_sig.parameters
        kwargs = {}
        if "bank_id" in params:
            kwargs["bank_id"] = HINDSIGHT_BANK_ID
        if "content" in params:
            kwargs["content"] = content
        elif "text" in params:
            kwargs["text"] = content
        if "context" in params:
            kwargs["context"] = f"Restaurant feedback batch for {week_label}"

        if kwargs:
            client.retain(**kwargs)
        else:
            client.retain(HINDSIGHT_BANK_ID, content)
        return True, None
    except Exception as e:
        return False, str(e)

def recall_from_hindsight(query_text: str):
    recalled_items = []
    hs_error = None
    client, err = init_hindsight()
    if client:
        try:
            recall_sig = inspect.signature(client.recall)
            params = recall_sig.parameters
            kwargs = {}
            if "bank_id" in params:
                kwargs["bank_id"] = HINDSIGHT_BANK_ID
            if "query" in params:
                kwargs["query"] = query_text
            elif "text" in params:
                kwargs["text"] = query_text
            if "limit" in params:
                kwargs["limit"] = 10
            elif "top_k" in params:
                kwargs["top_k"] = 10

            res = client.recall(**kwargs) if kwargs else client.recall(HINDSIGHT_BANK_ID, query_text)

            raw_list = []
            if isinstance(res, list):
                raw_list = res
            elif hasattr(res, "results") and res.results:
                raw_list = res.results
            elif hasattr(res, "memories") and res.memories:
                raw_list = res.memories
            elif isinstance(res, dict):
                raw_list = res.get("results") or res.get("memories") or []

            for item in raw_list:
                if isinstance(item, str):
                    recalled_items.append(item)
                elif isinstance(item, dict):
                    recalled_items.append(item.get("text") or item.get("content") or str(item))
                else:
                    recalled_items.append(
                        getattr(item, "text", None) or getattr(item, "content", None) or str(item)
                    )
        except Exception as e:
            hs_error = str(e)
    else:
        hs_error = err

    # Merge any session-saved weeks not yet indexed in Hindsight Cloud
    for local_mem in st.session_state["local_memories"]:
        if local_mem not in recalled_items:
            recalled_items.append(local_mem)

    return recalled_items, hs_error

def get_groq_response(question: str, memories: list[str]) -> str:
    if not GROQ_API_KEY:
        return "Missing `GROQ_API_KEY` in Streamlit Secrets."
    client = Groq(api_key=GROQ_API_KEY)

    # Pick an active Groq model dynamically
    preferred = [
        "llama-3.3-70b-versatile",
        "openai/gpt-oss-120b",
        "qwen/qwen3-32b",
        "llama-3.1-8b-instant",
    ]
    chosen_model = preferred[0]
    try:
        available = {m.id for m in client.models.list().data}
        for candidate in preferred:
            if candidate in available:
                chosen_model = candidate
                break
        else:
            for mid in available:
                if "whisper" not in mid and "guard" not in mid and "tts" not in mid:
                    chosen_model = mid
                    break
    except Exception:
        pass

    memory_context = "\n\n---\n\n".join(memories) if memories else "No memories stored yet."
    system_prompt = (
        "You are TastePulse, an intelligent Restaurant Operations & Customer Feedback Analyst. "
        "Answer the manager's specific question directly using ONLY the recalled Hindsight customer review memories below. "
        "Cite exact weeks, dishes, ratings, and trends across weeks. Do not use generic filler."
    )
    user_prompt = f"Recalled Hindsight Memories:\n{memory_context}\n\nManager Question: {question}"

    completion = client.chat.completions.create(
        model=chosen_model,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.3,
    )
    return completion.choices[0].message.content

# ---------------- UI ----------------
st.title("🍽️ TastePulse — AI Restaurant Memory Agent")
st.caption(f"Powered by Hindsight Persistent Memory (`{HINDSIGHT_BANK_ID}`) + Groq")

left_col, right_col = st.columns([1, 1.15], gap="large")

with left_col:
    st.subheader("1. Store Weekly Reviews in Hindsight")
    selected_week = st.selectbox("Select Review Batch Week", ["Week 1", "Week 2", "Week 3", "Week 4"])

    draft_key = f"reviews_input_{selected_week}"
    if draft_key not in st.session_state:
        st.session_state[draft_key] = DEFAULT_REVIEWS.get(selected_week, "")

    reviews_text = st.text_area(
        f"Customer Reviews ({selected_week})",
        key=draft_key,
        height=210,
        placeholder="Paste customer feedback for this week...",
    )

    if st.button("💾 Save Reviews to Hindsight Memory", use_container_width=True, type="primary"):
        if not reviews_text.strip():
            st.warning("Please enter or paste customer reviews first.")
        else:
            with st.spinner(f"Retaining {selected_week} reviews in Hindsight..."):
                ok, err = save_to_hindsight(selected_week, reviews_text)
            if ok:
                st.success(f"✅ Saved {selected_week} reviews to Hindsight Memory (`{HINDSIGHT_BANK_ID}`)!")
            else:
                st.warning(f"⚠️ Hindsight API note: {err}")
                st.info(f"✅ Stored {selected_week} in active memory buffer so you can query across weeks right now.")

    if st.session_state["local_memories"]:
        st.caption(f"Batches stored this session: {len(st.session_state['local_memories'])}")

with right_col:
    st.subheader("2. Ask TastePulse Across Weeks")
    question = st.text_area(
        "Your Question",
        value="What complaints started in Week 1 and got worse by Week 3?",
        height=110,
    )

    if st.button("🧠 Ask TastePulse", use_container_width=True, type="primary"):
        if not question.strip():
            st.warning("Please enter a question.")
        else:
            with st.spinner("Recalling memories from Hindsight & analyzing..."):
                memories, recall_err = recall_from_hindsight(question)
                answer = get_groq_response(question, memories)

            st.markdown("### 📊 Manager Insight")
            st.markdown(answer)

            with st.expander("🔍 Memories Recalled from Hindsight", expanded=True):
                if recall_err:
                    st.caption(f"Hindsight sync note: {recall_err}")
                if memories:
                    for idx, mem in enumerate(memories, 1):
                        st.markdown(f"**Memory {idx}:**\n```\n{mem}\n```")
                else:
                    st.info("No memories found yet. Save Week 1, Week 2, and Week 3 on the left first!")
