# Calling Gemini: retries on 503 with growing waits, a response cache,
# and timing / token counts for every call.
#
# The cache is a JSON file keyed by everything that can change the answer:
# model, temperature, rules and prompt. Asking the same thing twice costs
# nothing the second time. Turn it off to measure noise.

import hashlib
import json
import os
import time

import config


def is_server_busy(error):
    text = str(error)
    return "503" in text or "UNAVAILABLE" in text


def is_rate_limited(error):
    text = str(error)
    return "429" in text or "RESOURCE_EXHAUSTED" in text


def is_timeout(error):
    # No reply within the time limit. Two ways it shows up:
    #   - on our side: the client raises httpx.ReadTimeout (or another httpx timeout), or
    #     Python's own TimeoutError. Checked by class name, so tests can use simple fake errors.
    #   - on Google's side: the client sends our limit as the server's deadline
    #     ("X-Server-Timeout"), and the server answers "504 DEADLINE_EXCEEDED" (question 3 of
    #     the Constitution prompt experiment stopped twice on this).
    for error_class in type(error).__mro__:
        if "Timeout" in error_class.__name__:
            return True
    text = str(error)
    return "timed out" in text.lower() or "DEADLINE_EXCEEDED" in text or "504" in text


def is_daily_quota(error):
    # Gemini names the quota that ran out, e.g. "...RequestsPerDayPerProjectPerModel-FreeTier"
    return "PerDay" in str(error)


