import dataclasses
from logging import Logger
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Iterable, Literal, Tuple, Optional
from jinja2 import Environment, FileSystemLoader
from pydantic import BaseModel, ValidationError
from pysubs2.time import ms_to_str

from videosmash.clients.gpt_client import count_string_tokens, request_gpt_validated
from videosmash.logger import LOGGER
import pysubs2
from pysubs2 import SSAEvent, SSAFile

SMASH_TPL_ENV = Environment(loader=FileSystemLoader(os.path.join(os.path.dirname(__file__), "templates")))
SMASH_TPL_ENV.globals.update(ms_to_str=ms_to_str)

@dataclasses.dataclass
class ASRSentence:
    start_time: int
    """秒"""
    end_time: int
    """秒"""
    text: str


def iter_parts_in_token_limit(
        lines: list[ASRSentence],
        token_limit: int = 1024
) -> Iterable[list[tuple[int, ASRSentence]]]:
    """将长文本分成若干片段（附带索引号），以便分片处理，避免超出GPT长度限制"""
    parts: list[tuple[int, ASRSentence]] = []
    for i, line in enumerate(lines):
        existed_length = sum(count_string_tokens(line.text) for i, line in parts)
        if existed_length + count_string_tokens(line.text) > token_limit:
            assert len(parts) > 0, f"line too long: {line}"
            yield parts
            parts.clear()
        parts.append((i, line))
    yield parts


class EstimateContextResultModel(BaseModel):
    seq: list[int]
    score: float
    reason: str
    title: str


class EstimateHookResultModel(BaseModel):
    seq: list[int]
    score: float
    type: Literal["start", "end"]


class ClipSubtitleResult(BaseModel):
    title: str
    start_time: str
    end_time: str
    viral_reason: str
    viral_score: float


class RequestParam(BaseModel):
    recognize_prompt: Optional[str]  # 识别hook的提示词
    estimate_prompt: Optional[str]  # 评估的提示词
    gpt_model: Optional[str]  # 一阶段使用gpt模型
    estimate_gpt_model: Optional[str]  # 二阶段使用gpt模型
    language: Optional[str]  # 语言
    clips: Optional[str]  # 切片长度  auto, <30s, 30s-60s, 60s-90s, 90s-180s
    context_size: Optional[int]  # 二阶段上下文扩展长度
    trace_logger: Optional[Logger]  # 追踪的logger

    class Config:
        arbitrary_types_allowed = True


def get_prompt_to_recognize_hook(parts: list[tuple[int, ASRSentence]],
                                 request_param: RequestParam) -> str:
    template = SMASH_TPL_ENV.get_template("recognize_hook.jinja2")
    if request_param.recognize_prompt:
        template = SMASH_TPL_ENV.from_string(request_param.recognize_prompt)
    return template.render(parts=parts)


def get_request_content_tookens(lines: list[ASRSentence]) -> int:
    """
    计算请求内容的大致token数据
    """
    template = SMASH_TPL_ENV.get_template("request_content.jinja2")
    prompt = template.render(lines=enumerate(lines))
    return count_string_tokens(prompt)


def _extract_context_of_hook_result(
        hook_result: EstimateHookResultModel,
        lines: list[ASRSentence],
        token_limit: int = 512
) -> list[tuple[int, ASRSentence]]:
    token_count = 0

    # 先计算hook语句中的token数量
    for i in hook_result.seq:
        line = lines[i]
        token_count += count_string_tokens(line.text)
    start_index = hook_result.seq[0]
    end_index = hook_result.seq[-1] + 1

    # 然后按比例计算上下文容许的token数
    if hook_result.type == "start":
        max_before_context_tokens = int(token_limit * 0.3)
        max_after_context_tokens = int(token_limit * 0.7)
    else:
        max_before_context_tokens = int(token_limit * 0.7)
        max_after_context_tokens = int(token_limit * 0.3)

    # 按量扩充上文
    before_context_tokens = 0
    before_index = start_index
    while before_context_tokens <= max_before_context_tokens and before_index > 0:
        before_index -= 1
        line = lines[before_index]
        before_context_tokens += count_string_tokens(line.text)
    if before_context_tokens > max_before_context_tokens:
        start_index = min(before_index + 1, start_index)
    else:
        start_index = before_index

    # 按量扩充下文
    after_context_tokens = 0
    after_index = end_index
    while after_context_tokens <= max_after_context_tokens and after_index < len(lines):
        line = lines[after_index]
        after_context_tokens += count_string_tokens(line.text)
        after_index += 1
    if after_context_tokens > max_after_context_tokens:
        end_index = max(end_index, after_index - 1)
    else:
        end_index = after_index

    return list(zip(range(start_index, end_index), lines[start_index: end_index]))


