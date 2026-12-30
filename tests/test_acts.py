# Tests for searching more than one Act: keys, citations, prompts and the Act filter.
# Toy data only, no models.

import numpy as np
import pytest

import corpus
import prompting
from metrics import cited_constitution, cited_units, score_answer
from pipeline import Pipeline
from retrieval import Retriever, sections_in_order


# ---------- Keys ----------

def test_one_act_keeps_plain_numbers():
    # The Labour filter must keep "42", so the saved Labour runs stay comparable
    assert corpus.section_key("labour", "labour", "42") == "42"
    assert corpus.section_key("constitution", "constitution", "17") == "17"


def test_all_filter_names_the_act():
    assert corpus.section_key("all", "labour", "17") == "labour:17"
    assert corpus.section_key("all", "constitution", "17") == "constitution:17"
    assert corpus.section_key("all", "constitution", "Schedule 5") == "constitution:Schedule 5"


def test_gold_keys_follow_the_filter():
    assert corpus.gold_keys("29; 31", "labour", "labour") == ["29", "31"]
    assert corpus.gold_keys("29; 31", "labour", "all") == ["labour:29", "labour:31"]
    assert corpus.gold_keys("", "constitution", "all") == []


def test_unit_names():
    assert corpus.unit_name("labour", "42") == "Section 42"
    assert corpus.unit_name("constitution", "17") == "Article 17"
    assert corpus.unit_name("constitution", "Schedule 5") == "Schedule 5"
    assert corpus.unit_heading("constitution", "Preamble", "Preamble") == "Preamble"
    assert corpus.unit_heading("constitution", "17", "Right to Freedom") == "Article 17: Right to Freedom"


def test_same_number_in_two_acts_stays_two_sections():
    # Labour Section 17 and Constitution Article 17 must not merge under "All"
    pieces = [{"section_no": "17", "key": "labour:17"}, {"section_no": "17", "key": "constitution:17"}]
    assert sections_in_order([0, 1], pieces) == ["labour:17", "constitution:17"]


# ---------- Citations ----------

def test_constitution_citations():
    answer = "You may move freely [Article 17(2)(e)] and choose work [Articles 33 and 34]."
    assert cited_constitution(answer) == {"17", "33", "34"}


def test_schedule_and_preamble_citations():
    assert cited_constitution("Police is a provincial power [Schedule 6].") == {"Schedule 6"}
    assert cited_constitution("[Schedule-5] and [Schedules 7 and 9]") == {"Schedule 5", "Schedule 7", "Schedule 9"}
    assert cited_constitution("It aims at socialism [Preamble].") == {"Preamble"}


def test_constitution_filter_ignores_sections():
    # Under the Constitution filter there are no Sections to cite
    assert cited_units("[Section 42]", "constitution") == set()


def test_all_filter_reads_the_act_from_the_unit_word():
    answer = "Leave is paid [Labour Act, Section 42] and labour rights exist [Constitution, Article 34]."
    assert cited_units(answer, "all") == {"labour:42", "constitution:34"}
    # A bare "Section 5" is still the Labour Act: only the Labour Act has Sections
    assert cited_units("[Section 5]", "all") == {"labour:5"}


def test_labour_filter_is_unchanged():
    assert cited_units("[Section 42] and [Article 17]", "labour") == {"42"}


def test_score_answer_under_all_filter():
    item = {"type": "single", "gold": "constitution:34", "act_filter": "all",
            "retrieved": ["labour:5", "constitution:34"],
            "answer": "Every labourer has the right to fair labour practice [Constitution, Article 34]."}
    score = score_answer(item)
    assert score["cited"] == 1.0
    assert score["pile"] == 1.0
    assert score["reciprocal_rank"] == 0.5


def test_old_saved_runs_score_as_labour():
    # Runs saved before the Constitution was added have no "act_filter"
    item = {"type": "single", "gold": "42", "retrieved": ["42"], "answer": "Yes [Section 42]."}
    assert score_answer(item)["cited"] == 1.0


# ---------- Prompts ----------

SECTIONS_ALL = {
    "labour:17": {"act_id": "labour", "section_no": "17", "section_title": "Leave", "text": "17. Leave text."},
    "constitution:17": {"act_id": "constitution", "section_no": "17", "section_title": "Right to Freedom",
                        "text": "17. Freedom text."},
    "constitution:Preamble": {"act_id": "constitution", "section_no": "Preamble", "section_title": "Preamble",
                              "text": "Preamble: We the people."},
}


def test_labour_prompt_is_unchanged():
    sections = {"31": {"section_no": "31", "section_title": "Overtime", "text": "31. Overtime text."}}
    hits = [{"key": "31", "section_no": "31"}]
    prompt = prompting.build_prompt_whole("q?", hits, sections, "labour")
    assert prompt == "SECTIONS:\n\n[Section 31: Overtime]\n31. Overtime text.\n\nQUESTION: q?\n"
    assert prompting.rules_for("labour") == prompting.RULES