def call_with_backoff(call, waits=config.RETRY_WAITS_SECONDS, sleep=time.sleep,
                      rate_limit_wait=config.RATE_LIMIT_WAIT_SECONDS, timeout_retries=config.TIMEOUT_RETRIES,
                      timeout_waits=None):
    # Try call().
    # 503 (server busy): wait 1, 2, 4, 8 minutes between tries, then give up.
    # 429 (rate limit): if it is the per-minute limit, wait 1 minute ONCE and try again.
    #   A per-day quota, or a second 429, is raised at once: waiting cannot fix it.
    #   If the message does not say which limit it is, it is treated as per-minute,
    #   so the worst case is one wasted minute before stopping.
    # Timeout (no reply in time):
    #   timeout_waits = None (web app): try again at once, up to timeout_retries times, then raise.
    #   timeout_waits = [60, 120, ...] (eval runs): wait that long before each new try, like a 503;
    #   after the last wait, the next timeout is raised.
    # Any other error is raised at once.
    busy_tries = 0
    timeout_tries = 0
    waited_for_rate_limit = False
    while True:
        try:
            return call()
        except Exception as error:
            if is_rate_limited(error):
                if is_daily_quota(error) or waited_for_rate_limit:
                    raise error
                print("   rate limit (429), waiting", rate_limit_wait, "seconds, then trying once more")
                sleep(rate_limit_wait)
                waited_for_rate_limit = True
            elif is_timeout(error) and timeout_waits is None:
                if timeout_tries >= timeout_retries:
                    raise error
                print("   no reply in time, trying once more")
                timeout_tries = timeout_tries + 1
            elif is_timeout(error):
                if timeout_tries >= len(timeout_waits):
                    raise error
                wait = timeout_waits[timeout_tries]
                print("   Gemini timed out, waiting", wait // 60, "minute(s), then trying again")
                sleep(wait)
                timeout_tries = timeout_tries + 1
            elif is_server_busy(error) and busy_tries < len(waits):
                wait = waits[busy_tries]
                print("   server busy, waiting", wait // 60, "minute(s), then trying again")
                sleep(wait)
                busy_tries = busy_tries + 1
            else:
                raise error


def cache_key(model_name, temperature, system_instruction, prompt, thinking_level=None):
    # temperature None = Gemini's default (what every run so far used)
    # thinking_level None = the model's default; only a set level is added, so older keys stay the same
    text = model_name + "\n----\ntemperature=" + str(temperature)
    if thinking_level is not None:
        text = text + "\n----\nthinking_level=" + thinking_level
    text = text + "\n----\n" + system_instruction + "\n----\n" + prompt
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class GeminiLLM:
    def __init__(self, model_name=config.LLM_MODEL_NAME, temperature=None, use_cache=True,
                 cache_path=config.LLM_CACHE_PATH, client=None, waits=config.RETRY_WAITS_SECONDS,
                 sleep=time.sleep, timeout_seconds=config.GEMINI_TIMEOUT_SECONDS, timeout_waits=None,
                 thinking_level=None):
        self.model_name = model_name
        # None = the model's default thinking. "low" etc. for models that take a thinking level
        # (gemini-3.8-flash: low, medium, high; default medium; Google's thinking docs, checked 28 Dec 2026)
        self.thinking_level = thinking_level
        self.timeout_seconds = timeout_seconds
        self.timeout_waits = timeout_waits   # None = web app (one quick retry); a list = eval runs
        self.temperature = temperature
        self.use_cache = use_cache
        self.cache_path = cache_path
        self.waits = waits
        self.sleep = sleep

        if client is None:
            client = make_gemini_client()
        self.client = client

        self.cache = {}
        if use_cache and os.path.exists(cache_path):
            with open(cache_path, "r", encoding="utf-8") as f:
                self.cache = json.load(f)

    def ask(self, prompt, system_instruction):
        # Returns {"text", "input_tokens", "output_tokens", "thinking_tokens", "llm_seconds",
        #          "wait_seconds", "from_cache"}. llm_seconds includes wait_seconds.
        # Thinking tokens are billed as output tokens.
        key = cache_key(self.model_name, self.temperature, system_instruction, prompt, self.thinking_level)
        if self.use_cache and key in self.cache:
            saved = self.cache[key]
            return {
                "text": saved["text"],
                "input_tokens": saved["input_tokens"],
                "output_tokens": saved["output_tokens"],
                "thinking_tokens": saved.get("thinking_tokens"),
                "llm_seconds": 0.0,
                "wait_seconds": 0.0,
                "from_cache": True,
            }

        def one_call():
            from google.genai import types
            thinking_config = None
            if self.thinking_level is not None:
                thinking_config = types.ThinkingConfig(thinking_level=self.thinking_level)
            return self.client.models.generate_content(
                model=self.model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    temperature=self.temperature,
                    thinking_config=thinking_config,
                    # The client wants milliseconds. Not part of the cache key: it cannot change the answer.
                    http_options=types.HttpOptions(timeout=int(self.timeout_seconds * 1000)),
                ),
            )

        # Time spent waiting between retries (503 / 429), measured on the clock,
        # so latency can be reported without it. A Mac that sleeps during a wait counts too.
        waited = [0.0]

        def timed_sleep(wait_seconds):
            wait_start = time.time()
            self.sleep(wait_seconds)
            waited[0] = waited[0] + time.time() - wait_start

        start = time.time()
        response = call_with_backoff(one_call, self.waits, timed_sleep, timeout_waits=self.timeout_waits)
        seconds = time.time() - start

        text = response.text
        if text is None:
            text = ""
        input_tokens = None
        output_tokens = None
        thinking_tokens = None
        usage = getattr(response, "usage_metadata", None)
        if usage is not None:
            input_tokens = usage.prompt_token_count
            output_tokens = usage.candidates_token_count
            thinking_tokens = getattr(usage, "thoughts_token_count", None)

        if self.use_cache:
            self.cache[key] = {
                "model": self.model_name,
                "temperature": self.temperature,
                "thinking_level": self.thinking_level,
                "text": text,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "thinking_tokens": thinking_tokens,
            }
            with open(self.cache_path, "w", encoding="utf-8") as f:
                json.dump(self.cache, f, ensure_ascii=False, indent=1)

        return {
            "text": text,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "thinking_tokens": thinking_tokens,
            "llm_seconds": seconds,
            "wait_seconds": waited[0],
            "from_cache": False,
        }


def make_gemini_client():
    # The key is read from .env and never printed
    from dotenv import load_dotenv
    from google import genai
    load_dotenv(os.path.join(config.PROJECT_DIR, ".env"))
    api_key = os.getenv("GEMINI_API_KEY")
    if api_key is None:
        raise SystemExit("No key found. Check your .env file.")
    return genai.Client(api_key=api_key)
