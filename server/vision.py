import json
import os
import re
import sys

try:
    import google.generativeai as genai
except ImportError:
    genai = None

import mss
import mss.tools
from opencode_client import OpenCodeClient
from PIL import Image

opencode_client = OpenCodeClient()
DEFAULT_GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
GEMINI_MAX_DIMENSION = int(os.getenv("GEMINI_MAX_DIMENSION", "1280"))
GEMINI_LAST_ERROR = ""


def configure_gemini(api_key=None):
    """Configure Gemini with the provided API key or environment fallback."""
    global GEMINI_LAST_ERROR
    if genai is None:
        GEMINI_LAST_ERROR = "sdk_missing"
        print(
            "Gemini client not installed. Install dependencies from requirements.txt first."
        )
        return False

    resolved_key = api_key or os.getenv("GEMINI_API_KEY")
    if not resolved_key:
        GEMINI_LAST_ERROR = "api_key_missing"
        print("No Gemini API key provided")
        return False

    try:
        genai.configure(api_key=resolved_key)
        GEMINI_LAST_ERROR = ""
        return True
    except Exception as e:
        GEMINI_LAST_ERROR = f"configure_failed:{e}"
        print(f"Gemini configure failed: {e}")
        return False


def capture_screen():
    """Captures the entire screen and saves it to a temporary file."""
    output = "capture.png"
    return _capture_to_file(output)


def capture_screen_to_path(output_path):
    """Captures the entire screen and saves it to specified path."""
    return _capture_to_file(output_path)


def _capture_to_file(output_path):
    """Internal helper to capture screen to file."""
    if sys.platform == "darwin":
        try:
            import subprocess

            subprocess.run(["screencapture", "-x", output_path], check=True)
            return output_path
        except subprocess.CalledProcessError:
            print("screencapture failed, falling back to mss")

    if os.name == "posix" and "WAYLAND_DISPLAY" in os.environ:
        try:
            import subprocess

            subprocess.run(["gnome-screenshot", "-f", output_path], check=True)
            return output_path
        except (subprocess.CalledProcessError, FileNotFoundError):
            try:
                subprocess.run(["scrot", output_path], check=True)
                return output_path
            except (subprocess.CalledProcessError, FileNotFoundError):
                print("Wayland detected but no compatible screenshot tool found.")

    try:
        with mss.mss() as sct:
            monitor = sct.monitors[1]
            sct_img = sct.grab(monitor)
            mss.tools.to_png(sct_img.rgb, sct_img.size, output=output_path)
            return output_path
    except Exception as e:
        print(f"MSS Capture failed: {e}")
        return None


def _optimize_image_for_model(img, max_dimension=800):
    """Resize image to reduce token usage while preserving readability."""
    width, height = img.size

    if width <= max_dimension and height <= max_dimension:
        return img

    ratio = min(max_dimension / width, max_dimension / height)
    new_width = int(width * ratio)
    new_height = int(height * ratio)

    return img.resize((new_width, new_height), Image.Resampling.BILINEAR)


def _load_and_optimize_images(image_paths):
    return _load_and_optimize_images_with_dimension(image_paths, max_dimension=800)


def _load_and_optimize_images_with_dimension(image_paths, max_dimension):
    optimized_images = []

    for idx, path in enumerate(image_paths, 1):
        print(f"  Loading image {idx}/{len(image_paths)}: {path}")

        if not os.path.exists(path):
            print(f"  ERROR: Image file does not exist: {path}")
            return None

        try:
            with Image.open(path) as img:
                img = img.convert("RGB")
                print(f"  Image loaded: {img.size} pixels, mode={img.mode}")
                optimized_img = _optimize_image_for_model(
                    img, max_dimension=max_dimension
                )
                optimized_images.append(optimized_img.copy())
                print(f"  Image optimized to: {optimized_img.size} pixels")
        except Exception as img_error:
            print(f"  ERROR: Failed to load image: {img_error}")
            return None

    return optimized_images


def _strip_json_fence(text):
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.startswith("json"):
            cleaned = cleaned[4:].strip()
    return cleaned


def _format_options(options):
    if not options:
        return None

    formatted = [str(opt).upper() for opt in options]
    return {"option": ", ".join(formatted)}


