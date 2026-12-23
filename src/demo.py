# Logic for the web demo, kept apart from the Gradio page (app.py),
# so it can be tested without Gradio, the models or an API key.
# The user's question is never printed or saved.

import config
import llm
import metrics


class DailyLimit:
    # Counts questions sent to Gemini today. The count starts again when the date
    # changes, and also when the app restarts, because it is only kept in memory.
    def __init__(self, limit):
        self.limit = limit
        self.day = None
        self.count = 0

    def try_use(self, today):
        if today != self.day:
            self.day = today
            self.count = 0
        if self.count >= self.limit:
            return False
        self.count = self.count + 1
        return True


def check_question(question):
    # Returns a message for the user, or None if the question can be sent
    text = question.strip()
    if text == "":
        return "Please type a question."
    if len(text) > config.DEMO_MAX_QUESTION_CHARS:
        return "Please keep the question under " + str(config.DEMO_MAX_QUESTION_CHARS) + " characters."
    return None


def sections_markdown(output, section_by_number):
    # The sections the model was given (cited ones in bold), then the full text of each cited section.
    # A clean refusal cites nothing: its "nearest sections" line is not an answer.
    cited = set()
    if not metrics.is_clean_refusal(output["answer"]):
        cited = metrics.cited_sections(output["answer"])

    lines = ["**Sections the model was given** (cited ones in bold):", ""]
    for hit in output["hits"]:
        number = hit["section_no"]
        line = "Section " + number + ": " + section_by_number[number]["section_title"]
        if number in cited:
            line = "**" + line + " (cited)**"
        lines.append("- " + line)

    for number in sorted(cited, key=int):
        if number not in section_by_number:
            continue
        lines.append("")
        lines.append("#### Section " + number + ": " + section_by_number[number]["section_title"])
        lines.append("")
        lines.append(section_by_number[number]["text"])

    lines.append("")
    lines.append("Time: search " + str(round(output["retrieve_seconds"], 1)) + " s, Gemini "
                 + str(round(output["llm_seconds"], 1)) + " s.")
    return "\n".join(lines)


def answer(question, system, daily_limit, today):
    # Returns (answer text, sections text) for the page
    problem = check_question(question)
    if problem is not None:
        return problem, ""
    if not daily_limit.try_use(today):
        return "The demo has reached its limit of questions for today. Please try again tomorrow.", ""

    try:
        output = system.answer_question(question.strip(), "rrf", config.TOP_K)
    except Exception as error:
        # Only the kind of error is printed, never the question
        print("Gemini call failed:", type(error).__name__)
        if llm.is_rate_limited(error):
            return "Too many questions right now. Please try again in a minute.", ""
        return "Something went wrong while asking the model. Please try again later.", ""

    return output["answer"], sections_markdown(output, system.section_by_number)
