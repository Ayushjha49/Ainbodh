# Web demo with Gradio. Uses the same pipeline as the evaluation (rank fusion, whole sections, top 10).
#
# Usage:
#   python src/app.py      then open the address it prints (http://127.0.0.1:7860)
#
# Needs GEMINI_API_KEY in .env (locally) or as a secret (on a hosted server).
# The logic lives in demo.py, so it can be tested without Gradio.

import datetime

import gradio as gr

import config
import demo
import pipeline

INTRO = """
# Nepal Labour Act: questions and answers

Ask a question in plain English about Nepal's **Labour Act 2074**. The system finds the
relevant sections, and the answer uses only those sections and cites them as `[Section N]`.
If the Act does not answer the question, it says so instead of guessing.

Based on an unofficial English translation that may not include later amendments.
**This is information, not legal advice.**
"""

EXAMPLES = [
    "Can my employer move me from a full-time job to part-time work without asking me?",
    "I worked as a casual labourer for one day. When must I be paid?",
    "Does my company have to provide a daycare or creche for workers' children?",
]

print("Loading the search models and the Act...")
system = pipeline.load_pipeline("rrf", config.LLM_MODEL_NAME, use_cache=False)
system.llm.waits = []   # a visitor should not wait minutes for a busy server: fail at once instead
daily_limit = demo.DailyLimit(config.DEMO_DAILY_LIMIT)


def on_ask(question):
    today = datetime.date.today().isoformat()
    return demo.answer(question, system, daily_limit, today)


with gr.Blocks(title="Nepal Labour Act Q&A") as page:
    gr.Markdown(INTRO)
    question_box = gr.Textbox(label="Your question", lines=2, max_length=config.DEMO_MAX_QUESTION_CHARS)
    ask_button = gr.Button("Ask", variant="primary")
    gr.Examples(examples=EXAMPLES, inputs=question_box)
    answer_box = gr.Markdown(label="Answer")
    sections_box = gr.Markdown(label="Sections")

    ask_button.click(on_ask, inputs=question_box, outputs=[answer_box, sections_box])
    question_box.submit(on_ask, inputs=question_box, outputs=[answer_box, sections_box])

page.launch()