def test_all_prompt_names_each_act():
    hits = [{"key": "labour:17"}, {"key": "constitution:17"}, {"key": "constitution:Preamble"}]
    prompt = prompting.build_prompt_whole("q?", hits, SECTIONS_ALL, "all")
    assert prompt.startswith("SECTIONS AND ARTICLES:")
    assert "[Labour Act, Section 17: Leave]" in prompt
    assert "[Constitution, Article 17: Right to Freedom]" in prompt
    assert "[Constitution, Preamble]\n" in prompt


def test_constitution_prompt_uses_articles():
    sections = {"17": SECTIONS_ALL["constitution:17"]}
    prompt = prompting.build_prompt_whole("q?", [{"key": "17"}], sections, "constitution")
    assert prompt.startswith("ARTICLES:\n\n[Article 17: Right to Freedom]")


def test_each_filter_has_its_own_refusal_sentence():
    assert "The provided sections of the Labour Act do not answer this question." in prompting.rules_for("labour")
    assert "The provided sections of the Constitution do not answer this question." in prompting.rules_for("constitution")
    assert ("The provided sections of the Labour Act and the Constitution do not answer this question."
            in prompting.rules_for("all"))


# ---------- Search across two Acts ----------

class FakeEmbedder:
    def encode(self, text, normalize_embeddings=True):
        return np.array([1.0, 0.0])


def test_retriever_returns_keys_and_plain_numbers():
    pieces = [
        {"section_no": "17", "key": "constitution:17", "text_for_embedding": "a"},
        {"section_no": "17", "key": "labour:17", "text_for_embedding": "b"},
    ]
    vectors = np.array([[0.9, 0.1], [0.5, 0.5]])
    result = Retriever(pieces, vectors, FakeEmbedder()).search("q", "dense", top_k=2)
    assert [hit["key"] for hit in result["hits"]] == ["constitution:17", "labour:17"]
    assert [hit["section_no"] for hit in result["hits"]] == ["17", "17"]


class FakeRetriever:
    def search(self, question, mode, top_k):
        hits = [{"key": "constitution:17", "section_no": "17", "piece": None, "score": 0.03}]
        return {"hits": hits, "all_sections": ["constitution:17"], "best_dense_score": 0.8,
                "timings": {"search_seconds": 0.01, "rerank_seconds": 0.0}}


class FakeLLM:
    def __init__(self):
        self.rules = []

    def ask(self, prompt, system_instruction):
        self.rules.append(system_instruction)
        return {"text": "Yes [Constitution, Article 17].", "input_tokens": 5, "output_tokens": 5,
                "thinking_tokens": 0, "llm_seconds": 0.1, "from_cache": False}


def test_pipeline_uses_the_rules_of_its_filter():
    fake_llm = FakeLLM()
    pipe = Pipeline(FakeRetriever(), SECTIONS_ALL, llm=fake_llm, act_filter="all")
    output = pipe.answer_question("q?", "rrf", top_k=1)
    assert output["retrieved"] == ["constitution:17"]
    assert fake_llm.rules == [prompting.RULES_ALL]


def test_complete_rules_change_only_rule_4_and_only_for_the_constitution():
    import pytest
    standard = prompting.rules_for("constitution", "standard").split("\n")
    complete = prompting.rules_for("constitution", "complete").split("\n")
    assert len(standard) == len(complete)
    different = []
    for i in range(len(standard)):
        if standard[i] != complete[i]:
            different.append(complete[i])
    assert len(different) == 1
    assert different[0].startswith("4. When you use a clause, also give its conditions, provisos")
    # Since 24 Dec 2026 the Constitution filter's default is "complete"; Labour and All keep theirs
    assert prompting.rules_for("labour") == prompting.RULES
    assert prompting.rules_for("all") == prompting.RULES_ALL
    assert prompting.rules_for("constitution") == prompting.RULES_CONSTITUTION_COMPLETE
    assert prompting.rules_for("constitution", "standard") == prompting.RULES_CONSTITUTION
    with pytest.raises(ValueError):
        prompting.rules_for("labour", "complete")
    with pytest.raises(ValueError):
        prompting.rules_for("all", "complete")


