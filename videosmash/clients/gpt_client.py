import tiktoken
import markdown
from bs4 import BeautifulSoup
from openai import OpenAI, AzureOpenAI
from typing import Literal, TypeVar, Final, Tuple
from pydantic import TypeAdapter

from ..secret import SECRET_MODEL


def count_string_tokens(string: str, model_name: Literal["gpt-4", "gpt-3.5-turbo"] = "gpt-4") -> int:
    """
    Returns the number of tokens in a text string.

    Args:
        string (str): The text string.
        model_name (str): The name of the encoding to use. (e.g., "gpt-3.5-turbo")

    Returns:
        int: The number of tokens in the text string.
    """
    encoding = tiktoken.get_encoding("cl100k_base")
    return len(encoding.encode(string))


GPT_MODEL = Literal[
    "gpt-4-0613",  # azure用这个
    "gpt-4-1106-preview",  # gpt4目前最新的
    "gpt-3.5-turbo",
]
"""GPT_MODEL常用的就这几个好了，确实需要更多模型的话，参考这个链接去补https://platform.openai.com/docs/models"""


def _create_openai_client() -> OpenAI:
    if SECRET_MODEL.azure_gpt is not None:
        print("using azure gpt")
        return AzureOpenAI(
            api_key=SECRET_MODEL.azure_gpt.api_key,
            api_version=SECRET_MODEL.azure_gpt.api_version,
            azure_endpoint=SECRET_MODEL.azure_gpt.azure_endpoint
        )
    elif SECRET_MODEL.gpt is not None:
        print("using gpt")
        return OpenAI(
            base_url=SECRET_MODEL.gpt.base_url,
            api_key=SECRET_MODEL.gpt.api_key
        )
    else:
        raise Exception("gpt or azure_gpt must present in secret.json")


_OPEN_AI_CLIENT: Final = _create_openai_client()


def md_to_text(input: str) -> str:
    html = markdown.markdown(input, extensions=['fenced_code'])
    soup = BeautifulSoup(html, features="html.parser")
    return soup.get_text().strip()


def _request_gpt_impl(question: str, model: GPT_MODEL) -> Tuple[str, int]:
    completion = _OPEN_AI_CLIENT.chat.completions.create(
        model=model,
        # response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": "你是一个地道的中国人，是一名专业的编剧，你非常认真严谨"},
            {"role": "user", "content": question}
        ]
    )

    token_count = completion.usage.prompt_tokens + 2 * completion.usage.completion_tokens
    print(completion)
    print(completion.usage)
    text = completion.choices[0].message.content
    assert text is not None
    return md_to_text(text), token_count


def request_gpt(
        question: str,
        model: GPT_MODEL = "gpt-4-0613"
        ) -> Tuple[str, int]:
    return _request_gpt_impl(question, model)


T = TypeVar("T")


def request_gpt_validated(
        question: str,
        t: type[T],
        model: GPT_MODEL = "gpt-4-0613") -> Tuple[T, int]:
    ans, token_count = request_gpt(question, model)
    print(ans)
    ta = TypeAdapter(t)
    try:
        result: T = ta.validate_json(ans)
    except Exception as e:
        print(ans)
        raise e
    return result, token_count
