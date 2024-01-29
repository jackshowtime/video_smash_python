import os
import asyncio
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Iterable, Literal, Any, Coroutine, Tuple, Optional
from typing_extensions import Self
from jinja2 import Environment, FileSystemLoader, Template
from pydantic import BaseModel
from videosmash.clients.gpt_client import count_string_tokens, request_gpt_validated
from videosmash.asr.asr_common import ASRSentence
from videosmash.logger import LOGGER
from videosmash.run_cmd import async_run_cmd
import pysubs2
from pysubs2 import SSAEvent, SSAFile


SMASH_TPL_ENV = Environment(loader=FileSystemLoader(os.path.join(os.path.dirname(__file__), "templates")))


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
    language: Optional[str]   # 语言
    clips: Optional[str]     # 切片方式


class EstimateHookSampleModel(EstimateHookResultModel):
    lines: list[ASRSentence]

    @classmethod
    def from_result(cls, result: EstimateHookResultModel, lines: list[ASRSentence]) -> Self:
        return cls(
            seq=result.seq,
            score=result.score,
            type=result.type,
            reason=result.reason,
            lines=list(lines[i] for i in result.seq)
        )


def get_prompt_to_recognize_hook(samples: list[EstimateHookSampleModel], parts: list[tuple[int, ASRSentence]],
                                 request_param: RequestParam) -> str:
    template = SMASH_TPL_ENV.get_template("recognize_hook.jinja2")
    if request_param.recognize_prompt:
        template = SMASH_TPL_ENV.from_string(request_param.recognize_prompt)
    return template.render(samples=samples, parts=parts)


class EstimateContextResultModel(BaseModel):
    seq: list[int]
    score: float
    reason: str
    title: str


class ShortVideoResult(BaseModel):
    ctx_result: EstimateContextResultModel
    lines: list[ASRSentence]
    short_video_file_path: str
    short_video_cmd_ret: int | None


def _extract_context_of_hook_result(
        hook_result: EstimateHookResultModel,
        lines: list[ASRSentence],
        token_limit: int = 2048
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
        token_limit: int = 2048,
) -> str:
    hook_lines = list(lines[i] for i in hook_result.seq)
    context_lines = _extract_context_of_hook_result(hook_result=hook_result, lines=lines, token_limit=token_limit)
    template = SMASH_TPL_ENV.get_template("estimate_context.jinja2")
    if request_param.estimate_prompt:
        template = SMASH_TPL_ENV.from_string(request_param.estimate_prompt)
    return template.render(hook_lines=hook_lines, context_lines=context_lines)


def read_video_length(filename: str) -> int:
    """返回毫秒"""
    result = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                             "format=duration", "-of",
                             "default=noprint_wrappers=1:nokey=1", filename],
                            stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT)
    return int(float(result.stdout) * 1000)  # 虽然命令返回的是秒，但这里为了跟ASR统一，还是改成整数毫秒


def iter_video_clips(
        seq: list[int],
        lines: list[ASRSentence],
        prepare_time: float = 1,  # 首句开始前的等待时间
        tail_time: float = 1,  # 尾句结束后的等待时间
        safe_gap: float = 0.3,  # 首尾句截断的安全时间（即首句的上一句话要在视频开始的300ms之前，尾句的下一句话要在视频结束的300ms之后）
) -> Iterable[tuple[float, float]]:
    last_index = seq[0]
    last_end = 0 if last_index == 0 else lines[last_index - 1].end_time
    clip_start = max(lines[last_index].start_time - prepare_time, last_end + safe_gap)

    for index in seq[1:]:
        if index - last_index == 1:
            last_index = index
            continue
        else:
            end_time = max(
                lines[last_index].end_time,
                min(
                    lines[last_index].end_time + tail_time,
                    lines[last_index + 1].start_time - safe_gap
                )
            )
            yield clip_start, end_time
            last_end = end_time
            last_index = index
            clip_start = min(
                lines[last_index].start_time,
                max(
                    lines[last_index].start_time - prepare_time,
                    last_end + safe_gap
                )
            )

    if last_index + 1 == len(lines) - 1:
        last_end_gaped = lines[last_index + 1].start_time - safe_gap
    else:
        last_end_gaped = lines[-1].end_time + tail_time  # 这里其实应该是视频全长减去safe_gap，不过暂且相信ffmpeg会处理好这件事情，我们这里只给出我们希望的最长留白即可

    yield clip_start, max(
        lines[last_index].end_time,
        min(
            lines[last_index].end_time + tail_time,
            last_end_gaped
        )
    )


def make_short_video_cmd(long_video_path: str, output_path: str, clips: list[tuple[float, float]]) -> str:
    """
    命令行参考的是这份答案实现的：https://superuser.com/questions/1229945/ffmpeg-split-video-and-merge-back
    另外mp4的音频编码vscode里不能直接播放，为了便于开发测试，这里加了一层转mp3格式
    """
    cmd_template = Template("""
ffmpeg -y -i "{{long_video_path}}" -filter_complex "\
{% for s, e in clips -%}
[0:v]trim={{s}}:{{e}},setpts=PTS-STARTPTS[v{{loop.index}}]; \
[0:a]atrim={{s}}:{{e}},asetpts=PTS-STARTPTS[a{{loop.index}}]; \
{% endfor -%}
{% for s, e in clips %}[v{{loop.index}}][a{{loop.index}}]{%- endfor -%}
concat=n={{clips|length}}:v=1:a=1[outv][outa]" \
-map "[outv]" -map "[outa]" -c:a mp3 "{{output_path}}"
""".strip()
                            )
    return cmd_template.render(
        long_video_path=long_video_path,
        output_path=output_path,
        clips=clips
    )