def test_pipeline_sends_the_complete_rules_when_asked():
    sections = {"17": {"section_no": "17", "section_title": "Right to Freedom", "text": "17. Freedom text.",
                       "act_id": "constitution"}}

    class OneHitRetriever:
        def search(self, question, mode, top_k=10):
            return {"hits": [{"key": "17", "section_no": "17", "piece": sections["17"], "score": 1.0}],
                    "all_sections": ["17"], "best_dense_score": 0.9,
                    "timings": {"search_seconds": 0.0, "rerank_seconds": 0.0}}

    class RecordingLLM:
        def __init__(self):
            self.rules = []

        def ask(self, prompt, system_instruction):
            self.rules.append(system_instruction)
            return {"text": "Yes [Article 17].", "input_tokens": 1, "output_tokens": 1, "thinking_tokens": 0,
                    "llm_seconds": 0.0, "wait_seconds": 0.0, "from_cache": False}

    fake_llm = RecordingLLM()
    pipe = Pipeline(OneHitRetriever(), sections, llm=fake_llm, act_filter="constitution", rule_set="complete")
    pipe.answer_question("q?", "rrf", 1)
    assert fake_llm.rules == [prompting.RULES_CONSTITUTION_COMPLETE]



def test_labour_and_all_rules_are_byte_for_byte_unchanged():
    # sha256 of the rule texts as they were before the Constitution prompt experiment (commit 0d0945e).
    # If this fails, the Labour baseline (or the "All" runs) no longer match the code.
    import hashlib
    assert hashlib.sha256(prompting.RULES.encode()).hexdigest() == "f3e8ee1245312ac094a36432b15ee66cbb0f4a44f952f2dbd082de4dca8d5f6e"
    assert hashlib.sha256(prompting.RULES_ALL.encode()).hexdigest() == "d5c3d5524c2dd7f6bef37eae5f3bdd278288b3d6a11ba1bfdfcbd668ef695caa"
    # The old Constitution rules are kept too, so the old Constitution runs can be re-run
    assert hashlib.sha256(prompting.RULES_CONSTITUTION.encode()).hexdigest() == "8dcdc5b7af8528142497a6789b5c8627963595e4f2dcf40d38eec615cc4f27e3"


def test_pipeline_default_rules_per_filter():
    # No rule set given (the web app and answer.py): each filter gets its default
    class NoRetriever:
        pass
    assert Pipeline(NoRetriever(), {}, act_filter="constitution").rule_set == "complete"
    assert Pipeline(NoRetriever(), {}, act_filter="labour").rule_set == "standard"
    assert Pipeline(NoRetriever(), {}, act_filter="all").rule_set == "standard"
    assert Pipeline(NoRetriever(), {}, act_filter="constitution", rule_set="standard").rule_set == "standard"


def test_partial_rules_are_frozen_and_differ_from_their_base_only_in_rule_3():
    # Practice-set fix 1 (plan "Practice-set fixes", rule fixed 27 Dec 2026). If a text changes,
    # the experiment's answers no longer match the code.
    import hashlib
    assert hashlib.sha256(prompting.RULES_CONSTITUTION_COMPLETE.encode()).hexdigest() == "b3df304b4964526435d076d41ffdac8f229510486159ddde94f9dcd1fad386a8"
    assert hashlib.sha256(prompting.RULES_PARTIAL.encode()).hexdigest() == "f752b6f87ebdc736bfedd3fe7e0060ae1bf598b45db710e1d1e5ad5c93b618d9"
    assert hashlib.sha256(prompting.RULES_CONSTITUTION_PARTIAL.encode()).hexdigest() == "0224002600826a134562531dac62013651f47c8e0e9c73ee1a2144a398fead59"
    for base, partial in [(prompting.RULES, prompting.RULES_PARTIAL),
                          (prompting.RULES_CONSTITUTION_COMPLETE, prompting.RULES_CONSTITUTION_PARTIAL)]:
        base_lines = base.split("\n")
        partial_lines = partial.split("\n")
        assert len(base_lines) == len(partial_lines)
        different = []
        for old, new in zip(base_lines, partial_lines):
            if old != new:
                different.append(new)
        assert len(different) == 1
        assert different[0].startswith("3. If the ")
        assert "contain part of the answer, answer that part" in different[0]


def test_partial_rules_keep_the_exact_refusal_sentences():
    assert '"The provided sections of the Labour Act do not answer this question."' in prompting.RULES_PARTIAL
    assert '"The provided sections of the Constitution do not answer this question."' in prompting.RULES_CONSTITUTION_PARTIAL


def test_partial_rules_per_filter_and_defaults_unchanged():
    assert prompting.rules_for("labour", "partial") == prompting.RULES_PARTIAL
    assert prompting.rules_for("constitution", "partial") == prompting.RULES_CONSTITUTION_PARTIAL
    try:
        prompting.rules_for("all", "partial")
        assert False, "partial is not for All"
    except ValueError:
        pass
    assert prompting.DEFAULT_RULE_SET == {"labour": "standard", "constitution": "complete", "all": "standard"}