def get_prompt_to_estimate_context(
        hook_result: EstimateHookResultModel,
        lines: list[ASRSentence],
        request_param: RequestParam,
        token_limit: int = 512,
) -> str:
    if not token_limit:
        token_limit = 512
    hook_lines = list(f"{i}.{lines[i].text}" for i in hook_result.seq)
    context_lines = _extract_context_of_hook_result(hook_result=hook_result, lines=lines, token_limit=token_limit)
    template = SMASH_TPL_ENV.get_template("estimate_context.jinja2")
    if request_param.estimate_prompt:
        template = SMASH_TPL_ENV.from_string(request_param.estimate_prompt)
    return template.render(hook_lines=hook_lines, context_lines=context_lines)


_GLOBAL_THREAD_POOL_EXECUTOR = ThreadPoolExecutor(max_workers=50)


# 切片长度  auto, <30s, 30s-60s, 60s-90s, 90s-180s

def validate_clip(clip_type: str, lines: list[ASRSentence], clip: EstimateContextResultModel) -> bool:
    """
    修复clip的长度。 如处理成功，则返回true, 否则返回false
    如果clip过长，则截取目标长度，即修改clip数据，并返回true
    如果clip时长不在指定的区间，直接返回false
    """
    clip_dict = {
        'auto': [5, 90],
        '<30': [5, 30],
        '30s-60s': [30, 60],
        '60s-90s': [60, 90],
        '90s-180s': [90, 180]
    }

    target_duration = clip_dict.get(clip_type, clip_dict.get('auto'))

    first = clip.seq[0]
    last = clip.seq[-1]
    start_time = lines[first].start_time // 1000
    end_time = lines[last].end_time // 1000

    duration = end_time - start_time
    # 过滤掉时长过短的数据
    if duration < target_duration[0]:
        return False
    elif duration <= target_duration[1]:
        return True

    # 超长的，截取到指定的区间内
    while duration > target_duration[1]:
        last = last - 1
        end_time = lines[last].end_time // 1000
        duration = end_time - start_time
    LOGGER.info("clip_short")
    clip.seq = [first, last]

    return True


def analyse_contexts(
        lines: list[ASRSentence],
        hook_results: list[EstimateHookResultModel],
        request_param: RequestParam
) -> Tuple[list[EstimateContextResultModel], int]:
    """将话题切入点附近的句子捞出来问下GPT哪些内容是相关的（起承转合的关系判断）"""
    tasks = []
    for hook_result in hook_results[:10]:
        # 有时候llm给出的sep超出了行数，需要特殊处理下
        if max(hook_result.seq) >= len(lines) or min(hook_result.seq) < 0:
            continue

        prompt = get_prompt_to_estimate_context(hook_result, lines, request_param,
                                                token_limit=request_param.context_size)

        tasks.append(_GLOBAL_THREAD_POOL_EXECUTOR.submit(request_gpt_validated, prompt, EstimateContextResultModel,
                                                         request_param.trace_logger, request_param.estimate_gpt_model))

    clip_results: list[EstimateContextResultModel] = []
    token_amount = 0

    for future in as_completed(tasks):
        try:
            clip_result, token_count = future.result()
            token_amount = token_amount + token_count
            # 去除空的数据
            if not clip_result.seq:
                continue

            # 排序，gpt有时返回序号的不连续
            clip_result.seq.sort()
            # 去除不合理的数据, 去除越界的数据
            first = clip_result.seq[0]
            last = clip_result.seq[-1]
            if first >= last or last >= len(lines):
                continue

            #
            if last >= len(lines):
                continue

            # 过滤时长不满足要求的数据, 缩短至指定时长
            if not validate_clip(request_param.clips, lines, clip_result):
                request_param.trace_logger.info('过滤: {0}'.format(clip_result))
                continue

            clip_results.append(clip_result)
        except Exception as e:
            request_param.trace_logger.exception(e)
            continue

    clip_results.sort(key=lambda x: -x.score)
    return clip_results, token_amount


