import logging
import re

import tiktoken
import markdown
from bs4 import BeautifulSoup
from typing import TypeVar, Final, Tuple

from openai import OpenAI
from pydantic import TypeAdapter

from videosmash.logger import LOGGER, getLogger


def count_string_tokens(string: str) -> int:
    """
    Returns the number of tokens in a text string.

    Args:
        string (str): The text string.

    Returns:
        int: The number of tokens in the text string.
    """
    encoding = tiktoken.get_encoding("cl100k_base")
    return len(encoding.encode(string))


# OPENAI_API_KEY
# OPENAI_BASE_URL
def _create_openai_client() -> OpenAI:
    return OpenAI(api_key="sk-de636409e6c849908a180f35756844bc",  # 替换成真实DashScope的API_KEY
                  base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",  # 填写DashScope服务base_url)
                  )


_OPEN_AI_CLIENT: Final = _create_openai_client()
_DEFAULT_MODEL_NAME = "qwen-long"

_DEFAULT_ONE_PHASE_MODEL_NAME = "qwen-long"
_DEFAULT_TWO_PHASE_MODEL_NAME = "qwen-long"


def md_to_text(input: str) -> str:
    matches = re.findall(r'(```json(?:.+)```)', input, re.S)
    if len(matches) == 1:
        input = matches[0]
    html = markdown.markdown(input, extensions=['fenced_code'])
    soup = BeautifulSoup(html, features="html.parser")
    return soup.get_text().strip()


def _request_gpt_impl(question: str, trace_logger: logging.Logger, model: str) -> Tuple[str, int]:
    if not model:
        model = _DEFAULT_MODEL_NAME
    completion = _OPEN_AI_CLIENT.chat.completions.create(
        temperature=0,
        model=model,
        # response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": "You are a helpful assistant."},
            {"role": "user", "content": question}
        ]
    )

    trace_logger.info("*" * 50)
    trace_logger.info(f"tongyi response -- tongyi_model: {model}")
    trace_logger.info("tongyi request:\n{0}".format(question))
    trace_logger.info(f"tongyi response -- tongyi completion:\n{completion}")
    text = completion.choices[0].message.content
    token_count = completion.usage.prompt_tokens + 3 * completion.usage.completion_tokens
    assert text is not None
    return md_to_text(text), token_count


def request_gpt(
        question: str,
        trace_logger: logging.Logger,
        model: str = _DEFAULT_MODEL_NAME
) -> Tuple[str, int]:
    return _request_gpt_impl(question, trace_logger, model)


T = TypeVar("T")


def request_gpt_one_phase(
        question: str,
        t: type[T],
        trace_logger: logging.Logger,
        model: str = _DEFAULT_ONE_PHASE_MODEL_NAME) -> Tuple[T, int]:
    """
    一阶段调用
    """
    if not model:
        model = _DEFAULT_ONE_PHASE_MODEL_NAME

    result, token_count = request_gpt_validated(question, t, trace_logger, model)
    return result, token_count


def request_gpt_two_phase(
        question: str,
        t: type[T],
        trace_logger: logging.Logger,
        model: str = _DEFAULT_TWO_PHASE_MODEL_NAME) -> Tuple[T, int]:
    """
    二阶段调用
    """
    if not model:
        model = _DEFAULT_TWO_PHASE_MODEL_NAME

    result, token_count = request_gpt_validated(question, t, trace_logger, model)
    return result, token_count

def request_gpt_validated(
        question: str,
        t: type[T],
        trace_logger: logging.Logger,
        model: str = _DEFAULT_MODEL_NAME) -> Tuple[T, int]:
    ans = None
    try:
        ans, token_count = request_gpt(question, trace_logger, model)
        ta = TypeAdapter(t)
        result: T = ta.validate_json(ans)
    except Exception as e:
        trace_logger.error("exception begin #########")
        trace_logger.error(f"model: {model}")
        trace_logger.error(f"question: \n{question}")
        trace_logger.error(f"ans: \n{ans}")
        trace_logger.error("exception end #########")
        trace_logger.exception(e)
        raise e
    return result, token_count