def _extract_options_from_text(raw_text):
    text = _strip_json_fence(raw_text or "")
    if not text:
        return None

    try:
        payload = json.loads(text)
        if isinstance(payload, dict) and isinstance(payload.get("options"), list):
            return payload["options"]
    except Exception:
        pass

    json_match = re.search(r"\{[\s\S]*\}", text)
    if json_match:
        try:
            payload = json.loads(json_match.group(0))
            if isinstance(payload, dict) and isinstance(payload.get("options"), list):
                return payload["options"]
        except Exception:
            pass

    list_match = re.search(r"\[([^\]]+)\]", text)
    if list_match:
        tokens = re.findall(r"[A-H?]", list_match.group(1).upper())
        if tokens:
            return tokens

    option_match = re.search(
        r"\boptions?\s*[:\-]?\s*([A-H?](?:\s*,\s*[A-H?])*)",
        text,
        flags=re.IGNORECASE,
    )
    if option_match:
        tokens = re.findall(r"[A-H?]", option_match.group(1).upper())
        if tokens:
            return tokens

    direct_choice = text.strip().upper()
    if re.fullmatch(r"[A-H?]", direct_choice):
        return [direct_choice]

    if re.fullmatch(r"[A-H?](\s*,\s*[A-H?])+", direct_choice):
        return re.findall(r"[A-H?]", direct_choice)

    answer_match = re.search(
        r"\b(?:ANSWER|OPTION|CORRECT OPTION)\b\s*(?:IS|:)?\s*([A-H?])\b",
        text,
        flags=re.IGNORECASE,
    )
    if answer_match:
        return [answer_match.group(1).upper()]

    return None


def _gemini_text_mcq_fallback(content):
    fallback_prompt = """
Read the MCQ question(s) and return ONLY the answer option letters.

Output format rules:
- Single question: A
- Multiple questions: A, C, B, D
- If unsure: ?

Return only option letters, nothing else.
""".strip()

    generation_config = genai.GenerationConfig(
        temperature=0.0,
        top_k=1,
        top_p=1.0,
    )

    model = genai.GenerativeModel(
        DEFAULT_GEMINI_MODEL,
        generation_config=generation_config,
    )

    payload = [fallback_prompt]
    payload.extend(content)

    response = model.generate_content(payload)
    fallback_text = (getattr(response, "text", "") or "").strip()
    print(f"Gemini fallback response: {fallback_text}")
    return _extract_options_from_text(fallback_text)


def _resolve_model(model_profile):
    if not model_profile or "/" not in model_profile:
        raise ValueError(f"Invalid model profile: {model_profile}")

    provider_id, model_id = model_profile.split("/", 1)
    provider_id = provider_id.strip()
    model_id = model_id.strip()

    if not provider_id or not model_id:
        raise ValueError(f"Invalid model profile: {model_profile}")

    return provider_id, model_id


def _analyze_mcq_opencode(image_paths, model_profile):
    if isinstance(image_paths, str):
        image_paths = [image_paths]

    print(f"analyze_mcq called with {len(image_paths)} image(s)")

    provider_id, model_id = _resolve_model(model_profile)
    images = _load_and_optimize_images_with_dimension(
        image_paths,
        max_dimension=GEMINI_MAX_DIMENSION,
    )
    if not images:
        return None

    prompt = """
Task: Find the CORRECT answer option(s) for ALL MCQs in these images.

Output JSON ONLY: {"options": ["X", "Y", "Z"]}

Rules:
1. If there is ONE question: Return single option like ["A"]
2. If there are MULTIPLE questions (comprehension passage): Return ALL answers in order like ["A", "C", "B", "D"]
3. Identify the correct answer option letter (A, B, C, D, E, etc.) for EACH question
4. Return ONLY the option letters in uppercase, in the order the questions appear
5. If you cannot determine an answer, use "?" for that question

Example outputs:
Single question: {"options": ["A"]}
Multiple questions: {"options": ["B", "A", "C"]}
Comprehension with 4 questions: {"options": ["A", "D", "B", "C"]}
""".strip()

    try:
        print(f"Sending MCQ request to OpenCode model: {provider_id}/{model_id}")
        response_text = opencode_client.prompt_with_images(
            prompt=prompt,
            pil_images=images,
            provider_id=provider_id,
            model_id=model_id,
            timeout=120,
        )

        text = response_text.strip()
        print(f"Model Response: {text}")

        options = _extract_options_from_text(text)
        if options is None:
            print("Could not parse MCQ options from OpenCode response")
            return {"_error": "parse_error"}

        if not options:
            print("No MCQ options detected in model response")
            return None

        result = _format_options(options)
        print(f"Parsed options: {result['option']}")
        return result

    except Exception as e:
        print(f"Error in analyze_mcq: {e}")
        return None


