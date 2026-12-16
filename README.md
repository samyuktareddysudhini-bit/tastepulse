# TastePulse — AI Restaurant Operations & Customer Feedback Agent

TastePulse is an AI-powered restaurant feedback analyst built for **HackwithHyderabad 4.0** using **Hindsight Memory**, **Groq LLMs**, and **Streamlit**.

## Live App
- **Live Demo:** https://tastepulse-9ezfpfarmocmtr9k89wtnk.streamlit.app

## Problem
Restaurant managers receive scattered weekly customer reviews across dine-in, delivery, and takeout channels. Without persistent memory across weeks, recurring operational issues (such as spice consistency, packaging spills, or weekend delivery delays) go unnoticed until overall ratings drop.

## How Hindsight Memory Is Used
Instead of treating each prompt as a one-off stateless chat, TastePulse uses **Hindsight** as a persistent memory layer (`bank_id="tastepulse"`):
1. **Store (`hs.retain`):** Each week's customer reviews (or custom review batches) are saved into Hindsight memory with context tags.
2. **Recall (`hs.recall`):** When a manager asks a specific question, TastePulse searches Hindsight for relevant past and current memories rather than relying on a generic template.
3. **Reason & Cite (`Groq`):** The retrieved memories are passed to a Groq chat model to answer the manager's exact question with evidence from specific reviews, dishes, ratings, and week-over-week trends. Users can also expand **Memories Recalled from Hindsight** to inspect the exact memories retrieved.

## Project Structure
- `app.py` — Streamlit UI, Hindsight memory `retain` and `recall` integration, dynamic Groq model selection, and question-specific analysis.
- `sample_reviews.py` — Multi-week sample customer review batches for testing and live demonstrations.
- `requirements.txt` — Python dependencies (`streamlit`, `hindsight-client`, `groq`, `python-dotenv`).

## Setup & Configuration
1. Install dependencies:
   ```bash
   pip install -r requirements.txt
