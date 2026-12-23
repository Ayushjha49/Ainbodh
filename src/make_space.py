# Builds the folder for the Hugging Face Space (the hosted web demo), outside this repo.
#
# Usage:
#   python src/make_space.py        -> ../nepal-law-rag-space
#
# The folder holds only what the demo needs: 9 code files, 3 data files, a requirements
# file and a Space README with the settings block Hugging Face reads.
# Files are copied over old ones. Nothing in the folder is deleted, so a .git folder
# from a Space clone is kept. Upload the folder yourself (see the steps in the log).

import os
import shutil

import config

SPACE_DIR = os.path.join(os.path.dirname(config.PROJECT_DIR), "nepal-law-rag-space")
GITHUB_URL = "https://github.com/Ayushjha49/nepal-law-rag"

CODE_FILES = ["app.py", "demo.py", "config.py", "corpus.py", "retrieval.py",
              "prompting.py", "llm.py", "metrics.py", "pipeline.py"]
DATA_FILES = [config.SECTIONS_PATH, config.PIECES_PATH, config.VECTORS_PATH]

# On Linux, plain "torch" is the GPU build with several GB of NVIDIA libraries.
# The free Space has no GPU, so it gets the CPU build of the same version.
SPACE_REQUIREMENTS = """--extra-index-url https://download.pytorch.org/whl/cpu
torch==2.15.0+cpu
google-genai==2.33.0
numpy==2.5.5
python-dotenv==1.2.4
sentence-transformers==6.2.0
transformers==5.27.1
"""

SPACE_README = """---
title: Nepal Labour Act Q&A
sdk: gradio
sdk_version: 6.34.0
python_version: "3.14"
app_file: src/app.py
pinned: false
---

# Nepal Labour Act: questions and answers

Ask a plain-English question about Nepal's Labour Act 2074. The system finds the relevant
sections, and Gemini answers only from those sections, citing them as [Section N].
If the Act does not answer the question, it says so instead of guessing.

Code, evaluation and results: """ + GITHUB_URL + """

- At most """ + str(config.DEMO_DAILY_LIMIT) + """ questions a day are answered, to stay within the free quota.
- Questions are not saved.
- Based on an unofficial English translation that may not include later amendments.

This is information, not legal advice.
"""


def copy_file(source, relative_target):
    target = os.path.join(SPACE_DIR, relative_target)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    shutil.copyfile(source, target)
    print("  copied", relative_target)


def write_file(relative_target, text):
    target = os.path.join(SPACE_DIR, relative_target)
    with open(target, "w", encoding="utf-8") as f:
        f.write(text)
    print("  wrote ", relative_target)


os.makedirs(SPACE_DIR, exist_ok=True)
print("Space folder:", SPACE_DIR)

for name in CODE_FILES:
    copy_file(os.path.join(config.PROJECT_DIR, "src", name), os.path.join("src", name))

for path in DATA_FILES:
    copy_file(path, os.path.relpath(path, config.PROJECT_DIR))

write_file("requirements.txt", SPACE_REQUIREMENTS)
write_file("README.md", SPACE_README)

# Anything else in the folder came from somewhere else: list it so it is not uploaded by mistake
expected = set(["README.md", "requirements.txt"])
for name in CODE_FILES:
    expected.add(os.path.join("src", name))
for path in DATA_FILES:
    expected.add(os.path.relpath(path, config.PROJECT_DIR))
for folder, subfolders, files in os.walk(SPACE_DIR):
    if ".git" in subfolders:
        subfolders.remove(".git")
    for name in files:
        relative = os.path.relpath(os.path.join(folder, name), SPACE_DIR)
        if relative not in expected and relative != ".gitattributes":
            print("  NOTE: extra file in the folder, not made by this script:", relative)
print("Done.")
