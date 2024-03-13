import json
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
import time
from typing import Tuple

from pysubs2 import SSAFile, SSAEvent
from pysubs2.time import ms_to_str

from videosmash import smasher
from videosmash.logger import LOGGER, getLogger, get_content_and_delete_logger
from videosmash.smasher import ClipSubtitleResult, RequestParam, EstimateHookResultModel, _process_overlap

thread_pool = ThreadPoolExecutor(max_workers=20)

if __name__ == '__main__':
    # hook_results: list[EstimateHookResultModel] = []
    # hook_results.append(EstimateHookResultModel(start_index=10, end_index=20, seq=[], score=1, type='start'))
    # hook_results.append(EstimateHookResultModel(start_index=5, end_index=14, seq=[], score=1, type='start'))
    # hook_results.append(EstimateHookResultModel(start_index=1, end_index=12, seq=[], score=1, type='start'))
    # hook_results.sort(key=lambda x: -(x.end_index - x.start_index))  # 按分数降序排
    #
    # print(_process_overlap(hook_results))

    # print(smasher.count_string_tokens('15. 76000-77000. '))

    recognize_template = ""
    estimate_template = ""
    gpt_model = ''

    estimate_gpt_model = ''
    estimate_gpt_model = 'gpt-3.5-turbo-0125'
    gpt_model = 'gpt-3.5-turbo-0125'
    # estimate_gpt_model = 'gpt-4-0125-preview'
    # gpt_model = 'gpt-3.5-turbo-0125'

    # 一阶段使用更好的模型，找出更多的hook
    if not gpt_model:
        gpt_model = 'gpt-4-turbo-preview'

    # 记录开始时间
    start_time = time.time()

    trace_id = str(uuid.uuid4())
    trace_logger = getLogger(trace_id)
    request_param = RequestParam(recognize_prompt=recognize_template, estimate_prompt=estimate_template
                                 , gpt_model=gpt_model, estimate_gpt_model=estimate_gpt_model, language='',
                                 clips='30s-60s', trace_logger=trace_logger)

    LOGGER.info(f"request_param:{request_param}")

    smasher.test(request_param)
    trace_logger.handlers.clear()
    content = get_content_and_delete_logger(trace_id)

    # 记录结束时间
    end_time = time.time()
    print(f"处理时长{int(end_time - start_time)}s")
    # print(content)
