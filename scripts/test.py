import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from time import sleep
from typing import Tuple

from pysubs2 import SSAFile, SSAEvent
from pysubs2.time import ms_to_str

from videosmash import smasher
from videosmash.clients import gpt_client
from videosmash.logger import LOGGER
from videosmash.smasher import ClipSubtitleResult, RequestParam

thread_pool = ThreadPoolExecutor(max_workers=20)

if __name__ == '__main__':

    recognize_template = ""
    estimate_template = ""
    gpt_model = ''
    estimate_gpt_model = ''
    gpt_model = ''


    request_param = RequestParam(recognize_prompt=recognize_template, estimate_prompt=estimate_template
                                 , gpt_model=gpt_model, estimate_gpt_model= estimate_gpt_model, language='', clips='')

    LOGGER.info("request_param:{0}".format(request_param))

    print(smasher.test(request_param))