def analyse_hooks(lines: list[ASRSentence], request_param: RequestParam) -> Tuple[list[EstimateHookResultModel], int]:
    """分析文本中能够吸引观众的句子"""

    # 估算请求内容的token数
    request_content_tokens = get_request_content_tookens(lines)
    request_param.trace_logger.info("request_content_tokens estimate: {0}".format(request_content_tokens))

    hook_results: list[EstimateHookResultModel] = []
    token_amount = 0
    for i, parts in enumerate(iter_parts_in_token_limit(lines, token_limit=3072)):
        prompt = get_prompt_to_recognize_hook(parts, request_param)
        # 做一次异常重试
        try:
            hook_task_result, token_count = request_gpt_validated(prompt, list[EstimateHookResultModel],
                                                                  request_param.trace_logger, request_param.gpt_model)
        except Exception as e:
            hook_task_result, token_count = request_gpt_validated(prompt, list[EstimateHookResultModel],
                                                                  request_param.trace_logger, request_param.gpt_model)

        token_amount = token_amount + token_count
        hook_results.extend(hook_task_result)

    hook_results.sort(key=lambda x: -x.score)  # 按分数降序排
    return hook_results, token_amount


def test(request_param: RequestParam) -> list[EstimateContextResultModel]:
    asr_file = 'D:\\video_smash_python_test-main\\tests\\mock_data\\asr\\test.wav.srt'
    asr_lines: list[SSAEvent] = pysubs2.load(asr_file)
    clips, token_amount, hook_samples = clips_from_asr_event(asr_lines, request_param)
    LOGGER.info("*****************最终结果******************")
    LOGGER.info(
        "token_amount: {0}, clips size: {1}, hooks size: {2}".format(token_amount, len(clips), len(hook_samples)))
    LOGGER.info("hook_samples: \n{0}".format(hook_samples))
    LOGGER.info("clips: \n{0}".format(clips))
    return clips


def clips(subtitles: str, request_param: RequestParam) -> Tuple[
    list[ClipSubtitleResult], int, list[EstimateHookResultModel]]:
    asr_lines: list[SSAEvent] = SSAFile.from_string(subtitles)
    clips, token_amount, hook_samples = clips_from_asr_event(asr_lines, request_param)
    request_param.trace_logger.info(
        "token_amount: {0}, clips size: {1}, hooks size: {2}".format(token_amount, len(clips), len(hook_samples)))
    request_param.trace_logger.info("hook_samples: \n{0}".format(hook_samples))
    request_param.trace_logger.info("clips: \n{0}".format(clips))
    return clips, token_amount, hook_samples


def clips_from_asr_event(asr_lines: list[SSAEvent], request_param: RequestParam) -> Tuple[
    list[ClipSubtitleResult], int, list[EstimateHookResultModel]]:
    asr_sentences: list[ASRSentence] = list(
        ASRSentence(segment.start, segment.end, segment.text)
        for segment in asr_lines
    )

    hook_samples, token_amount_hooks = analyse_hooks(asr_sentences, request_param)
    context_results, token_amount_analyse = analyse_contexts(asr_sentences, hook_samples, request_param)

    clip_results: list[ClipSubtitleResult] = []
    for ctx in context_results:
        start_time = pysubs2.time.ms_to_str(asr_lines[ctx.seq[0]].start, True)
        end_title = pysubs2.time.ms_to_str(asr_lines[ctx.seq[-1]].end, True)
        clip = ClipSubtitleResult(title=ctx.title, viral_reason=ctx.reason, viral_score=ctx.score * 10,
                                  start_time=start_time, end_time=end_title)
        clip_results.append(clip)

    return clip_results, token_amount_hooks + token_amount_analyse, hook_samples