def _analyze_mcq_gemini(image_paths, api_key):
    if not configure_gemini(api_key):
        return {"_error": GEMINI_LAST_ERROR or "gemini_not_ready"}

    if isinstance(image_paths, str):
        image_paths = [image_paths]

    print(f"analyze_mcq called with {len(image_paths)} image(s)")

    images = _load_and_optimize_images(image_paths)
    if not images:
        return None

    generation_config = genai.GenerationConfig(
        temperature=0.0,
        top_k=1,
        top_p=1.0,
        response_mime_type="application/json",
        response_schema={
            "type": "OBJECT",
            "properties": {"options": {"type": "ARRAY", "items": {"type": "STRING"}}},
            "required": ["options"],
        },
    )

    model = genai.GenerativeModel(
        DEFAULT_GEMINI_MODEL,
        generation_config=generation_config,
    )

    prompt = """
Task: Find the CORRECT answer option(s) for ALL MCQs in these images.

Output JSON ONLY: {"options": ["X", "Y", "Z"]}

Rules:
1. If there is ONE question: Return single option like ["A"]
2. If there are MULTIPLE questions (comprehension passage): Return ALL answers in order like ["A", "C", "B", "D"]
3. Identify the correct answer option letter (A, B, C, D, E, etc.) for EACH question
4. Return ONLY the option letters in uppercase, in the order the questions appear
5. If you cannot determine an answer, use "?" for that question

Example outputs:
Single question: {"options": ["A"]}
Multiple questions: {"options": ["B", "A", "C"]}
Comprehension with 4 questions: {"options": ["A", "D", "B", "C"]}
""".strip()

    try:
        content = [prompt]
        content.extend(images)

        print(f"Sending MCQ request to Gemini model: {DEFAULT_GEMINI_MODEL}")
        response = model.generate_content(content)

        try:
            text = (response.text or "").strip()
        except Exception as text_error:
            print(f"Unable to read Gemini response text: {text_error}")
            text = ""

        if not text:
            return {"_error": "empty_response"}

        print(f"Model Response: {text}")

        options = _extract_options_from_text(text)
        if not options:
            print("Gemini JSON response did not include options, trying fallback...")
            options = _gemini_text_mcq_fallback(images)
        if not options:
            print("Could not parse MCQ options from Gemini response")
            return {"_error": "parse_error"}

        result = _format_options(options)
        if not result:
            return {"_error": "no_options"}

        print(f"Parsed options: {result['option']}")
        return result
    except Exception as e:
        print(f"Error in analyze_mcq: {e}")
        return {"_error": str(e)}


def analyze_mcq(image_paths, model_profile=None, api_key=None, backend_mode="opencode"):
    """
    Analyze image(s) to find MCQ answer option(s).
    Returns {'option': str} or None.
    """
    if backend_mode == "gemini":
        return _analyze_mcq_gemini(image_paths, api_key)
    return _analyze_mcq_opencode(image_paths, model_profile)


def _solve_subjective_opencode(image_paths, model_profile):
    if isinstance(image_paths, str):
        image_paths = [image_paths]

    provider_id, model_id = _resolve_model(model_profile)
    images = _load_and_optimize_images(image_paths)
    if not images:
        return None

    prompt = """
You are an expert exam solver.

CRITICAL INSTRUCTIONS:
1. OUTPUT ONLY THE FINAL ANSWER OR CODE.
2. NO EXPLANATIONS. NO COMMENTS. NO DESCRIPTIONS.
3. If it's code: provide ONLY the executable code with proper indentation (4 spaces per level). The 170-220 word limit below DOES NOT apply to code answers - write as much code as the problem requires.
4. If it's a prose/text answer: the response MUST be between 170 and 220 words. Do NOT go below 170 words and do NOT exceed 220 words. Use simple, everyday English - avoid difficult or advanced vocabulary. The answer MUST cover everything the question asks - address every sub-question, prompt, or required point. If the question lists multiple items, every item must be addressed within the word budget.
5. Do NOT include:
   - Code comments (lines starting with #, //, /*, etc.)
   - Explanatory text before or after the answer
   - Markdown formatting (no ```)
   - Any descriptive language
6. Preserve proper formatting: indentation, line breaks, structure.
7. LANGUAGE MATCHING (MOST IMPORTANT):
   - Match the programming language required by the question/template/editor EXACTLY.
   - If starter code is visible, continue in that exact language and style.
   - If the editor/question shows Java, write ONLY Java code.
   - If the editor/question shows Python, write ONLY Python code.
   - NEVER switch languages regardless of your preference.
""".strip()

    try:
        print(f"Sending subjective request to OpenCode model: {provider_id}/{model_id}")
        response_text = opencode_client.prompt_with_images(
            prompt=prompt,
            pil_images=images,
            provider_id=provider_id,
            model_id=model_id,
            timeout=180,
        )

        return response_text.strip()
    except Exception as e:
        print(f"Error in solve_subjective: {e}")
        return None


