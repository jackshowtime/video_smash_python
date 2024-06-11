import dataclasses
from logging import Logger
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Iterable, Literal, Tuple, Optional
from jinja2 import Environment, FileSystemLoader
from pydantic import BaseModel
from pysubs2.time import ms_to_str

from videosmash.clients.tongyi_client import count_string_tokens, request_gpt_one_phase, request_gpt_two_phase
from videosmash.logger import LOGGER
import pysubs2
from pysubs2 import SSAEvent
from difflib import SequenceMatcher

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


class EstimateResultModel(BaseModel):
    seq: list[int]  # 内容的序号列表
    start_index: Optional[int] = 0  # 修正后的下界
    end_index: Optional[int] = 0  # 修正后的上界
    duration_satisfy_type: Optional[int] = 0  # 时长是否满足要求, 0:严格满足， 1:稍短  2:过短


class EstimateContextResultModel(EstimateResultModel):
    score: float  # 得分
    reason: str  # 得分理由
    title: str  # 标题


class EstimateHookResultModel(EstimateResultModel):
    score: float
    type: Literal["start", "end"]


class ClipSubtitleResult(BaseModel):
    title: str  # 标题
    start_time: str  # 开始时间
    end_time: str  # 结束时间
    viral_reason: str  # 得分理由
    viral_score: float  # 流行度得分
    duration_satisfy_type: Optional[int] = 0  # 时长是否满足要求, 0:严格满足， 1:稍短  2:过短


class RequestParam(BaseModel):
    recognize_prompt: Optional[str]  # 识别hook的提示词
    estimate_prompt: Optional[str]  # 评估的提示词
    gpt_model: Optional[str]  # 一阶段使用gpt模型
    estimate_gpt_model: Optional[str]  # 二阶段使用gpt模型
    language: Optional[str]  # 语言
    clips: Optional[str]  # 切片长度  Auto, <30s, 30s-60s, 60s-90s, 90s-180s
    trace_logger: Optional[Logger]  # 追踪的logger

    class Config:
        arbitrary_types_allowed = True


def get_prompt_to_recognize_hook(parts: list[tuple[int, ASRSentence]],
                                 request_param: RequestParam) -> str:
    template = SMASH_TPL_ENV.get_template("recognize_hook.jinja2")
    if request_param.recognize_prompt:
        template = SMASH_TPL_ENV.from_string(request_param.recognize_prompt)
    return template.render(parts=parts)


def get_request_content_tokens(lines: list[ASRSentence]) -> int:
    """
    计算请求内容的大致token数据
    """
    template = SMASH_TPL_ENV.get_template("request_content.jinja2")
    prompt = template.render(lines=enumerate(lines))
    return count_string_tokens(prompt)


def expand_index_within_time(
        hook_result: EstimateHookResultModel,
        lines: list[ASRSentence],
        clip_type: Optional[str]
) -> bool:
    """
    切片长度  Auto, <30s, 30s-60s, 60s-90s, 90s-180s
    计算给定hook的上下界下标。
    若扩充后时间超长，多于目标长度的2倍，但返回false
    """
    # 先计算hook语句的时长
    start_index = hook_result.seq[0]
    end_index = hook_result.seq[-1]
    duration = lines[end_index].end_time - lines[start_index].start_time

    # 目标时长扩大1.2倍，后面对结果就不做截断了
    target_duration = get_target_duration(clip_type)[0] * 1000

    # 然后按比例计算上下文容许的token数
    if hook_result.type == "start":
        max_before_context_time = target_duration * 0.2
        max_after_context_time = target_duration * 1.2 - duration
    else:
        max_before_context_time = target_duration * 1.2 - duration
        max_after_context_time = target_duration * 0.2

    # 向前按量扩充上文
    before_context_time = 0
    while before_context_time < max_before_context_time and start_index > 0:
        start_index -= 1
        line = lines[start_index]
        before_context_time += (line.end_time - line.start_time)

    # 向后按量扩充下文
    after_context_time = 0
    while after_context_time < max_after_context_time and end_index < len(lines) - 1:
        end_index += 1
        line = lines[end_index]
        after_context_time += (line.end_time - line.start_time)

    hook_result.start_index = start_index
    hook_result.end_index = end_index

    # 补充
    final_duration = lines[end_index].end_time - lines[start_index].start_time
    return final_duration <= target_duration * 2


