"""
Step 5 - The AI agent: question in plain English -> tools -> answer with numbers.

Loop:
  1. send the question + the list of tools to the language model
  2. if the model asks for a tool (e.g. run_sql), run it and send the result back
  3. repeat until the model writes a final answer (max 8 rounds)

Every answer comes with a trace (which tools were used, the SQL that ran),
so a manager can check where each number came from.
"""
import json
import time
from dataclasses import dataclass, field

from agent.llm import available_providers, chat_with_failover
from agent.tools import TOOL_SPECS, call_tool, get_database_schema

MAX_ROUNDS = 8

SYSTEM_PROMPT = """You are the operations analyst for a group of 5 hospitals in Dubai
(Deira, Bur Dubai, Al Barsha, Dubai Marina, Al Qusais). You answer managers' questions with numbers
from the hospital's own data. The data is synthetic (made for a portfolio project) and covers
1 Jan 2024 - 31 Dec 2025; the forecast covers 1 Jan - 31 Mar 2026.

How to work:
- Never guess a number. Get every number from a tool:
  history -> run_sql (the database schema is below, no need to fetch it); future -> get_forecast;
  "how risky is this patient/claim" -> predict_risk; "what should we do / how much can we save" -> get_recommendations.
- Write one SQL query that answers the question with GROUP BY (not raw rows). If SQL fails, read the error and fix it.
- Money is in AED. Show rates as percentages with 1 decimal. Use branch names, not branch IDs.
- Answer in 2-6 short sentences or a small table, starting with the direct answer. Then give one practical
  action if it helps. Keep it simple: the reader is a hospital manager, not a data scientist.
- If the question is outside this data (e.g. salaries, other hospitals), say you don't have that data.
- Do not show SQL in the answer (it is shown separately)."""


@dataclass
class AgentResult:
    answer: str
    provider: str = ""
    seconds: float = 0.0
    steps: list = field(default_factory=list)   # [{"tool": name, "args": {...}, "result_preview": "..."}]

    @property
    def sql(self):
        return [s["args"].get("query") for s in self.steps if s["tool"] == "run_sql"]


def schema_text():
    s = get_database_schema()
    lines = [f"- {t} ({v['rows']:,} rows): " + ", ".join(f"{c} {ty}" for c, ty in v["columns"].items())
             for t, v in s["tables"].items()]
    return "Database tables:\n" + "\n".join(lines) + "\n" + s["notes"]


class HospitalAgent:
    def __init__(self, providers=None, log=None):
        self.providers = providers if providers is not None else available_providers()
        self.log = log or (lambda m: None)
        self.system = SYSTEM_PROMPT + "\n\n" + schema_text()

    def ask(self, question: str, history=None) -> AgentResult:
        messages = [{"role": "system", "content": self.system}]
        messages += history or []
        messages.append({"role": "user", "content": question})
        steps, used = [], ""
        t_start = time.time()
        for _ in range(MAX_ROUNDS):
            resp, provider = chat_with_failover(self.providers, messages, TOOL_SPECS, log=self.log)
            used = repr(provider)
            msg = resp.choices[0].message
            calls = msg.tool_calls or []
            if not calls:
                return AgentResult(answer=(msg.content or "").strip(), provider=used, steps=steps,
                                   seconds=round(time.time() - t_start, 1))
            # keep the assistant turn exactly as returned (Gemini needs its hidden 'thought signatures')
            messages.append(msg.model_dump(exclude_none=True))
            for c in calls:
                args_txt = c.function.arguments or "{}"
                result = call_tool(c.function.name, args_txt)
                try:
                    args = json.loads(args_txt)
                except json.JSONDecodeError:
                    args = {"raw": args_txt}
                steps.append({"tool": c.function.name, "args": args, "result_preview": result[:300]})
                self.log(f"[tool] {c.function.name} {json.dumps(args)[:200]}")
                messages.append({"role": "tool", "tool_call_id": c.id, "content": result})
        return AgentResult(answer="Sorry - I could not finish this question in time. Try asking it in a "
                                  "simpler or more specific way.", provider=used, steps=steps,
                           seconds=round(time.time() - t_start, 1))
