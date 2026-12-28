# Tests for llm.py with a fake Gemini client. No network, no API key.

import pytest

from llm import call_with_backoff, is_daily_quota, is_rate_limited, is_timeout, GeminiLLM


class FakeUsage:
    prompt_token_count = 120
    candidates_token_count = 30


class FakeResponse:
    def __init__(self, text):
        self.text = text
        self.usage_metadata = FakeUsage()


class FakeModels:
    # Fails with the given errors first, then answers
    def __init__(self, errors):
        self.errors = list(errors)
        self.calls = 0

    def generate_content(self, model, contents, config):
        self.calls = self.calls + 1
        self.last_config = config
        if len(self.errors) > 0:
            error = self.errors.pop(0)
            if isinstance(error, Exception):
                raise error
            raise Exception(error)
        return FakeResponse("Answer [Section 31].")


class FakeClient:
    def __init__(self, errors=()):
        self.models = FakeModels(errors)


def test_backoff_fails_twice_with_503_then_succeeds():
    waits_used = []
    attempts = []

    def flaky():
        attempts.append(1)
        if len(attempts) <= 2:
            raise Exception("503 UNAVAILABLE: model overloaded")
        return "ok"

    assert call_with_backoff(flaky, [60, 120, 240, 480], waits_used.append) == "ok"
    assert len(attempts) == 3
    assert waits_used == [60, 120]   # 1 minute, then 2 minutes


def test_backoff_stops_at_once_on_daily_429():
    waits_used = []

    def out_of_quota():
        raise Exception("429 RESOURCE_EXHAUSTED quotaId: GenerateRequestsPerDayPerProjectPerModel-FreeTier")

    with pytest.raises(Exception, match="429"):
        call_with_backoff(out_of_quota, [60, 120], waits_used.append)
    assert waits_used == []


def test_backoff_waits_once_on_per_minute_429():
    waits_used = []
    attempts = []

    def too_fast_once():
        attempts.append(1)
        if len(attempts) == 1:
            raise Exception("429 RESOURCE_EXHAUSTED quotaId: GenerateRequestsPerMinutePerProjectPerModel-FreeTier")
        return "ok"

    assert call_with_backoff(too_fast_once, [60, 120], waits_used.append, rate_limit_wait=60) == "ok"
    assert waits_used == [60]


# A real per-minute 429 from the first judge run (17 Dec 2026), kept word for word
REAL_PER_MINUTE_429 = (
    "429 RESOURCE_EXHAUSTED. {'error': {'code': 429, 'message': 'You exceeded your current quota ... "
    "Quota exceeded for metric: generativelanguage.googleapis.com/generate_content_free_tier_requests, "
    "limit: 15, model: gemini-3.1-flash-lite, description: Generate content requests per minute limit "
    "exceeded on Free Tier ...', 'status': 'RESOURCE_EXHAUSTED', 'details': [... {'@type': "
    "'type.googleapis.com/google.rpc.QuotaFailure', 'violations': [{'quotaId': "
    "'GenerateRequestsPerMinutePerProjectPerModel-FreeTier', 'quotaValue': '15'}]}, {'@type': "
    "'type.googleapis.com/google.rpc.RetryInfo', 'retryDelay': '59s'}]}}"
)


def test_real_per_minute_429_is_classified_as_per_minute():
    error = Exception(REAL_PER_MINUTE_429)
    assert is_rate_limited(error)
    assert not is_daily_quota(error)


def test_real_per_minute_429_is_retried_after_60_seconds():
    waits_used = []
    attempts = []

    def too_fast_once():
        attempts.append(1)
        if len(attempts) == 1:
            raise Exception(REAL_PER_MINUTE_429)
        return "ok"

    assert call_with_backoff(too_fast_once, [60, 120], waits_used.append, rate_limit_wait=60) == "ok"
    assert len(attempts) == 2
    assert waits_used == [60]   # Gemini asked for 59 s; 60 s is enough


def test_backoff_stops_on_second_429():
    # A 429 that does not name its limit is treated as per-minute: one wait, then stop
    waits_used = []

    def always_429():
        raise Exception("429 RESOURCE_EXHAUSTED")

    with pytest.raises(Exception, match="429"):
        call_with_backoff(always_429, [60, 120], waits_used.append, rate_limit_wait=60)
    assert waits_used == [60]


def test_backoff_gives_up_after_all_waits():
    waits_used = []

    def always_busy():
        raise Exception("503")

    with pytest.raises(Exception, match="503"):
        call_with_backoff(always_busy, [60, 120, 240, 480], waits_used.append)
    assert waits_used == [60, 120, 240, 480]


