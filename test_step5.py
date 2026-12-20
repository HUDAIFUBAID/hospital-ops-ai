"""
Step 5 test: are the agent's tools correct and safe, does failover work,
and does the real AI give the right numbers?

  Part A (offline, no internet): tools, SQL safety, agent loop, failover
  Part B (live, uses your Gemini key, ~15 requests): 4 real questions, answers checked
         against the database. Skipped if no key is in .env.

Run:  python test_step5.py
"""
import json
import os
import re

import duckdb
from openai import RateLimitError
from openai.types.chat import ChatCompletion

from agent.agent import HospitalAgent
from agent.llm import AllProvidersFailed, available_providers
from agent.tools import call_tool, check_sql, get_forecast, run_sql

passed, failed, skipped = 0, 0, 0


def check(label, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"  PASS  {label}")
    else:
        failed += 1
        print(f"  FAIL  {label}  {detail}")


def db(q):
    con = duckdb.connect("data/hospital.duckdb", read_only=True)
    r = con.execute(q).fetchall()
    con.close()
    return r


# ---------------------------------------------------------------- fake AI model
def completion(content=None, tool_calls=None):
    msg = {"role": "assistant", "content": content}
    if tool_calls:
        msg["tool_calls"] = [{"id": f"call_{i}", "type": "function",
                              "function": {"name": n, "arguments": json.dumps(a)}}
                             for i, (n, a) in enumerate(tool_calls)]
    return ChatCompletion.model_validate({
        "id": "x", "object": "chat.completion", "created": 0, "model": "fake",
        "choices": [{"index": 0, "finish_reason": "stop", "message": msg}]})


def fake_rate_limit():
    """A 'too many requests' error, made without a real HTTP response
    (works with every version of the openai library)."""
    err = RateLimitError.__new__(RateLimitError)
    Exception.__init__(err, "busy (429)")
    return err


class FakeProvider:
    def __init__(self, name, script=None, fail=False):
        self.name, self.model, self.script, self.fail, self.calls = name, "fake", list(script or []), fail, 0
        self.seen = []

    def chat(self, messages, tools):
        self.calls += 1
        self.seen.append(messages)
        if self.fail:
            raise fake_rate_limit()
        return self.script.pop(0)

    def __repr__(self):
        return f"{self.name}:fake"


print("\n[A1] Tools give the same numbers as the database")
r = run_sql("SELECT ROUND(100.0 * SUM(status = 'No-Show') / SUM(status <> 'Cancelled'), 1) FROM appointments")
check("run_sql: overall no-show rate = 18.6%", r.get("rows") == [[18.6]], r)
r = run_sql("SELECT branch_id, COUNT(*) FROM ed_visits GROUP BY 1 ORDER BY 1")
check("run_sql: ED visits by branch add up to 171,595", sum(x[1] for x in r["rows"]) == 171595)
r = run_sql("SELECT * FROM appointments")
check("run_sql: returns at most 200 rows and says it was cut", r["row_count"] == 200 and r["truncated"])
r = run_sql("SELECT nonexistent_column FROM branches")
check("run_sql: a wrong query returns a readable error (not a crash)", "SQL error" in r.get("error", ""))
f = get_forecast("Deira", "2026-01-01", "2026-01-31")
check("get_forecast: Deira January occupancy about 94%", 92 < f["avg_occupancy_pct"] < 96, f.get("avg_occupancy_pct"))
f_all = get_forecast()
check("get_forecast: all branches Jan-Mar = 90 days, ~278 ED visits/day",
      "90 days" in f_all["period"] and 260 < f_all["ed_visits_per_day"] < 300, f_all.get("ed_visits_per_day"))
check("get_forecast: unknown branch -> clear error", "error" in get_forecast("Sharjah"))
risky = json.loads(call_tool("predict_risk", {"model": "claim_rejection",
                                              "case": {"preauth_required": 1, "preauth_obtained": 0}}))
safe = json.loads(call_tool("predict_risk", {"model": "claim_rejection",
                                             "case": {"preauth_required": 1, "preauth_obtained": 1}}))
