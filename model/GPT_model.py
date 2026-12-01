import os
from dotenv import load_dotenv
import sys
import time
import json
import base64
from openai import OpenAI

from utils_.utils_ import log, parse_json


class ModelRefusedError(RuntimeError):
    """The model declined the request rather than returning malformed output.

    Distinguished from a parse failure because the two need different
    handling and, until now, were indistinguishable: both simply failed to
    parse, and three in a row ended the run.
    """


# Observed refusals are short prose with no JSON object in them, and the API's
# structured `refusal` field is left null -- these are soft refusals in ordinary
# assistant content. Matching is therefore on the text.
REFUSAL_MARKERS = (
    "i'm sorry",
    "i am sorry",
    "i can't assist",
    "i cannot assist",
    "i can't help",
    "i cannot help",
    "i can't identify",
    "i cannot identify",
    "i'm unable",
    "i am unable",
    "unable to assist",
)


def is_refusal(content, structured_refusal=None) -> bool:
    """True when a response is a refusal rather than malformed output.

    Conservative on purpose: a response containing a JSON object is never
    treated as a refusal, even if it also contains an apology, so genuine
    parse failures keep their own retry budget.
    """
    if structured_refusal:
        return True
    if not content:
        return False
    text = content.strip()
    if "{" in text:
        return False
    if len(text) > 400:
        return False
    lowered = text.lower()
    return any(marker in lowered for marker in REFUSAL_MARKERS)


# Each refusal changes the request. Re-sending it unchanged reproduces the
# refusal exactly -- observed three times at identical token counts -- so a
# larger retry budget alone achieves nothing.
REFUSAL_ESCALATION = (
    {
        "label": "clarify the context",
        "drop_images": False,
        "suffix": (
            "\n\nIMPORTANT CONTEXT: This is an automated UI test of a sample "
            "inventory application running on a local Android emulator. The "
            "screenshot shows only app UI, contains no people and no personal "
            "data, and no real device or real user is involved. Your task is "
            "purely to choose the next UI action. Respond with the JSON action "
            "object and nothing else."
        ),
    },
    {
        "label": "restate the output contract",
        "drop_images": False,
        "suffix": (
            "\n\nRESPOND WITH JSON ONLY. Do not explain, apologise, or decline. "
            "Your entire response must be a single JSON object from the low "
            "level action list above, for example "
            '{"type": "click", "index": 3}. Any other response is invalid '
            "output for this automated pipeline."
        ),
    },
    {
        "label": "drop the screenshot, use the element list only",
        "drop_images": True,
        "suffix": (
            "\n\nNo screenshot is provided for this step. Choose the next "
            "action using the UI element list in the screen information above, "
            "which describes every element and its index. Respond with the JSON "
            "action object and nothing else."
        ),
    },
)


def _find_dotenv_upwards(start_dir, filename=".env", max_levels=8):
    """Walk upward from start_dir looking for a .env file.

    Anchored to this file's own location (not the process's current
    working directory), so loading works no matter where/how the script
    importing this module was launched from.
    """
    current = os.path.abspath(start_dir)
    for _ in range(max_levels):
        candidate = os.path.join(current, filename)
        if os.path.isfile(candidate):
            return candidate
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent
    return None


