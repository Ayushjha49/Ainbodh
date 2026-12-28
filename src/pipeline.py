# The whole system for one question: retrieve -> build prompt -> ask the LLM.
# Used by eval_answers.py and answer.py, so both always run the same code.
#
# Answer modes (what we tested in Steps 2, 3 and 8):
#   "pieces" : top k pieces, sent as pieces
#   "whole"  : top k pieces, but the whole sections are sent
#   "unique" : one piece per section (fast search), whole sections sent
#   "rrf"    : RRF of fast search + reranker, whole sections sent (current baseline)
#   "rewrite": Stage 4.4, always-on rewrite: the question AND its rewrite are each searched as in
#              "rrf", their rankings fused with RRF (retrieval.search_many), whole sections sent.
#              The rewrite is made beforehand (src/rewrite_queries.py) and passed in.
#   "rewrite_live": like "rewrite", but the rewrite call is made here, live (to time the whole
#              question end to end: rewrite call + two searches + answer call). No dry run.
#   "agent"  : Stage 4.5 (agent.run_agent): the first pass is exactly "rrf"; after a refusal the
#              agent rewrites and searches again. answer_question("agent") is that first pass.

import time

import agent
import config
import corpus
import llm
import prompting
import retrieval

ANSWER_MODES = {
    "pieces": {"search_mode": "pieces", "whole_sections": False},
    "whole": {"search_mode": "pieces", "whole_sections": True},
    "unique": {"search_mode": "dense", "whole_sections": True},
    "rrf": {"search_mode": "rrf", "whole_sections": True},
    "rewrite": {"search_mode": "rrf", "whole_sections": True},
    "rewrite_live": {"search_mode": "rrf", "whole_sections": True},
    "agent": {"search_mode": "rrf", "whole_sections": True},
}


class Pipeline:
    def __init__(self, retriever, section_by_number, llm=None, act_filter="labour", rule_set=None):
        # rule_set None = the filter's default (prompting.DEFAULT_RULE_SET)
        if rule_set is None:
            rule_set = prompting.DEFAULT_RULE_SET[act_filter]
        prompting.rules_for(act_filter, rule_set)   # fails early on a wrong filter + rule set
        self.rule_set = rule_set   # "standard" or "complete"
        self.retriever = retriever
        self.section_by_number = section_by_number   # {key: section}; key = "42" or "labour:42"
        self.llm = llm   # can be None for a dry run
        self.act_filter = act_filter   # "labour", "constitution" or "all"

    def warm_up(self, mode, top_k=config.TOP_K):
        # The first search is slow while the models load, so a run searches once before timing.
        # Never calls the LLM, in any mode: rewrite_live (no dry run) warms up as "rewrite",
        # with a made-up rewrite so both searches run.
        warm_mode = mode
        if mode == "rewrite_live":
            warm_mode = "rewrite"
        rewrite_query = None
        if warm_mode == "rewrite":
            rewrite_query = "warm-up rewrite"
        self.answer_question("warm-up question", warm_mode, top_k, dry_run=True, rewrite_query=rewrite_query)

    def answer_question(self, question, mode="rrf", top_k=config.TOP_K, dry_run=False, rewrite_query=None):
        # dry_run=True: retrieve and build the prompt, but do not call the LLM
        # rewrite_query: needed in "rewrite" mode ("" = the rewrite failed: the question is searched alone).
        #   One rewrite (text) or several (a list: the agent's rewrites, in order).
        settings = ANSWER_MODES[mode]

        rewrite_reply = None
        if mode == "rewrite_live":
            if dry_run:
                raise ValueError("Mode rewrite_live calls Gemini for the rewrite, so it has no dry run")
            rewrite_reply = self.llm.ask(prompting.build_rewrite_prompt(question),
                                         prompting.rewrite_rules_for(self.act_filter))
            rewrite_query = agent.parse_rewrite(rewrite_reply["text"])["query"]

        start = time.time()
        if mode in ["rewrite", "rewrite_live"]:
            if rewrite_query is None:
                raise ValueError("Mode rewrite needs the rewritten question")
            queries = [question]
            if isinstance(rewrite_query, list):
                for one_rewrite in rewrite_query:
                    queries.append(one_rewrite)
            else:
                queries.append(rewrite_query)
            result = self.retriever.search_many(queries, top_k)
        else:
            result = self.retriever.search(question, settings["search_mode"], top_k)
        retrieve_seconds = time.time() - start
        hits = result["hits"]

        if settings["whole_sections"]:
            prompt = prompting.build_prompt_whole(question, hits, self.section_by_number, self.act_filter)
        else:
            prompt = prompting.build_prompt_pieces(question, hits, self.act_filter)

        retrieved = []
        for hit in hits:
            retrieved.append(prompting.hit_key(hit))

        output = {
            "retrieved": retrieved,
            "hits": hits,
            "prompt": prompt,
            "prompt_words": len(prompt.split()),
            "retrieve_seconds": retrieve_seconds,
            "search_seconds": result["timings"]["search_seconds"],
            "rerank_seconds": result["timings"]["rerank_seconds"],
            "answer": None,
            "input_tokens": None,
            "output_tokens": None,
            "thinking_tokens": None,
            "llm_seconds": None,
            "wait_seconds": None,
            "from_cache": None,
            "rewrite_query": rewrite_query,
        }
        if dry_run:
            return output

        reply = self.llm.ask(prompt, prompting.rules_for(self.act_filter, self.rule_set))
        output["answer"] = reply["text"]
        output["input_tokens"] = reply["input_tokens"]
        output["output_tokens"] = reply["output_tokens"]
        output["thinking_tokens"] = reply["thinking_tokens"]
        output["llm_seconds"] = reply["llm_seconds"]
        output["wait_seconds"] = reply.get("wait_seconds", 0.0)   # fake LLMs in the tests have none
        output["from_cache"] = reply["from_cache"]
        if rewrite_reply is not None:
            # End to end: the totals include the rewrite call; its own numbers are kept apart too
            output["rewrite"] = {
                "query": rewrite_query,
                "reply": rewrite_reply["text"],
                "llm_seconds": rewrite_reply["llm_seconds"],
                "wait_seconds": rewrite_reply.get("wait_seconds", 0.0),
                "input_tokens": rewrite_reply["input_tokens"],
                "output_tokens": rewrite_reply["output_tokens"],
                "from_cache": rewrite_reply["from_cache"],
            }
            output["llm_seconds"] = output["llm_seconds"] + rewrite_reply["llm_seconds"]
            output["wait_seconds"] = output["wait_seconds"] + rewrite_reply.get("wait_seconds", 0.0)
            for name in ["input_tokens", "output_tokens"]:
                output[name] = (output[name] or 0) + (rewrite_reply[name] or 0)
            output["from_cache"] = reply["from_cache"] and rewrite_reply["from_cache"]
        return output


