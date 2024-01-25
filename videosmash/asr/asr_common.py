import abc
import dataclasses
import typing
from typing import Generic, TypeVar

from pydantic import TypeAdapter


@dataclasses.dataclass
class ASRSentence:
    start_time: float
    """秒"""
    end_time: float
    """秒"""
    text: str


T = TypeVar("T")


class BaseAudioRecognizer(abc.ABC, Generic[T]):
    def __init__(self, asr_provider: str, enable_cache: bool) -> None:
        super().__init__()
        self.asr_provider = asr_provider
        self.enable_cache = enable_cache

    @abc.abstractmethod
    async def raw_asr(self, mp3_file_path: str, asr_file_path: str) -> T:
        pass

    @abc.abstractmethod
    def post_raw_asr(self, asr_result: T) -> list[ASRSentence]:
        pass

    def read_cached_asr(self, asr_file_path: str) -> T:
        with open(asr_file_path, "r", encoding="utf8") as f:
            base_cls = self.__orig_bases__[0]  # type: ignore
            ta = TypeAdapter[T](typing.get_args(base_cls)[0])
            return ta.validate_json(f.read())