check("predict_risk: claim missing pre-approval is far riskier", risky["risk"] > 5 * safe["risk"])
check("predict_risk: gives top reason 'missing_preauth'", risky["reasons"][0]["feature"] == "missing_preauth")
schema = json.loads(call_tool("get_database_schema", {}))
check("get_database_schema: lists all 7 tables", len(schema["tables"]) == 7)
recs = json.loads(call_tool("get_recommendations", {}))
check("get_recommendations: includes the AED 65.1M total", "65.1M" in recs["recommendations"])
check("call_tool: unknown tool / bad arguments never crash",
      "error" in json.loads(call_tool("hack", {})) and "error" in json.loads(call_tool("run_sql", {"x": 1})))

print("\n[A2] SQL safety: the agent can only READ")
for bad in ["DROP TABLE patients", "DELETE FROM claims", "UPDATE claims SET claim_status='Approved'",
            "SELECT 1; DROP TABLE patients", "INSERT INTO branches VALUES ('B9','X',1,1)",
            "COPY claims TO 'out.csv'", "ATTACH 'other.db'", "WITH x AS (SELECT 1) DELETE FROM claims",
            "PRAGMA database_list", "INSTALL httpfs"]:
    check(f"blocked: {bad[:45]}", check_sql(bad) is not None)
check("allowed: SELECT using the REPLACE() text function",
      check_sql("SELECT REPLACE(branch_name, ' ', '_') FROM branches") is None)
check("allowed: SELECT with the word 'drop' inside a text value",
      check_sql("SELECT * FROM claims WHERE rejection_reason = 'drop'") is None)
check("database is still unchanged (5 branches, 250,098 claims)",
      db("SELECT COUNT(*) FROM branches")[0][0] == 5 and db("SELECT COUNT(*) FROM claims")[0][0] == 250098)

print("\n[A3] Agent loop (fake AI model, no internet)")
fake = FakeProvider("fake", [
    completion(tool_calls=[("run_sql", {"query": "SELECT ROUND(100.0*SUM(status='No-Show')/SUM(status<>'Cancelled'),1) "
                                                 "FROM appointments"})]),
    completion(content="The overall no-show rate is 18.6%.")])
res = HospitalAgent(providers=[fake]).ask("What is the no-show rate?")
check("agent runs the tool, then answers", res.answer == "The overall no-show rate is 18.6%." and fake.calls == 2)
tool_msg = [m for m in fake.seen[1] if m.get("role") == "tool"]
check("the tool result (18.6) is sent back to the model", tool_msg and "18.6" in tool_msg[0]["content"])
check("trace keeps the SQL that ran", res.sql and "No-Show" in res.sql[0])
loop = FakeProvider("loop", [completion(tool_calls=[("get_database_schema", {})]) for _ in range(20)])
res = HospitalAgent(providers=[loop]).ask("never ending")
check("agent stops after 8 rounds instead of looping forever", loop.calls == 8 and "could not finish" in res.answer)

print("\n[A4] Failover: if Gemini is busy, the backup answers")
import agent.llm as _llm  # noqa: E402
_llm._cooldown_until.clear()
busy = FakeProvider("gemini", fail=True)
backup = FakeProvider("groq", [completion(content="Answer from backup.")])
res = HospitalAgent(providers=[busy, backup]).ask("hello")
check("busy provider -> goes straight to the backup (no wasted retries)",
      res.answer == "Answer from backup." and busy.calls == 1 and res.provider == "groq:fake")
again = FakeProvider("groq", [completion(content="Second answer.")])
busy_calls_before = busy.calls
res2 = HospitalAgent(providers=[busy, again]).ask("hello again")
check("a busy model is skipped for 5 minutes (next question goes straight to a working one)",
      res2.answer == "Second answer." and busy.calls == busy_calls_before)
try:
    HospitalAgent(providers=[FakeProvider("a", fail=True), FakeProvider("b", fail=True)]).ask("hello")
    check("all providers down -> clear error message", False)
except AllProvidersFailed as e:
    check("all providers down -> clear error message", "All AI providers failed" in str(e))



class _M:
    def __init__(self, i):
        self.id = i


