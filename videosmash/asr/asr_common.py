import abc
import os
import dataclasses
import typing
from typing import Generic, TypeVar

from pydantic import TypeAdapter

from ..run_cmd import run_cmd
from ..secret import SECRET_MODEL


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

    async def recognize_audio(
            self,
            media_path: str,
            audio_cache_dir: str | None = None,
            asr_cache_dir: str | None = None,
            ) -> list[ASRSentence]:

        dir_name = os.path.dirname(media_path)

        if audio_cache_dir is None:
            audio_cache_dir = dir_name
        os.makedirs(audio_cache_dir, exist_ok=True)

        if asr_cache_dir is None:
            asr_cache_dir = dir_name
        os.makedirs(asr_cache_dir, exist_ok=True)

        file_name = os.path.basename(media_path)
        mp3_file_path = os.path.join(audio_cache_dir, f"{file_name}.mp3")
        asr_file_path = os.path.join(asr_cache_dir, f"{file_name}.{self.asr_provider}.asr.json")

        if not self.enable_cache or not os.path.exists(asr_file_path):
            assert run_cmd(f'{SECRET_MODEL.ffmpeg} -y -i "{media_path}" -vn -f mp3 "{mp3_file_path}"') == 0
            asr_result = await self.raw_asr(mp3_file_path, asr_file_path)
        else:
            asr_result = self.read_cached_asr(asr_file_path)

        return self.post_raw_asr(asr_result)
