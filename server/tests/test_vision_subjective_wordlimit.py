"""Red-green tests for the prose word-limit constraint on solve_subjective.

Alt+J (typed) and Alt+K (keypressed) both call vision.solve_subjective. For
PROSE answers they must produce 170 to 220 words and fully cover the question.
Code answers must NOT be constrained by the word limit.
"""
from unittest.mock import MagicMock, patch

import pytest

import vision


def _fake_images():
    img = MagicMock(name="PILImage")
    img.size = (800, 450)
    return [img]


def _capture_opencode_prompt():
    images = _fake_images()
    with patch.object(vision, "_load_and_optimize_images", return_value=images), \
         patch.object(vision.opencode_client, "prompt_with_images",
                      return_value="ok") as client_call:
        vision._solve_subjective_opencode(["a.png"], "google/gemini-2.5-flash")
    return client_call.call_args.kwargs["prompt"]


def _capture_gemini_prompt():
    fake_model = MagicMock()
    fake_model.generate_content.return_value.text = "ok"
    fake_genai = MagicMock()
    fake_genai.GenerativeModel.return_value = fake_model
    fake_genai.GenerationConfig.return_value = MagicMock()

    with patch.object(vision, "configure_gemini", return_value=True), \
         patch.object(vision, "_load_and_optimize_images", return_value=_fake_images()), \
         patch.object(vision, "genai", fake_genai):
        vision._solve_subjective_gemini(["a.png"], "API_KEY")
    return fake_model.generate_content.call_args.args[0][0]


def test_opencode_subjective_prompt_enforces_170_to_220_word_range_for_prose():
    prompt = _capture_opencode_prompt()
    assert "170" in prompt
    assert "220" in prompt
    assert "word" in prompt.lower()


def test_opencode_subjective_prompt_requires_full_coverage_of_question():
    prompt = _capture_opencode_prompt().lower()
    # Must instruct the model to cover everything the question asks - guard
    # against phrasing drift by accepting any of these synonyms.
    assert any(
        phrase in prompt
        for phrase in ("cover every", "cover everything", "address every", "address all")
    )


def test_opencode_subjective_prompt_exempts_code_from_word_limit():
    prompt = _capture_opencode_prompt().lower()
    # The word-limit rule must explicitly NOT apply to code so coding answers
    # stay complete and compilable.
    assert "code" in prompt
    assert "word limit" in prompt or "word count" in prompt or "do not apply" in prompt


def test_gemini_subjective_prompt_enforces_250_to_300_word_range_for_prose():
    prompt = _capture_gemini_prompt()
    assert "250" in prompt
    assert "300" in prompt
    assert "word" in prompt.lower()


def test_gemini_subjective_prompt_requires_full_coverage_of_question():
    prompt = _capture_gemini_prompt().lower()
    assert any(
        phrase in prompt
        for phrase in ("cover every", "cover everything", "address every", "address all")
    )