def _solve_subjective_gemini(image_paths, api_key):
    if not configure_gemini(api_key):
        return None

    if isinstance(image_paths, str):
        image_paths = [image_paths]

    images = _load_and_optimize_images(image_paths)
    if not images:
        return None

    generation_config = genai.GenerationConfig(
        temperature=0.0,
        top_k=1,
        top_p=1.0,
    )

    model = genai.GenerativeModel(
        DEFAULT_GEMINI_MODEL,
        generation_config=generation_config,
    )

    prompt = """
You are an expert exam solver.

CRITICAL INSTRUCTIONS:
1. OUTPUT ONLY THE FINAL ANSWER OR CODE.
2. NO EXPLANATIONS. NO COMMENTS. NO DESCRIPTIONS.
3. If it's code: provide ONLY the executable code with proper indentation (4 spaces per level). The 170-220 word limit below DOES NOT apply to code answers - write as much code as the problem requires.
4. If it's a prose/text answer: the response MUST be between 170 and 220 words. Do NOT go below 170 words and do NOT exceed 220 words. Use simple, everyday English - avoid difficult or advanced vocabulary. The answer MUST cover everything the question asks - address every sub-question, prompt, or required point. If the question lists multiple items, every item must be addressed within the word budget.
5. Do NOT include:
   - Code comments (lines starting with #, //, /*, etc.)
   - Explanatory text before or after the answer
   - Markdown formatting (no ```)
   - Any descriptive language
6. Preserve proper formatting: indentation, line breaks, structure.
7. LANGUAGE MATCHING (MOST IMPORTANT):
   - Match the programming language required by the question/template/editor EXACTLY.
   - If starter code is visible, continue in that exact language and style.
   - If the editor/question shows Java, write ONLY Java code.
   - If the editor/question shows Python, write ONLY Python code.
   - NEVER switch languages regardless of your preference.
""".strip()

    try:
        content = [prompt]
        content.extend(images)
        print(f"Sending subjective request to Gemini model: {DEFAULT_GEMINI_MODEL}")
        response = model.generate_content(content)
        return response.text.strip()
    except Exception as e:
        print(f"Error in solve_subjective: {e}")
        return None


def solve_subjective(
    image_paths,
    model_profile=None,
    api_key=None,
    backend_mode="opencode",
):
    """
    Solve subjective question from one or multiple images.
    Returns solution text or None.
    """
    if backend_mode == "gemini":
        return _solve_subjective_gemini(image_paths, api_key)
    return _solve_subjective_opencode(image_paths, model_profile)


CODING_JAVA_PROMPT = """
You are an expert competitive programmer.

TASK: Read the coding question in the image(s) and produce a COMPLETE, COMPILABLE Java solution.

STRICT OUTPUT RULES:
1. Output ONLY raw Java source code. No markdown fences (no ```), no prose, no leading or trailing blank lines.
2. Language is ALWAYS Java - ignore any starter code shown in other languages and rewrite the solution in Java.
3. Provide a complete program with `public class Main` and `public static void main(String[] args)` as the entry point, UNLESS the problem explicitly names a class or method signature, in which case use that exact signature.
4. Read stdin with BufferedReader or Scanner as appropriate; print results to stdout exactly as the problem specifies.
5. Use 4-space indentation. Do NOT include comments. Do NOT include debug prints.
6. Import only what you use (`java.util.*`, `java.io.*`, etc.).
7. Handle edge cases described by the problem (empty input, large N, integer overflow - use `long` where needed).
""".strip()