class _FakeModels:
    def __init__(self, names):
        self.names = names

    def list(self):
        return [_M("models/" + n) for n in self.names]


class _FakeClient:
    def __init__(self, names):
        self.models = _FakeModels(names)


from agent.llm import pick_gemini_models  # noqa: E402
chain = pick_gemini_models(_FakeClient(["gemini-2.0-flash", "gemini-2.5-flash", "gemini-3.5-flash-lite",
                                        "gemini-3.5-flash", "gemini-4-flash-preview", "gemini-3.5-flash-image",
                                        "gemini-3.5-pro", "text-embedding-004", "gemini-2.5-flash-lite"]))
check("Gemini picker: newest Flash first, then Flash-Lite, then older Flash (each has its own free quota)",
      chain == ["gemini-3.5-flash", "gemini-3.5-flash-lite", "gemini-2.5-flash", "gemini-2.5-flash-lite"], chain)
from agent.agent import schema_text  # noqa: E402
check("schema is built into the agent's instructions (saves 1 request per question)",
      "appointments" in schema_text() and "No-show rate" in schema_text())

# ---------------------------------------------------------------- live
print("\n[B] Live test with your real AI key")
providers = available_providers(verbose=True)
if not providers:
    skipped = 4
    print("  SKIP  no key found in .env - add GEMINI_API_KEY and run again")
else:
    print(f"  using: {providers[0]}" + (f" (backups: {providers[1:]})" if len(providers) > 1 else ""))
    print("  (if one model's free quota is used up, the next one answers automatically)")
    import time as _t
    _t0 = [_t.time()]

    def progress(m):
        print(f"      ... {_t.time() - _t0[0]:4.0f}s {m[:110]}", flush=True)

    agent = HospitalAgent(providers=providers, log=progress)

    def nums(text):
        return [float(x.replace(",", "")) for x in re.findall(r"\d[\d,]*\.?\d*", text)]

    print("    Q1 asking... (each question takes about 5-30 seconds)", flush=True)
    res = agent.ask("What is the overall no-show rate across all branches in 2024-2025?")
    print("    Q1 ->", res.answer[:160].replace("\n", " "))
    print(f"      answered by: {res.provider}")
    check("Q1 no-show rate: answer says 18.6% and used SQL",
          any(abs(n - 18.6) < 0.06 for n in nums(res.answer)) and res.sql, res.answer[:200])

    top = db("""SELECT b.branch_name FROM claims c JOIN branches b USING (branch_id)
                WHERE claim_status = 'Rejected' GROUP BY 1 ORDER BY SUM(claim_amount_aed) DESC LIMIT 1""")[0][0]
    _t.sleep(5)                      # be gentle with the free per-minute limit
    print("    Q2 asking...", flush=True)
    res = agent.ask("Which branch had the highest total value of rejected insurance claims?")
    print("    Q2 ->", res.answer[:160].replace("\n", " "))
    check(f"Q2 rejected claims: answer names {top}", top.lower() in res.answer.lower(), res.answer[:200])

    _t.sleep(5)
    print("    Q3 asking...", flush=True)
    res = agent.ask("What bed occupancy do we expect at Deira in January 2026?")
    print("    Q3 ->", res.answer[:160].replace("\n", " "))
    check("Q3 forecast: used get_forecast and says ~94%",
          any(s["tool"] == "get_forecast" for s in res.steps) and any(92 <= n <= 96 for n in nums(res.answer)),
          res.answer[:200])

    _t.sleep(5)
    print("    Q4 asking...", flush=True)
    res = agent.ask("How risky is an insurance claim that needed pre-approval but was sent without it? Why?")
    print("    Q4 ->", res.answer[:160].replace("\n", " "))
    check("Q4 risk: used predict_risk and mentions pre-approval",
          any(s["tool"] == "predict_risk" for s in res.steps)
          and re.search(r"pre-?approv|prior auth|pre-?auth", res.answer, re.I), res.answer[:200])

print(f"\nRESULT: {passed}/{passed + failed} checks passed" + (f" ({skipped} live checks skipped)" if skipped else "")
      + (" - done" if failed == 0 else " - FIX NEEDED"))
