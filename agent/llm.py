"""
Step 5 - Talk to the language model, with automatic failover.

All 3 providers speak the same "OpenAI-compatible" API, so one piece of code
works for all of them. Order (first one that is set up is tried first):

  1. Gemini  (GEMINI_API_KEY)  - free tier, main model
  2. Groq    (GROQ_API_KEY)    - free tier, backup
  3. Ollama  (OLLAMA_MODEL)    - runs on your own laptop, no key, no limits

If a provider is busy (rate limit), down, or the key is wrong, the agent
moves on to the next one automatically. Keys are read from the .env file.
"""
import os
import time

from dotenv import load_dotenv
from openai import (APIConnectionError, APIStatusError, APITimeoutError, AuthenticationError,
                    OpenAI, RateLimitError)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(ROOT, ".env"))

PROVIDERS = {
    "gemini": {"base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
               "key_env": "GEMINI_API_KEY", "model_env": "GEMINI_MODEL"},
    "groq": {"base_url": "https://api.groq.com/openai/v1",
             "key_env": "GROQ_API_KEY", "model_env": "GROQ_MODEL",
             "default_model": "llama-3.3-70b-versatile"},
    "ollama": {"base_url": os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1"),
               "key_env": None, "model_env": "OLLAMA_MODEL"},
}

# errors that mean "try the next provider"
FAILOVER_ERRORS = (RateLimitError, APIConnectionError, APITimeoutError, AuthenticationError)


class AllProvidersFailed(Exception):
    pass


def _version(n):
    nums = []
    for part in n.replace("gemini-", "").split("-")[0].split("."):
        nums.append(int(part) if part.isdigit() else 0)
    return nums


def pick_gemini_models(client, n=4):
    """Gemini model names change often (2.5, 3, 3.x ...). Ask the API which models this
    key can use and return a failover chain. Each model has its OWN free quota, so when one
    is used up the next one still works:  newest Flash -> newest Flash-Lite -> older Flash ..."""
    names = sorted({m.id.split("/")[-1] for m in client.models.list()})
    ok = [x for x in names if x.startswith("gemini-") and "flash" in x and "preview" not in x and not any(
        y in x for y in ("image", "tts", "audio", "live", "thinking", "exp", "embedding"))]
    flash = sorted([x for x in ok if "lite" not in x], key=lambda x: (_version(x), -len(x)), reverse=True)
    lite = sorted([x for x in ok if "lite" in x], key=lambda x: (_version(x), -len(x)), reverse=True)
    # keep only the plain name per version (gemini-3.5-flash, not gemini-3.5-flash-001)
    def plain(lst):
        seen, out = set(), []
        for x in lst:
            v = tuple(_version(x))
            if v not in seen:
                seen.add(v)
                out.append(x)
        return out
    flash, lite = plain(flash), plain(lite)
    chain = flash[:1] + lite[:1] + flash[1:2] + lite[1:2] + flash[2:]
    if not chain:
        raise RuntimeError("No Gemini 'flash' model found for this key.")
    return chain[:n]


def pick_gemini_model(client) -> str:
    return pick_gemini_models(client)[0]


class Provider:
    def __init__(self, name, client, model, extra=None):
        self.name, self.client, self.model, self.extra = name, client, model, dict(extra or {})

    def chat(self, messages, tools):
        kwargs = {"model": self.model, "messages": messages, "tools": tools, "temperature": 0.1, **self.extra}
        try:
            return self.client.chat.completions.create(**kwargs)
        except APIStatusError as e:
            # some models do not accept 'reasoning_effort' -> drop it once and retry
            if e.status_code == 400 and "reasoning_effort" in self.extra:
                self.extra.pop("reasoning_effort")
                kwargs.pop("reasoning_effort")
                return self.client.chat.completions.create(**kwargs)
            raise

    def __repr__(self):
        return f"{self.name}:{self.model}"


def available_providers(verbose=False):
    """Build the list of providers that are set up in .env (in failover order)."""
    out = []
    order = [p.strip() for p in os.getenv("LLM_ORDER", "gemini,groq,ollama").split(",") if p.strip()]
    for name in order:
        cfg = PROVIDERS.get(name)
        if not cfg:
            continue
        key = os.getenv(cfg["key_env"]) if cfg["key_env"] else "ollama"
        model = os.getenv(cfg["model_env"]) or cfg.get("default_model")
        if not key or (name == "ollama" and not model):
            continue                                   # not set up -> skip
        client = OpenAI(api_key=key, base_url=cfg["base_url"], timeout=float(os.getenv("LLM_TIMEOUT", "20")),
                        max_retries=0)
        models = [m.strip() for m in model.split(",")] if model else []
        if name == "gemini" and not models:
            try:
                models = pick_gemini_models(client)
            except Exception as e:
                if verbose:
                    print(f"  gemini: could not list models ({type(e).__name__}: {str(e)[:120]})")
                continue
        # Gemini 3+ models 'think' before answering; low thinking = much faster, still accurate for SQL
        extra = {"reasoning_effort": os.getenv("GEMINI_REASONING", "low")} if name == "gemini" else {}
        for m in models:
            out.append(Provider(name, client, m, extra))
    return out


# A model that was slow, busy or out of quota is skipped for a while, so the next
# questions go straight to a model that works (instead of waiting on the slow one again).
COOLDOWN_SECONDS = 300
_cooldown_until = {}


def _available_now(providers):
    now = time.time()
    ready = [p for p in providers if _cooldown_until.get(repr(p), 0) <= now]
    resting = [p for p in providers if p not in ready]
    return ready + resting            # resting ones are still tried last, if everything else fails


def chat_with_failover(providers, messages, tools, log=None):
    """Try each provider in turn. Returns (response, provider)."""
    errors = []
    for p in _available_now(providers):
        for attempt in range(2):                       # one quick retry only on a 5xx server error
            try:
                t0 = time.time()
                resp = p.chat(messages, tools)
                p.last_seconds = round(time.time() - t0, 1)
                return resp, p
            except FAILOVER_ERRORS as e:
                errors.append(f"{p}: {type(e).__name__}")
                _cooldown_until[repr(p)] = time.time() + COOLDOWN_SECONDS
                break                                  # slow / quota used up / down -> next model
            except APIStatusError as e:
                errors.append(f"{p}: HTTP {e.status_code}")
                if e.status_code >= 500 and attempt == 0:
                    time.sleep(1)
                    continue
                if e.status_code >= 500:
                    _cooldown_until[repr(p)] = time.time() + COOLDOWN_SECONDS
                break
        if log:
            log(f"[failover] {p} failed -> trying next provider")
    raise AllProvidersFailed("All AI providers failed: " + "; ".join(errors) if errors
                             else "No AI provider is set up. Add GEMINI_API_KEY to the .env file.")