def test_ask_returns_text_and_tokens(tmp_path):
    client = FakeClient(errors=["503 UNAVAILABLE"])
    gemini = GeminiLLM("fake-model", cache_path=str(tmp_path / "cache.json"),
                       client=client, waits=[1], sleep=lambda seconds: None)
    reply = gemini.ask("QUESTION: x", "rules")
    assert reply["text"] == "Answer [Section 31]."
    assert reply["input_tokens"] == 120
    assert reply["output_tokens"] == 30
    assert reply["from_cache"] is False
    assert client.models.calls == 2


def test_cache_second_ask_costs_no_call_and_survives_restart(tmp_path):
    cache_path = str(tmp_path / "cache.json")
    client = FakeClient()
    gemini = GeminiLLM("fake-model", cache_path=cache_path, client=client)
    gemini.ask("QUESTION: x", "rules")
    second = gemini.ask("QUESTION: x", "rules")
    assert second["from_cache"] is True
    assert client.models.calls == 1

    # A new object reads the saved cache file
    client_2 = FakeClient()
    gemini_2 = GeminiLLM("fake-model", cache_path=cache_path, client=client_2)
    assert gemini_2.ask("QUESTION: x", "rules")["text"] == "Answer [Section 31]."
    assert client_2.models.calls == 0


def test_cache_key_depends_on_model_rules_and_prompt(tmp_path):
    client = FakeClient()
    gemini = GeminiLLM("fake-model", cache_path=str(tmp_path / "cache.json"), client=client)
    gemini.ask("QUESTION: x", "rules")
    gemini.ask("QUESTION: y", "rules")
    gemini.ask("QUESTION: x", "other rules")
    assert client.models.calls == 3


def test_cache_off_always_calls(tmp_path):
    client = FakeClient()
    gemini = GeminiLLM("fake-model", use_cache=False, cache_path=str(tmp_path / "c.json"), client=client)
    gemini.ask("QUESTION: x", "rules")
    gemini.ask("QUESTION: x", "rules")
    assert client.models.calls == 2


def test_cache_key_depends_on_temperature(tmp_path):
    # Found at the Stage 1 checkpoint: without temperature in the key, a
    # temperature=0 run would silently reuse answers made at the default temperature
    cache_path = str(tmp_path / "cache.json")
    client = FakeClient()
    GeminiLLM("fake-model", cache_path=cache_path, client=client).ask("QUESTION: x", "rules")
    GeminiLLM("fake-model", temperature=0.0, cache_path=cache_path, client=client).ask("QUESTION: x", "rules")
    assert client.models.calls == 2



# ---------- Timeouts: a request that never answers (Stage 3: calls hung for up to 34 minutes) ----------

def test_real_httpx_timeout_is_a_timeout():
    import httpx
    assert is_timeout(httpx.ReadTimeout("The read operation timed out"))
    assert is_timeout(TimeoutError())
    assert not is_timeout(Exception("503 UNAVAILABLE"))
    assert not is_timeout(Exception("429 RESOURCE_EXHAUSTED"))


def test_timeout_is_retried_once_at_once_then_succeeds():
    import httpx
    waits_used = []
    attempts = []

    def hangs_once():
        attempts.append(1)
        if len(attempts) == 1:
            raise httpx.ReadTimeout("The read operation timed out")
        return "ok"

    assert call_with_backoff(hangs_once, [60, 120], waits_used.append) == "ok"
    assert len(attempts) == 2
    assert waits_used == []   # no waiting after a timeout


def test_second_timeout_is_raised():
    import httpx
    attempts = []

    def always_hangs():
        attempts.append(1)
        raise httpx.ReadTimeout("The read operation timed out")

    with pytest.raises(httpx.ReadTimeout):
        call_with_backoff(always_hangs, [60, 120], lambda seconds: None)
    assert len(attempts) == 2   # the first try + one retry


def test_every_request_has_a_30_second_timeout(tmp_path):
    import httpx
    client = FakeClient(errors=[httpx.ReadTimeout("The read operation timed out")])
    gemini = GeminiLLM("fake-model", cache_path=str(tmp_path / "cache.json"), client=client,
                       sleep=lambda seconds: None)
    reply = gemini.ask("QUESTION: x", "rules")
    assert reply["text"] == "Answer [Section 31]."
    assert client.models.calls == 2
    assert client.models.last_config.http_options.timeout == 30000   # milliseconds


# ---------- Eval runs: timeouts wait and retry like a 503, and stop at the 6th in a row ----------