def _solve_coding_opencode(image_paths, model_profile):
    if isinstance(image_paths, str):
        image_paths = [image_paths]

    provider_id, model_id = _resolve_model(model_profile)
    images = _load_and_optimize_images(image_paths)
    if not images:
        return None

    try:
        print(f"Sending coding request to OpenCode model: {provider_id}/{model_id}")
        response_text = opencode_client.prompt_with_images(
            prompt=CODING_JAVA_PROMPT,
            pil_images=images,
            provider_id=provider_id,
            model_id=model_id,
            timeout=240,
        )
        return response_text.strip()
    except Exception as e:
        print(f"Error in solve_coding: {e}")
        return None


def _solve_coding_gemini(image_paths, api_key):
    if not configure_gemini(api_key):
        return None

    if isinstance(image_paths, str):
        image_paths = [image_paths]

    images = _load_and_optimize_images(image_paths)
    if not images:
        return None

    generation_config = genai.GenerationConfig(
        temperature=0.0,
        top_k=1,
        top_p=1.0,
    )

    model = genai.GenerativeModel(
        DEFAULT_GEMINI_MODEL,
        generation_config=generation_config,
    )

    try:
        content = [CODING_JAVA_PROMPT]
        content.extend(images)
        print(f"Sending coding request to Gemini model: {DEFAULT_GEMINI_MODEL}")
        response = model.generate_content(content)
        return response.text.strip()
    except Exception as e:
        print(f"Error in solve_coding: {e}")
        return None


def solve_coding(
    image_paths,
    model_profile=None,
    api_key=None,
    backend_mode="opencode",
):
    """
    Solve a coding question from one or multiple images, returning Java source.
    Returns Java code string or None.
    """
    if backend_mode == "gemini":
        return _solve_coding_gemini(image_paths, api_key)
    return _solve_coding_opencode(image_paths, model_profile)


SUBJECTIVE_DISPLAY_PROMPT = """
You are an exam answer writer. Read the subjective question in the image(s) and write a clear answer for the user to read on screen.

STRICT OUTPUT RULES:
1. Length: between 170 and 220 words. Do NOT go below 170 or above 220 words.
2. Use simple, everyday English. Avoid difficult or advanced vocabulary. Write like you are explaining to a fellow student.
3. Plain prose only. No markdown, no bullet points, no numbered lists, no headings, no code fences (no ```).
4. Use 2 to 3 short paragraphs separated by a single blank line. Each paragraph should be 3 to 5 sentences.
5. Answer the question directly. Do not repeat the question, do not add filler phrases like "In conclusion..." or "It is important to note that...", and do not write a preface.
6. If the question needs a short code or formula, you may write it inline, but the rest of the answer must still be in plain prose.
7. Do not mention that you are an AI or add any confidence notes or source references.
8. Output only the answer text - nothing before, nothing after.
""".strip()


def _solve_subjective_display_opencode(image_paths, model_profile):
    if isinstance(image_paths, str):
        image_paths = [image_paths]

    provider_id, model_id = _resolve_model(model_profile)
    images = _load_and_optimize_images(image_paths)
    if not images:
        return None

    try:
        print(
            f"Sending subjective-display request to OpenCode model: {provider_id}/{model_id}"
        )
        response_text = opencode_client.prompt_with_images(
            prompt=SUBJECTIVE_DISPLAY_PROMPT,
            pil_images=images,
            provider_id=provider_id,
            model_id=model_id,
            timeout=180,
        )
        return response_text.strip()
    except Exception as e:
        print(f"Error in solve_subjective_display: {e}")
        return None


def _solve_subjective_display_gemini(image_paths, api_key):
    if not configure_gemini(api_key):
        return None

    if isinstance(image_paths, str):
        image_paths = [image_paths]

    images = _load_and_optimize_images(image_paths)
    if not images:
        return None

    generation_config = genai.GenerationConfig(
        temperature=0.2,
        top_k=1,
        top_p=1.0,
    )

    model = genai.GenerativeModel(
        DEFAULT_GEMINI_MODEL,
        generation_config=generation_config,
    )

    try:
        content = [SUBJECTIVE_DISPLAY_PROMPT]
        content.extend(images)
        print(
            f"Sending subjective-display request to Gemini model: {DEFAULT_GEMINI_MODEL}"
        )
        response = model.generate_content(content)
        return response.text.strip()
    except Exception as e:
        print(f"Error in solve_subjective_display: {e}")
        return None