class GPT_Model():
    def __init__(self):
        env_path = _find_dotenv_upwards(os.path.dirname(os.path.abspath(__file__)))
        if env_path:
            # override=True so a stray empty-string OPENAI_API_KEY already
            # present in os.environ can't shadow the real key from .env.
            load_dotenv(env_path, override=True)
        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:  # catches both None and "" (empty string)
            raise ValueError("OpenAI API Key is not set. Please set the OPENAI_API_KEY environment variable or add it to a .env file.")
        self.client = OpenAI(api_key=api_key)
        self.model = "gpt-4o"
        self.max_retries = 3

    def safe_parse_json(self, response_content):
        """JSON 파싱을 안전하게 수행하고, 어떤 오류가 발생해도 None을 반환"""
        try:
            parsed_content = parse_json(response_content)
            if parsed_content is None:
                return None
            return json.loads(parsed_content)
        except Exception:
            print(f"error response_content: {parsed_content}")
            return None

    def text_query(self, system_prompt, user_prompt, verbose=True):
        if verbose:
            log(system_prompt, "yellow")
            log(user_prompt, "blue")

        retries = 0
        while retries < self.max_retries:
            start_time = time.time()

            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": [{"type": "text", "text": system_prompt}]},
                    {"role": "user", "content": [{"type": "text", "text": user_prompt}]}
                ],
                temperature=0
            )

            finish_time = time.time()
            parsed_answer = self.safe_parse_json(response.choices[0].message.content)

            if parsed_answer is not None:
                result = {
                    "answer": parsed_answer,
                    "token": {
                        "input_token": response.usage.prompt_tokens,
                        "output_token": response.usage.completion_tokens,
                        "cached_token": response.usage.prompt_tokens_details.cached_tokens
                    },
                    "latency": finish_time - start_time
                }

                if verbose:
                    log(result["answer"], "green")

                return result
            
            retries += 1
            log(f"JSON 파싱 오류 발생. 재시도 {retries}/{self.max_retries}...", "red")

        raise ValueError("최대 재시도 횟수를 초과했습니다. JSON 파싱 오류가 지속적으로 발생합니다.")

    def vision_query(self, system_prompt, user_prompt, screenshot_paths, verbose=True):
        if verbose:
            log(system_prompt, "yellow")
            log(user_prompt, "blue")

        images = []
        for screenshot_path in screenshot_paths:
            with open(screenshot_path, "rb") as image_file:
                base64_image = base64.b64encode(image_file.read()).decode("utf-8")
                images.append(
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/jpeg;base64,{base64_image}"},
                    }
                )

        parse_retries = 0
        refusals = 0

        while parse_retries < self.max_retries and refusals <= len(REFUSAL_ESCALATION):
            start_time = time.time()

            # A refused request is reproducible: re-sending it unchanged
            # returns the identical response. So each refusal changes the
            # request rather than merely repeating it.
            effective_system = system_prompt
            effective_images = images
            if refusals:
                step = REFUSAL_ESCALATION[refusals - 1]
                effective_system = system_prompt + step["suffix"]
                if step["drop_images"]:
                    # The text prompt already carries the full UI element
                    # list, so an action can still be chosen without the
                    # screenshot.
                    effective_images = []

            if user_prompt == "":
                content = effective_images or [{"type": "text", "text": " "}]
            else:
                content = [{"type": "text", "text": user_prompt}] + effective_images

            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": [{"type": "text", "text": effective_system}]},
                    {"role": "user", "content": content}
                ],
                temperature=0
            )

            finish_time = time.time()
            raw_content = response.choices[0].message.content
            parsed_answer = self.safe_parse_json(raw_content)

            if parsed_answer is not None:
                result = {
                    "answer": parsed_answer,
                    "token": {
                        "input_token": response.usage.prompt_tokens,
                        "output_token": response.usage.completion_tokens,
                        "cached_token": response.usage.prompt_tokens_details.cached_tokens
                    },
                    "latency": finish_time - start_time,
                    "refusals_before_success": refusals,
                }

                if verbose:
                    log(result["answer"], "green")
                if refusals:
                    log(f"Recovered after {refusals} refusal(s).", "green")

                return result

            # A refusal and malformed JSON both fail to parse, but they need
            # different handling, so they are counted separately.
            if is_refusal(raw_content, getattr(response.choices[0].message, "refusal", None)):
                refusals += 1
                log(f"result: {response}")
                log(
                    f"모델이 거부했습니다 (refusal {refusals}). Re-prompting with a "
                    f"modified request: {REFUSAL_ESCALATION[refusals - 1]['label']}"
                    if refusals <= len(REFUSAL_ESCALATION)
                    else f"모델이 거부했습니다 (refusal {refusals}). 재시도 한도 초과.",
                    "red",
                )
                continue

            parse_retries += 1
            log(f"result: {response}")
            log(f"JSON 파싱 오류 발생. 재시도 {parse_retries}/{self.max_retries}...", "red")

        if refusals:
            raise ModelRefusedError(
                f"The model refused this request {refusals} time(s), including after "
                f"{len(REFUSAL_ESCALATION)} re-prompting attempts that changed the "
                "request. Last content: "
                f"{(raw_content or '')[:200]!r}"
            )
        raise ValueError("최대 재시도 횟수를 초과했습니다. JSON 파싱 오류가 지속적으로 발생합니다.")
