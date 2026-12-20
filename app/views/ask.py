import os

import streamlit as st

st.title("Ask the AI analyst")
st.caption("Ask in plain English. The agent picks a tool (SQL on the database, the forecast, or the risk "
           "models), gets the real numbers, and answers. Every SQL query it ran is shown under the answer.")

# keys: Streamlit Cloud 'Secrets' first, then the local .env file
for k in ("GEMINI_API_KEY", "GEMINI_MODEL", "GROQ_API_KEY", "GROQ_MODEL", "OLLAMA_MODEL", "LLM_ORDER"):
    try:
        if k in st.secrets and not os.getenv(k):
            os.environ[k] = str(st.secrets[k])
    except Exception:          # no secrets file locally -> fine, .env is used
        pass

from agent.agent import HospitalAgent  # noqa: E402  (import after the keys are set)
from agent.llm import AllProvidersFailed  # noqa: E402


@st.cache_resource(show_spinner="Connecting to the AI model...")
def get_agent():
    return HospitalAgent()


agent = get_agent()
if not agent.providers:
    st.warning("No AI key is set up. Locally: put GEMINI_API_KEY in the .env file. "
               "On Streamlit Cloud: App settings -> Secrets -> GEMINI_API_KEY = \"...\"")
    st.stop()

EXAMPLES = ["Which branch lost the most money to no-shows in 2025?",
            "Will Deira run out of beds in January 2026?",
            "Which insurer rejects the most claims, and why?",
            "How risky is a claim sent without the pre-approval it needed?",
            "What should we fix first and how much will it save?"]

if "chat" not in st.session_state:
    st.session_state.chat = []

with st.sidebar:
    st.markdown("**Try a question**")
    for q in EXAMPLES:
        if st.button(q, width="stretch"):
            st.session_state.pending = q
    if st.button("Clear chat", width="stretch"):
        st.session_state.chat = []
    st.caption(f"Model: {agent.providers[0]} (+{len(agent.providers) - 1} backups)")
    st.caption("Free tier: if it is busy, wait a minute and ask again.")


def render(msg):
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg.get("steps"):
            with st.expander(f"How I got this ({', '.join(s['tool'] for s in msg['steps'])})"):
                for s in msg["steps"]:
                    if s["tool"] == "run_sql":
                        st.code(s["args"].get("query", ""), language="sql")
                    else:
                        st.markdown(f"`{s['tool']}` {s['args'] if s['args'] else ''}")
                st.caption(f"Answered by {msg.get('provider', '')}")


for m in st.session_state.chat:
    render(m)

question = st.chat_input("Ask about no-shows, readmissions, beds, ED, claims or the forecast...")
question = question or st.session_state.pop("pending", None)
if question:
    st.session_state.chat.append({"role": "user", "content": question})
    render(st.session_state.chat[-1])
    history = [{"role": m["role"], "content": m["content"]} for m in st.session_state.chat[-7:-1]]
    with st.spinner("Thinking - checking the data..."):
        try:
            res = agent.ask(question, history=history)
            msg = {"role": "assistant", "content": res.answer or "(no answer)", "steps": res.steps,
                   "provider": f"{res.provider} in {res.seconds:.0f} seconds"}
        except AllProvidersFailed:
            msg = {"role": "assistant", "content": "The free AI quota is busy right now. Please wait a minute "
                                                   "and ask again."}
    st.session_state.chat.append(msg)
    render(msg)