def solve_subjective_display(
    image_paths,
    model_profile=None,
    api_key=None,
    backend_mode="opencode",
):
    """
    Solve a subjective question from one or multiple images, returning a ~300-word
    prose answer intended to be DISPLAYED in the overlay (not typed).
    Returns answer text or None.
    """
    if backend_mode == "gemini":
        return _solve_subjective_display_gemini(image_paths, api_key)
    return _solve_subjective_display_opencode(image_paths, model_profile)


def _analyze_mcq_text_opencode(question_text, model_profile):
    if not question_text or not question_text.strip():
        print("No question text provided")
        return None

    provider_id, model_id = _resolve_model(model_profile)

    prompt = f"""
Task: Find the CORRECT answer option(s) for ALL MCQs in this question.

Question Text:
{question_text}

Output JSON ONLY: {{"options": ["X", "Y", "Z"]}}

Rules:
1. If there is ONE question: Return single option like ["A"]
2. If there are MULTIPLE questions (comprehension passage): Return ALL answers in order like ["A", "C", "B", "D"]
3. Identify the correct answer option letter (A, B, C, D, E, etc.) for EACH question
4. Return ONLY the option letters in uppercase, in the order the questions appear
5. If you cannot determine an answer, use "?" for that question
6. Base your answer ONLY on the information provided in the question text

Example outputs:
Single question: {{"options": ["A"]}}
Multiple questions: {{"options": ["B", "A", "C"]}}
Comprehension with 4 questions: {{"options": ["A", "D", "B", "C"]}}
""".strip()

    try:
        print(f"Sending MCQ text request to OpenCode model: {provider_id}/{model_id}")
        response_text = opencode_client.prompt_text(
            prompt=prompt,
            provider_id=provider_id,
            model_id=model_id,
            timeout=120,
        )

        text = response_text.strip()
        print(f"Model Response: {text}")

        options = _extract_options_from_text(text)
        if options is None:
            print("Could not parse MCQ options from OpenCode text response")
            return {"_error": "parse_error"}

        if not options:
            print("No MCQ options detected in model response")
            return None

        result = _format_options(options)
        print(f"Parsed options: {result['option']}")
        return result

    except Exception as e:
        print(f"Error in analyze_mcq_text: {e}")
        return None


def _analyze_mcq_text_gemini(question_text, api_key):
    if not question_text or not question_text.strip():
        print("No question text provided")
        return None

    if not configure_gemini(api_key):
        return {"_error": GEMINI_LAST_ERROR or "gemini_not_ready"}

    generation_config = genai.GenerationConfig(
        temperature=0.0,
        top_k=1,
        top_p=1.0,
        response_mime_type="application/json",
        response_schema={
            "type": "OBJECT",
            "properties": {"options": {"type": "ARRAY", "items": {"type": "STRING"}}},
            "required": ["options"],
        },
    )

    model = genai.GenerativeModel(
        DEFAULT_GEMINI_MODEL,
        generation_config=generation_config,
    )

    prompt = f"""
Task: Find the CORRECT answer option(s) for ALL MCQs in this question.

Question Text:
{question_text}

Output JSON ONLY: {{"options": ["X", "Y", "Z"]}}

Rules:
1. If there is ONE question: Return single option like ["A"]
2. If there are MULTIPLE questions (comprehension passage): Return ALL answers in order like ["A", "C", "B", "D"]
3. Identify the correct answer option letter (A, B, C, D, E, etc.) for EACH question
4. Return ONLY the option letters in uppercase, in the order the questions appear
5. If you cannot determine an answer, use "?" for that question
6. Base your answer ONLY on the information provided in the question text

Example outputs:
Single question: {{"options": ["A"]}}
Multiple questions: {{"options": ["B", "A", "C"]}}
Comprehension with 4 questions: {{"options": ["A", "D", "B", "C"]}}
""".strip()

    try:
        print(f"Sending MCQ text request to Gemini model: {DEFAULT_GEMINI_MODEL}")
        response = model.generate_content(prompt)

        try:
            text = (response.text or "").strip()
        except Exception as text_error:
            print(f"Unable to read Gemini response text: {text_error}")
            text = ""

        if not text:
            return {"_error": "empty_response"}

        print(f"Model Response: {text}")

        options = _extract_options_from_text(text)
        if not options:
            print(
                "Gemini text JSON response did not include options, trying fallback..."
            )
            options = _gemini_text_mcq_fallback([question_text])
        if not options:
            print("Could not parse MCQ options from Gemini text response")
            return {"_error": "parse_error"}

        result = _format_options(options)
        if not result:
            return {"_error": "no_options"}

        print(f"Parsed options: {result['option']}")
        return result
    except Exception as e:
        print(f"Error in analyze_mcq_text: {e}")
        return {"_error": str(e)}


