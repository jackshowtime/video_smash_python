import json
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from time import sleep
from typing import Tuple

from pysubs2 import SSAFile, SSAEvent
from pysubs2.time import ms_to_str

from videosmash import smasher
from videosmash.logger import LOGGER, getLogger, get_content_and_delete_logger
from videosmash.smasher import ClipSubtitleResult, RequestParam

thread_pool = ThreadPoolExecutor(max_workers=20)

if __name__ == '__main__':

    # print(smasher.count_string_tokens('15. 76000-77000. '))

    recognize_template = ""
    estimate_template = ""
    gpt_model = ''

    estimate_gpt_model = ''
    gpt_model = ''
    # estimate_gpt_model = 'gpt-4-0125-preview'
    # gpt_model = 'gpt-3.5-turbo-0125'

    trace_id = str(uuid.uuid4())
    trace_logger = getLogger(trace_id)
    request_param = RequestParam(recognize_prompt=recognize_template, estimate_prompt=estimate_template
                                 , gpt_model=gpt_model, estimate_gpt_model=estimate_gpt_model, language='', clips='auto',
                                 context_size=512, trace_logger=trace_logger)

    LOGGER.info("request_param:{0}".format(request_param))

    smasher.test(request_param)
    trace_logger.handlers.clear()
    content = get_content_and_delete_logger(trace_id)

    # print(content)