async def make_short_videos_from_context_results(
        long_video_path: str,
        lines: list[ASRSentence],
        ctx_results: list[EstimateContextResultModel],
        output_dir: str
) -> list[ShortVideoResult]:
    os.makedirs(output_dir, exist_ok=True)
    video_name_ext = os.path.basename(long_video_path)
    video_name, ext = os.path.splitext(video_name_ext)
    short_video_results: list[ShortVideoResult] = []
    cmd_tasks: list[Coroutine[Any, Any, int | None]] = []

    for ctx_result in ctx_results:
        output_file_name = f"{video_name}.{'_'.join(map(str, ctx_result.seq))}{ext}"
        output_path = os.path.join(output_dir, output_file_name)
        clips = list(iter_video_clips(ctx_result.seq, lines))
        cmd = make_short_video_cmd(long_video_path, output_path, clips)
        cmd_tasks.append(async_run_cmd(cmd))
        short_video_results.append(ShortVideoResult(
            ctx_result=ctx_result,
            lines=list(lines[i] for i in ctx_result.seq),
            short_video_file_path=output_path,
            short_video_cmd_ret=None,
        ))

    proc_results = await asyncio.gather(*cmd_tasks)
    for sr, pr in zip(short_video_results, proc_results):
        sr.short_video_cmd_ret = pr

    return short_video_results


_GLOBAL_THREAD_POOL_EXECUTOR = ThreadPoolExecutor(max_workers=50)


def analyse_contexts(
        lines: list[ASRSentence],
        hook_results: list[EstimateHookResultModel],
        request_param: RequestParam
) -> Tuple[list[EstimateContextResultModel], int]:
    """将话题切入点附近的句子捞出来问下GPT哪些内容是相关的（起承转合的关系判断）"""
    tasks = []
    for hook_result in hook_results[:5]:
        LOGGER.info("=" * 100)
        prompt = get_prompt_to_estimate_context(hook_result, lines, request_param)
        LOGGER.info("prompt length:{0}".format(count_string_tokens(prompt)))
        LOGGER.info("prompt content:{0}".format(prompt))

        tasks.append(_GLOBAL_THREAD_POOL_EXECUTOR.submit(request_gpt_validated, prompt, EstimateContextResultModel,
                                                         request_param.estimate_gpt_model))

    ctx_task_results: list[EstimateContextResultModel] = []
    token_mount = 0
    for future in as_completed(tasks):
        ctx_result, token_count = future.result()
        token_mount = token_mount + token_count
        ctx_task_results.append(ctx_result)

    ctx_task_results.sort(key=lambda x: -x.score)
    return ctx_task_results, token_mount


def analyse_hooks(lines: list[ASRSentence], request_param: RequestParam) -> Tuple[list[EstimateHookResultModel], int]:
    """分析文本中能够吸引观众的句子"""
    hook_results: list[EstimateHookResultModel] = []
    token_amount = 0;
    for i, parts in enumerate(iter_parts_in_token_limit(lines, token_limit=3072)):
        LOGGER.info("=" * 100)

        hook_samples: list[EstimateHookSampleModel] = []  # 还是先置空好了，以后用过往存盘下来的优质案例，这里加速并行收益更大
        prompt = get_prompt_to_recognize_hook(hook_samples, parts, request_param)
        LOGGER.info("analyse_hooks prompt length:{0}".format(count_string_tokens(prompt)))
        LOGGER.info("analyse_hooks rompt content:{0}".format(prompt))

        hook_task_result, token_count = request_gpt_validated(prompt, list[EstimateHookResultModel],
                                                              request_param.gpt_model)
        token_amount = token_amount + token_count
        hook_results.extend(hook_task_result)

    hook_results.sort(key=lambda x: -x.score)  # 按分数降序排
    return hook_results, token_amount


def test(request_param: RequestParam) -> list[EstimateContextResultModel]:
    asr_file = 'D:\\video_smash_python_test-main\\tests\\mock_data\\asr\\test.wav.srt'
    asr_lines: list[SSAEvent] = pysubs2.load(asr_file)
    clip_results, token_amount, hook_samples = clips_from_asr_event(asr_lines, request_param)
    LOGGER.info("***********************************")
    print(clip_results, ",token_mount:", token_amount)
    return clip_results


def clips(subtitles: str, request_param: RequestParam) -> Tuple[list[ClipSubtitleResult], int, list[EstimateHookResultModel]]:
    asr_lines: list[SSAEvent] = SSAFile.from_string(subtitles)
    clips, token_amount, hook_samples = clips_from_asr_event(asr_lines, request_param)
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
