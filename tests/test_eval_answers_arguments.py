# eval_answers.py must stop on arguments it does not understand, before loading models or the key.
# Every command here contains "dry" in fourth place, so even if a guard broke, no Gemini call is made.

import os
import subprocess
import sys

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run(arguments):
    return subprocess.run([sys.executable, os.path.join("src", "eval_answers.py")] + arguments,
                          capture_output=True, text=True, cwd=PROJECT_DIR, timeout=120)


def test_unknown_mode_stops_with_an_error():
    result = run(["10", "gemini-3.1-flash-lite", "rfr", "dry"])
    assert result.returncode != 0
    assert "Unknown mode 'rfr'" in result.stderr
    assert "DRY RUN" not in result.stdout


def test_words_glued_into_one_option_stop_with_an_error():
    # What zsh passed in the accident: "rrf dry tag=stage3" as one argument -> option "rrf dry tag"
    result = run(["10", "gemini-3.1-flash-lite", "rrf", "dry", "rrf dry tag=stage3"])
    assert result.returncode != 0
    assert "Unknown option 'rrf dry tag='" in result.stderr


def test_extra_words_stop_with_an_error():
    result = run(["10", "gemini-3.1-flash-lite", "rrf", "dry", "extra"])
    assert result.returncode != 0
    assert "Too many words" in result.stderr


def test_rewrite_live_refuses_a_dry_run():
    result = run(["10", "gemini-3.1-flash-lite", "rewrite_live", "dry"])
    assert result.returncode != 0
    assert "no dry run" in result.stderr