def test_eval_timeouts_wait_like_503_then_succeed():
    import httpx
    waits_used = []
    attempts = []

    def hangs_twice():
        attempts.append(1)
        if len(attempts) <= 2:
            raise httpx.ReadTimeout("The read operation timed out")
        return "ok"

    result = call_with_backoff(hangs_twice, [60, 120], waits_used.append, timeout_waits=[60, 120, 240, 480, 960])
    assert result == "ok"
    assert waits_used == [60, 120]   # 1 minute, then 2 minutes


def test_eval_run_stops_at_the_sixth_timeout_in_a_row():
    import config
    import httpx
    waits_used = []
    attempts = []

    def always_hangs():
        attempts.append(1)
        raise httpx.ReadTimeout("The read operation timed out")

    with pytest.raises(httpx.ReadTimeout):
        call_with_backoff(always_hangs, [60], waits_used.append, timeout_waits=config.EVAL_TIMEOUT_WAITS_SECONDS)
    assert len(attempts) == 6
    assert waits_used == [60, 120, 240, 480, 960]


def test_eval_timeout_wait_is_left_out_of_latency(tmp_path):
    import time
    import httpx
    client = FakeClient(errors=[httpx.ReadTimeout("The read operation timed out")])
    gemini = GeminiLLM("fake-model", cache_path=str(tmp_path / "cache.json"), client=client,
                       sleep=lambda seconds: time.sleep(0.2), timeout_waits=[60])
    reply = gemini.ask("QUESTION: x", "rules")
    assert reply["text"] == "Answer [Section 31]."
    assert client.models.calls == 2
    assert reply["wait_seconds"] >= 0.2                       # the wait was measured...
    assert reply["llm_seconds"] - reply["wait_seconds"] < 0.2   # ...so latency can leave it out


def test_web_app_default_still_retries_only_once_without_waiting(tmp_path):
    import httpx
    hang = httpx.ReadTimeout("The read operation timed out")
    client = FakeClient(errors=[hang, hang])
    waits_used = []
    gemini = GeminiLLM("fake-model", cache_path=str(tmp_path / "cache.json"), client=client,
                       sleep=waits_used.append)
    with pytest.raises(httpx.ReadTimeout):
        gemini.ask("QUESTION: x", "rules")
    assert client.models.calls == 2
    assert waits_used == []


# ---------- The server's own deadline: the client sends our limit as "X-Server-Timeout" ----------

def test_server_deadline_504_is_a_timeout():
    # The message question 3 of the prompt experiment stopped on (twice)
    error = Exception("504 DEADLINE_EXCEEDED. {'error': {'code': 504, 'message': 'Deadline expired before operation could complete.', 'status': 'DEADLINE_EXCEEDED'}}")
    assert is_timeout(error)
    assert not is_rate_limited(error)


def test_eval_run_waits_after_a_server_deadline_then_succeeds():
    waits_used = []
    attempts = []

    def deadline_once():
        attempts.append(1)
        if len(attempts) == 1:
            raise Exception("504 DEADLINE_EXCEEDED")
        return "ok"

    assert call_with_backoff(deadline_once, [60], waits_used.append, timeout_waits=[60, 120]) == "ok"
    assert waits_used == [60]


def test_eval_runs_can_use_a_longer_limit_per_try(tmp_path):
    import config
    client = FakeClient()
    gemini = GeminiLLM("fake-model", cache_path=str(tmp_path / "cache.json"), client=client,
                       timeout_seconds=config.EVAL_GEMINI_TIMEOUT_SECONDS)
    gemini.ask("QUESTION: x", "rules")
    assert client.models.last_config.http_options.timeout == 120000   # eval runs: 120 s
    assert config.GEMINI_TIMEOUT_SECONDS == 30                        # web app stays at 30 s


def test_thinking_level_is_sent_only_when_set_and_old_cache_keys_stay_the_same(tmp_path):
    from llm import cache_key
    # No level: no thinking config, and the key is the same as before the option existed
    client = FakeClient()
    gemini = GeminiLLM("fake-model", use_cache=False, cache_path=str(tmp_path / "c.json"), client=client)
    gemini.ask("QUESTION: x", "rules")
    assert client.models.last_config.thinking_config is None
    old_style = cache_key("fake-model", None, "rules", "QUESTION: x")
    assert cache_key("fake-model", None, "rules", "QUESTION: x", None) == old_style
    # A level is sent as thinking_level and gives a different key
    client = FakeClient()
    gemini = GeminiLLM("fake-model", use_cache=False, cache_path=str(tmp_path / "c.json"), client=client,
                       thinking_level="low")
    gemini.ask("QUESTION: x", "rules")
    assert str(client.models.last_config.thinking_config.thinking_level).endswith("LOW")
    assert cache_key("fake-model", None, "rules", "QUESTION: x", "low") != old_style