def test_partial2_rules_are_frozen_and_differ_from_their_base_only_in_rule_3():
    # Practice-set fix 1 v2 (rule fixed 27 Dec 2026, log Step 56)
    import hashlib
    assert hashlib.sha256(prompting.RULES_PARTIAL2.encode()).hexdigest() == "da2ed8b4d55fa75687b117d3bf8f7b8f86e6bb734d133467d49364fbbcb3275b"
    assert hashlib.sha256(prompting.RULES_CONSTITUTION_PARTIAL2.encode()).hexdigest() == "912423b27adf7923f6db221fdb27eacfa49df9cb3be8fe8435b4c67cbb625c3e"
    for base, v2, refusal in [(prompting.RULES, prompting.RULES_PARTIAL2, "The provided sections of the Labour Act do not answer this question."),
                              (prompting.RULES_CONSTITUTION_COMPLETE, prompting.RULES_CONSTITUTION_PARTIAL2,
                               "The provided sections of the Constitution do not answer this question.")]:
        different = []
        for old, new in zip(base.split("\n"), v2.split("\n")):
            if old != new:
                different.append(new)
        assert len(base.split("\n")) == len(v2.split("\n"))
        assert len(different) == 1
        assert different[0].startswith("3. Answer every part of the question")
        assert '"' + prompting.PARTIAL_NOTE + '"' in different[0]
        assert '"' + refusal + '"' in different[0]
    assert prompting.rules_for("labour", "partial2") == prompting.RULES_PARTIAL2
    assert prompting.rules_for("constitution", "partial2") == prompting.RULES_CONSTITUTION_PARTIAL2
    assert prompting.DEFAULT_RULE_SET == {"labour": "standard", "constitution": "complete", "all": "standard"}


def test_the_partial2_sentence_is_not_a_refusal():
    import metrics
    answer = "Leave is paid [Section 45].\n\n" + prompting.PARTIAL_NOTE + "\n\nThis is information, not legal advice."
    assert metrics.has_partial_note(answer)
    assert not metrics.is_refusal(answer)
    assert not metrics.is_clean_refusal(answer)
    assert not metrics.has_partial_note("The provided sections of the Labour Act do not answer this question.")


def test_careful_rules_are_frozen_differ_from_rules_in_rule_4_only_and_are_labour_only():
    # Practice-set fix 3 (rule fixed 28 Dec 2026, log Step 64)
    import hashlib
    assert hashlib.sha256(prompting.RULES_CAREFUL.encode()).hexdigest() == "120b734de343fdfebf66a0bdd99f6796b5753d266603a7d4e3f14ff7fe679c2e"
    different = []
    for old, new in zip(prompting.RULES.split("\n"), prompting.RULES_CAREFUL.split("\n")):
        if old != new:
            different.append((old, new))
    assert len(prompting.RULES.split("\n")) == len(prompting.RULES_CAREFUL.split("\n"))
    assert different == [("4. Keep the answer short and in plain English.", different[0][1])]
    assert different[0][1].startswith("4. Say only what the cited section says.")
    assert prompting.rules_for("labour", "careful") == prompting.RULES_CAREFUL
    for act_filter in ["constitution", "all"]:
        with pytest.raises(ValueError):
            prompting.rules_for(act_filter, "careful")
    assert prompting.DEFAULT_RULE_SET == {"labour": "standard", "constitution": "complete", "all": "standard"}


def test_combine_rules_are_frozen_and_differ_from_the_defaults_in_rule_3_only():
    # v2 fix 2 (rule fixed 30 Dec 2026, plan "v2 fix 2")
    import hashlib
    pairs = [("labour", prompting.RULES, prompting.RULES_COMBINE, "6e2771afff1436c50478a4bea6bb1334e4f2e85eedc80f12446c82d53873db69"),
             ("constitution", prompting.RULES_CONSTITUTION_COMPLETE, prompting.RULES_CONSTITUTION_COMBINE,
              "ac071e50e49a1a27831d69487700202568b49d65f408e007ad34f84c95aadda1"),
             ("all", prompting.RULES_ALL, prompting.RULES_ALL_COMBINE, "8e4dd54117d8c05322a8381c23f23c25aebd7c0273a2ae7bd8461d6ab48781b2")]
    for act_filter, default, combine, digest in pairs:
        assert hashlib.sha256(combine.encode()).hexdigest() == digest
        assert len(default.split("\n")) == len(combine.split("\n"))
        different = []
        for old, new in zip(default.split("\n"), combine.split("\n")):
            if old != new:
                different.append(new)
        assert len(different) == 1 and different[0].startswith("3. If the answer follows from reading two or more of the given")
        # the same exact refusal sentence as today
        refusal = default.split("reply with exactly this sentence: ")[1].split(" After")[0]
        assert refusal in different[0]
        assert prompting.rules_for(act_filter, "combine") == combine
    assert prompting.DEFAULT_RULE_SET == {"labour": "standard", "constitution": "complete", "all": "standard"}
