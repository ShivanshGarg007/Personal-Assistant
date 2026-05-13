"""Red-green TDD tests for vision.solve_coding (Java coding question solver)."""
from unittest.mock import MagicMock, patch

import pytest

import vision


def _fake_images():
    img = MagicMock(name="PILImage")
    img.size = (800, 450)
    return [img]


def test_solve_coding_is_callable():
    """solve_coding must exist as a public function."""
    assert callable(getattr(vision, "solve_coding", None))


def test_solve_coding_dispatches_to_opencode_by_default():
    """Default backend_mode='opencode' should call the opencode helper."""
    with patch.object(vision, "_solve_coding_opencode", return_value="JAVA_CODE") as oc, \
         patch.object(vision, "_solve_coding_gemini") as gm:
        result = vision.solve_coding(
            ["a.png"], model_profile="google/gemini-2.5-flash"
        )
    assert result == "JAVA_CODE"
    oc.assert_called_once_with(["a.png"], "google/gemini-2.5-flash")
    gm.assert_not_called()


def test_solve_coding_dispatches_to_gemini_when_backend_mode_gemini():
    """backend_mode='gemini' should call the gemini helper with the api_key."""
    with patch.object(vision, "_solve_coding_gemini", return_value="JAVA_CODE") as gm, \
         patch.object(vision, "_solve_coding_opencode") as oc:
        result = vision.solve_coding(
            ["a.png"], api_key="KEY_X", backend_mode="gemini"
        )
    assert result == "JAVA_CODE"
    gm.assert_called_once_with(["a.png"], "KEY_X")
    oc.assert_not_called()


def test_solve_coding_opencode_returns_none_when_images_fail_to_load():
    """If image loading fails, opencode helper must return None without calling the client."""
    with patch.object(vision, "_load_and_optimize_images", return_value=None), \
         patch.object(vision.opencode_client, "prompt_with_images") as client_call:
        result = vision._solve_coding_opencode(["missing.png"], "google/gemini-2.5-flash")
    assert result is None
    client_call.assert_not_called()


def test_solve_coding_opencode_sends_java_prompt():
    """The opencode prompt must explicitly require Java and forbid markdown/comments."""
    images = _fake_images()
    with patch.object(vision, "_load_and_optimize_images", return_value=images), \
         patch.object(vision.opencode_client, "prompt_with_images",
                      return_value="public class Main {}") as client_call:
        vision._solve_coding_opencode(["a.png"], "google/gemini-2.5-flash")

    client_call.assert_called_once()
    kwargs = client_call.call_args.kwargs
    prompt = kwargs["prompt"]
    assert "Java" in prompt
    assert "public static void main" in prompt
    # Must instruct no markdown fences and no prose
    lowered = prompt.lower()
    assert "markdown" in lowered or "```" in prompt
    # Must be using the right model fields
    assert kwargs["provider_id"] == "google"
    assert kwargs["model_id"] == "gemini-2.5-flash"
    assert kwargs["pil_images"] == images


def test_solve_coding_opencode_strips_response_whitespace():
    """Response should be stripped of surrounding whitespace before return."""
    with patch.object(vision, "_load_and_optimize_images", return_value=_fake_images()), \
         patch.object(vision.opencode_client, "prompt_with_images",
                      return_value="   public class Main {}\n  \n"):
        result = vision._solve_coding_opencode(["a.png"], "google/gemini-2.5-flash")
    assert result == "public class Main {}"


def test_solve_coding_gemini_sends_java_prompt():
    """The gemini helper must build a Java-specific prompt and pass images."""
    images = _fake_images()
    fake_model = MagicMock()
    fake_model.generate_content.return_value.text = "public class Main {}"

    fake_genai = MagicMock()
    fake_genai.GenerativeModel.return_value = fake_model
    fake_genai.GenerationConfig.return_value = MagicMock()

    with patch.object(vision, "configure_gemini", return_value=True), \
         patch.object(vision, "_load_and_optimize_images", return_value=images), \
         patch.object(vision, "genai", fake_genai):
        result = vision._solve_coding_gemini(["a.png"], "API_KEY")

    assert result == "public class Main {}"
    call_args = fake_model.generate_content.call_args.args[0]
    prompt = call_args[0]
    assert "Java" in prompt
    assert "public static void main" in prompt
    # images must be appended after the prompt
    assert call_args[1:] == images


def test_solve_coding_gemini_returns_none_when_configure_fails():
    """If configure_gemini fails, helper must return None."""
    with patch.object(vision, "configure_gemini", return_value=False):
        assert vision._solve_coding_gemini(["a.png"], "BAD") is None