def load_pipeline(mode, llm_model_name=config.LLM_MODEL_NAME, dry_run=False, use_cache=True, temperature=None,
                  act_filter="labour", rule_set=None, timeout_waits=None,
                  timeout_seconds=config.GEMINI_TIMEOUT_SECONDS, thinking_level=None):
    # timeout_waits: None = one quick retry after a Gemini timeout; eval runs pass waits (llm.py)
    # timeout_seconds: the limit per try (30 s for the web app; eval runs pass 120 s)
    # Loads data, models and (unless dry run) the Gemini client
    use_reranker = ANSWER_MODES[mode]["search_mode"] in ["rerank", "rrf"]
    pieces, vectors, section_by_key = corpus.load_act_data(act_filter)
    reranker = None
    if use_reranker:
        reranker = retrieval.load_reranker()
    retriever = retrieval.Retriever(pieces, vectors, retrieval.load_embed_model(), reranker,
                                    rerank_weight=config.RERANK_WEIGHT[act_filter])
    gemini = None
    if not dry_run:
        gemini = llm.GeminiLLM(llm_model_name, temperature=temperature, use_cache=use_cache,
                               timeout_waits=timeout_waits, timeout_seconds=timeout_seconds,
                               thinking_level=thinking_level)
    return Pipeline(retriever, section_by_key, gemini, act_filter, rule_set)


def load_pipelines(mode, llm_model_name=config.LLM_MODEL_NAME, dry_run=False, use_cache=True, temperature=None):
    # One pipeline per Act filter ({"labour": ..., "constitution": ..., "all": ...}).
    # The two models and the Gemini client are loaded once and shared.
    use_reranker = ANSWER_MODES[mode]["search_mode"] in ["rerank", "rrf"]
    embed_model = retrieval.load_embed_model()
    reranker = None
    if use_reranker:
        reranker = retrieval.load_reranker()
    gemini = None
    if not dry_run:
        gemini = llm.GeminiLLM(llm_model_name, temperature=temperature, use_cache=use_cache)
    pipelines = {}
    for act_filter in config.ACT_FILTERS:
        pieces, vectors, section_by_key = corpus.load_act_data(act_filter)
        retriever = retrieval.Retriever(pieces, vectors, embed_model, reranker,
                                        rerank_weight=config.RERANK_WEIGHT[act_filter])
        pipelines[act_filter] = Pipeline(retriever, section_by_key, gemini, act_filter)
    return pipelines
