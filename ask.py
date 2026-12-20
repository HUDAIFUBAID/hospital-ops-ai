"""
Step 5 - Ask the hospital AI agent questions from the terminal.

    python ask.py --check                                   # test your API key / which model is used
    python ask.py "Which branch lost the most money to no-shows in 2025?"
    python ask.py                                           # chat mode: keep asking, type 'exit' to stop
"""
import sys

from agent.agent import HospitalAgent
from agent.llm import available_providers


def show(res):
    print("\n" + res.answer)
    tools = ", ".join(s["tool"] for s in res.steps) or "none"
    print(f"\n  (model: {res.provider} | {res.seconds:.0f}s | tools used: {tools})")
    for q in res.sql:
        print("  SQL: " + " ".join(q.split())[:400])


def check():
    print("Checking AI providers from your .env file...")
    ps = available_providers(verbose=True)
    if not ps:
        print("  No provider is set up. Open the .env file and paste your GEMINI_API_KEY.")
        return
    print(f"  Failover chain ({len(ps)}): " + " -> ".join(map(repr, ps)))
    for p in ps:
        try:
            r = p.client.chat.completions.create(model=p.model, messages=[
                {"role": "user", "content": "Reply with just the word OK."}])
            print(f"  OK   {p}  -> replied: {(r.choices[0].message.content or '').strip()[:40]}")
        except Exception as e:
            print(f"  FAIL {p}  -> {type(e).__name__}: {str(e)[:200]}")


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--check":
        return check()
    agent = HospitalAgent(log=lambda m: print("  " + m))
    if len(sys.argv) > 1:
        return show(agent.ask(" ".join(sys.argv[1:])))
    print("Hospital Ops AI agent - ask a question (type 'exit' to stop)")
    while True:
        try:
            q = input("\nYou: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if q.lower() in ("exit", "quit", "q"):
            break
        if q:
            try:
                show(agent.ask(q))
            except Exception as e:
                print(f"\n  Error: {e}")


if __name__ == "__main__":
    main()