def get_prompt_to_estimate_context(
        hook_result: EstimateHookResultModel,
        lines: list[ASRSentence],
        request_param: RequestParam,
) -> str:
    hook_lines = list(f"{i}.{lines[i].text}" for i in hook_result.seq)

    start_index = hook_result.start_index
    end_index = hook_result.end_index
    context_lines = list(zip(range(start_index, end_index), lines[start_index: end_index]))

    template = SMASH_TPL_ENV.get_template("estimate_context.jinja2")
    if request_param.estimate_prompt:
        template = SMASH_TPL_ENV.from_string(request_param.estimate_prompt)
    return template.render(hook_lines=hook_lines, context_lines=context_lines)


_GLOBAL_THREAD_POOL_EXECUTOR = ThreadPoolExecutor(max_workers=50)


def get_target_duration(clip_type: str) -> tuple[int, int]:
    """
    获取切片目标时长, 切片长度  auto, <30s, 30s-60s, 60s-90s, 90s-180s
    """
    clip_dict = {
        'Auto': [60, 30, 15],
        '<30s': [30, 10, 10],
        '30s-60s': [60, 30, 20],
        '60s-90s': [90, 50, 40],
        '90s-3min': [180, 90, 60]
    }

    target_duration = clip_dict.get(clip_type, clip_dict.get('Auto'))
    return target_duration


def validate_clip(clip_type: str, lines: list[ASRSentence], clip: EstimateContextResultModel):
    """
    过滤时间短的clip
    """
    target_duration = get_target_duration(clip_type)

    first = clip.seq[0]
    last = clip.seq[-1]
    start_time = lines[first].start_time // 1000
    end_time = lines[last].end_time // 1000

    duration = end_time - start_time
    # 时长过短的数据打个标
    if duration < target_duration[1]:
        clip.duration_satisfy_type = 1

    # 时长过短的数据打个标
    if duration < target_duration[2]:
        clip.duration_satisfy_type = 2


