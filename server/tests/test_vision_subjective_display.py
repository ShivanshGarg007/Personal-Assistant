"""Red-green TDD tests for vision.solve_subjective_display (~300-word answer)."""
from unittest.mock import MagicMock, patch

import pytest

import vision


def _fake_images():
    img = MagicMock(name="PILImage")
    img.size = (800, 450)
    return [img]


def test_solve_subjective_display_is_callable():
    assert callable(getattr(vision, "solve_subjective_display", None))


def test_solve_subjective_display_dispatches_to_opencode_by_default():
    with patch.object(vision, "_solve_subjective_display_opencode", return_value="ANS") as oc, \
         patch.object(vision, "_solve_subjective_display_gemini") as gm:
        result = vision.solve_subjective_display(
            ["a.png"], model_profile="google/gemini-2.5-flash"
        )
    assert result == "ANS"
    oc.assert_called_once_with(["a.png"], "google/gemini-2.5-flash")
    gm.assert_not_called()


def test_solve_subjective_display_dispatches_to_gemini_when_backend_mode_gemini():
    with patch.object(vision, "_solve_subjective_display_gemini", return_value="ANS") as gm, \
         patch.object(vision, "_solve_subjective_display_opencode") as oc:
        result = vision.solve_subjective_display(
            ["a.png"], api_key="KEY_X", backend_mode="gemini"
        )
    assert result == "ANS"
    gm.assert_called_once_with(["a.png"], "KEY_X")
    oc.assert_not_called()


def test_solve_subjective_display_opencode_returns_none_when_images_fail_to_load():
    with patch.object(vision, "_load_and_optimize_images", return_value=None), \
         patch.object(vision.opencode_client, "prompt_with_images") as client_call:
        result = vision._solve_subjective_display_opencode(["missing.png"], "google/gemini-2.5-flash")
    assert result is None
    client_call.assert_not_called()


def test_solve_subjective_display_opencode_prompt_specifies_300_words_and_plain_prose():
    images = _fake_images()
    with patch.object(vision, "_load_and_optimize_images", return_value=images), \
         patch.object(vision.opencode_client, "prompt_with_images",
                      return_value="Answer body.") as client_call:
        vision._solve_subjective_display_opencode(["a.png"], "google/gemini-2.5-flash")

    client_call.assert_called_once()
    prompt = client_call.call_args.kwargs["prompt"]
    assert "300" in prompt, "Prompt must target ~300 words"
    lowered = prompt.lower()
    assert "word" in lowered
    # Should explicitly forbid markdown / code fences so output renders as prose.
    assert "markdown" in lowered or "```" in prompt
    # Should be display-oriented prose, not typed input - no instruction to be a "typed" answer.
    assert client_call.call_args.kwargs["pil_images"] == images
    assert client_call.call_args.kwargs["provider_id"] == "google"
    assert client_call.call_args.kwargs["model_id"] == "gemini-2.5-flash"


def test_solve_subjective_display_opencode_strips_response_whitespace():
    with patch.object(vision, "_load_and_optimize_images", return_value=_fake_images()), \
         patch.object(vision.opencode_client, "prompt_with_images",
                      return_value="  hello world  \n"):
        result = vision._solve_subjective_display_opencode(["a.png"], "google/gemini-2.5-flash")
    assert result == "hello world"


def test_solve_subjective_display_gemini_sends_300_word_prompt():
    images = _fake_images()
    fake_model = MagicMock()
    fake_model.generate_content.return_value.text = "Answer body."

    fake_genai = MagicMock()
    fake_genai.GenerativeModel.return_value = fake_model
    fake_genai.GenerationConfig.return_value = MagicMock()

    with patch.object(vision, "configure_gemini", return_value=True), \
         patch.object(vision, "_load_and_optimize_images", return_value=images), \
         patch.object(vision, "genai", fake_genai):
        result = vision._solve_subjective_display_gemini(["a.png"], "API_KEY")

    assert result == "Answer body."
    call_args = fake_model.generate_content.call_args.args[0]
    prompt = call_args[0]
    assert "300" in prompt
    assert call_args[1:] == images


def test_solve_subjective_display_gemini_returns_none_when_configure_fails():
    with patch.object(vision, "configure_gemini", return_value=False):
        assert vision._solve_subjective_display_gemini(["a.png"], "BAD") is None