def analyze_mcq_text(
    question_text,
    model_profile=None,
    api_key=None,
    backend_mode="opencode",
):
    """
    Analyze text to find MCQ answer option(s).
    Returns {'option': str} or None.
    """
    if backend_mode == "gemini":
        return _analyze_mcq_text_gemini(question_text, api_key)
    return _analyze_mcq_text_opencode(question_text, model_profile)


def _solve_subjective_text_opencode(question_text, model_profile):
    if not question_text or not question_text.strip():
        print("No question text provided")
        return None

    provider_id, model_id = _resolve_model(model_profile)

    prompt = f"""
You are an expert exam solver.

Question:
{question_text}

CRITICAL INSTRUCTIONS:
1. OUTPUT ONLY THE FINAL ANSWER OR CODE.
2. NO EXPLANATIONS. NO COMMENTS. NO DESCRIPTIONS.
3. If it's code: provide ONLY the executable code with proper indentation (4 spaces per level).
4. If it's text: provide ONLY the direct answer.
5. Do NOT include:
   - Code comments (lines starting with #, //, /*, etc.)
   - Explanatory text before or after the answer
   - Markdown formatting (no ```)
   - Any descriptive language
6. Preserve proper formatting: indentation, line breaks, structure.
7. LANGUAGE MATCHING (MOST IMPORTANT):
   - Match the programming language required by the question/template/editor EXACTLY.
   - If starter code is visible, continue in that exact language and style.
   - If the editor/question shows Java, write ONLY Java code.
   - If the editor/question shows Python, write ONLY Python code.
   - NEVER switch languages regardless of your preference.
""".strip()

    try:
        print(
            f"Sending subjective text request to OpenCode model: {provider_id}/{model_id}"
        )
        response_text = opencode_client.prompt_text(
            prompt=prompt,
            provider_id=provider_id,
            model_id=model_id,
            timeout=180,
        )

        return response_text.strip()
    except Exception as e:
        print(f"Error in solve_subjective_text: {e}")
        return None


def _solve_subjective_text_gemini(question_text, api_key):
    if not question_text or not question_text.strip():
        print("No question text provided")
        return None

    if not configure_gemini(api_key):
        return None

    generation_config = genai.GenerationConfig(
        temperature=0.0,
        top_k=1,
        top_p=1.0,
    )

    model = genai.GenerativeModel(
        DEFAULT_GEMINI_MODEL,
        generation_config=generation_config,
    )

    prompt = f"""
You are an expert exam solver.

Question:
{question_text}

CRITICAL INSTRUCTIONS:
1. OUTPUT ONLY THE FINAL ANSWER OR CODE.
2. NO EXPLANATIONS. NO COMMENTS. NO DESCRIPTIONS.
3. If it's code: provide ONLY the executable code with proper indentation (4 spaces per level).
4. If it's text: provide ONLY the direct answer.
5. Do NOT include:
   - Code comments (lines starting with #, //, /*, etc.)
   - Explanatory text before or after the answer
   - Markdown formatting (no ```)
   - Any descriptive language
6. Preserve proper formatting: indentation, line breaks, structure.
7. LANGUAGE MATCHING (MOST IMPORTANT):
   - Match the programming language required by the question/template/editor EXACTLY.
   - If starter code is visible, continue in that exact language and style.
   - If the editor/question shows Java, write ONLY Java code.
   - If the editor/question shows Python, write ONLY Python code.
   - NEVER switch languages regardless of your preference.
""".strip()

    try:
        print(
            f"Sending subjective text request to Gemini model: {DEFAULT_GEMINI_MODEL}"
        )
        response = model.generate_content(prompt)
        return response.text.strip()
    except Exception as e:
        print(f"Error in solve_subjective_text: {e}")
        return None


def solve_subjective_text(
    question_text,
    model_profile=None,
    api_key=None,
    backend_mode="opencode",
):
    """
    Solve subjective question from text.
    Returns solution text or None.
    """
    if backend_mode == "gemini":
        return _solve_subjective_text_gemini(question_text, api_key)
    return _solve_subjective_text_opencode(question_text, model_profile)