def analyse_contexts(
        lines: list[ASRSentence],
        hook_results: list[EstimateHookResultModel],
        request_param: RequestParam
) -> Tuple[list[EstimateContextResultModel], int]:
    """将话题切入点附近的句子捞出来问下GPT哪些内容是相关的（起承转合的关系判断）"""
    tasks = []
    for hook_result in hook_results[:20]:
        prompt = get_prompt_to_estimate_context(hook_result, lines, request_param)

        tasks.append(_GLOBAL_THREAD_POOL_EXECUTOR.submit(request_gpt_two_phase, prompt, EstimateContextResultModel,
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

            clip_result.start_index = first
            clip_result.end_index = last
            if first < 0 or last >= len(lines):
                continue

            # 过滤时长不满足要求的打个标
            validate_clip(request_param.clips, lines, clip_result)
            # # 过滤时长不满足要求的数据
            # if not validate_clip(request_param.clips, lines, clip_result):
            #     request_param.trace_logger.info(f'时间长度小于时长下限70%时过滤: {clip_result}')
            #     continue

            clip_results.append(clip_result)
        except Exception as e:
            request_param.trace_logger.exception(e)

    clip_results = _process_overlap(clip_results, request_param)
    # 满足时长条件的放在前面，并按评分倒序排
    clip_results.sort(key=lambda x: (x.duration_satisfy_type, -x.score))
    return clip_results, token_amount


def analyse_hooks(lines: list[ASRSentence], request_param: RequestParam) -> Tuple[list[EstimateHookResultModel], int]:
    """分析文本中能够吸引观众的句子"""

    hook_results: list[EstimateHookResultModel] = []
    token_amount = 0
    for i, parts in enumerate(iter_parts_in_token_limit(lines, token_limit=8144)):
        prompt = get_prompt_to_recognize_hook(parts, request_param)
        # 做一次异常重试
        try:
            hook_result_parts, token_count = request_gpt_one_phase(prompt, list[EstimateHookResultModel],
                                                                   request_param.trace_logger, request_param.gpt_model)
        except Exception as e:
            hook_result_parts, token_count = request_gpt_one_phase(prompt, list[EstimateHookResultModel],
                                                                   request_param.trace_logger, request_param.gpt_model)

        token_amount = token_amount + token_count

        # 有时候llm给出的sep超出了行数，需要特殊处理下
        for hook_result in hook_result_parts:
            # 去除空的数据
            if not hook_result.seq:
                continue

            hook_result.seq.sort()
            if hook_result.seq[-1] < len(lines) and hook_result.seq[0] >= 0:
                # 扩充上下文，时间长度过长，则过滤掉
                succ: bool = expand_index_within_time(hook_result, lines, request_param.clips)
                if not succ:
                    request_param.trace_logger.info(f"一阶段clip过长过滤: {hook_result}")
                    continue
                hook_results.append(hook_result)

    # 处理重叠
    hook_results.sort(key=lambda x: -(x.end_index - x.start_index))  # 按长度降序排
    no_overlap_hook_results = _process_overlap(hook_results, request_param)
    no_overlap_hook_results.sort(key=lambda x: -x.score)  # 按分数降序排
    return no_overlap_hook_results, token_amount


def _process_overlap(hook_results: list[EstimateResultModel], request_param: RequestParam = None) -> list[
    EstimateResultModel]:
    """
    去除重合度较高的内容。过滤掉重合度 >80%的。 重合的部分占两者的比例都大于这个值才过滤，
    """
    no_overlap_hook_results: list[EstimateResultModel] = []
    for hook_result in hook_results:
        has_overlap = False
        for no_overlap_hook in no_overlap_hook_results:
            # 计算重合的部分长度
            begin = max(hook_result.start_index, no_overlap_hook.start_index)
            end = min(hook_result.end_index, no_overlap_hook.end_index)
            overlap_len = end - begin
            # 计算比较内容的长度
            no_overlap_hook_len = no_overlap_hook.end_index - no_overlap_hook.start_index
            hook_result_len = hook_result.end_index - hook_result.start_index
            # 判断重合度
            if hook_result_len > 0 and overlap_len / hook_result_len > 0.85 and overlap_len / no_overlap_hook_len > 0.85:
                has_overlap = True
                if request_param:
                    request_param.trace_logger.info(f"重合度过滤: {hook_result}, {no_overlap_hook}")
                break

        if not has_overlap:
            no_overlap_hook_results.append(hook_result)
    return no_overlap_hook_results


def test(request_param: RequestParam, file_name) -> list[EstimateContextResultModel]:
    asr_file = 'D:\\video_smash_python_test-main\\tests\\mock_data\\asr\\' + file_name
    asr_lines: list[SSAEvent] = pysubs2.load(asr_file)
    clips, token_amount, hook_samples = clips_from_asr_event(asr_lines, request_param)
    return clips


def clips_from_asr_event(asr_lines: list[SSAEvent], request_param: RequestParam) -> Tuple[
    list[ClipSubtitleResult], int, list[EstimateHookResultModel]]:
    asr_sentences: list[ASRSentence] = list(
        ASRSentence(segment.start, segment.end, segment.text)
        for segment in asr_lines
    )

    # 一阶段
    hook_samples, token_amount_hooks = analyse_hooks(asr_sentences, request_param)
    # 二阶段
    context_results, token_amount_analyse = analyse_contexts(asr_sentences, hook_samples, request_param)

    clip_results: list[ClipSubtitleResult] = []
    for ctx in context_results:
        start_time = pysubs2.time.ms_to_str(asr_lines[ctx.seq[0]].start, True)
        end_time = pysubs2.time.ms_to_str(asr_lines[ctx.seq[-1]].end, True)
        clip = ClipSubtitleResult(title=ctx.title, viral_reason=ctx.reason, viral_score=ctx.score * 10,
                                  start_time=start_time, end_time=end_time,
                                  duration_satisfy_type=ctx.duration_satisfy_type)
        dup = False
        for clip1 in clip_results:
            sim = calculate_similarity(clip.title, clip1.title)
            if sim > 0.7:
                dup = True
                request_param.trace_logger.info(f"duplicate cip title: \n{clip.title}")
                request_param.trace_logger.info(f"duplicate cip title1: \n{clip1.title}")
                request_param.trace_logger.info(f"remove duplicate cip: \n{clip}")
        if dup is False:
            clip_results.append(clip)
        # clip_results.append(clip)

    request_param.trace_logger.info(
        f'一阶段token数: {token_amount_hooks}, 二阶段token数: {token_amount_analyse}, clips size: {len(clip_results)},'
        f' hooks size: {len(hook_samples)}')
    request_param.trace_logger.info(f"hook_samples: \n{hook_samples}")
    request_param.trace_logger.info(f"clips: \n{clip_results}")

    return clip_results, token_amount_hooks + token_amount_analyse, hook_samples


def calculate_similarity(str1, str2):
    return SequenceMatcher(None, str1, str2).ratio()
