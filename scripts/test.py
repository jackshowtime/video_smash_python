import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from time import sleep
from typing import Tuple

from pysubs2 import SSAFile, SSAEvent
from pysubs2.time import ms_to_str

from videosmash import smasher
from videosmash.smasher import ClipSubtitleResult, RequestParam

thread_pool = ThreadPoolExecutor(max_workers=20)

if __name__ == '__main__':
    # subtitles = '''
    #     1
    #     00:00:00,123 --> 00:00:03,123
    #     啊 你們好呀
    #
    #     2
    #     00:00:03,123 --> 00:00:08,123
    #     脫口秀演員的時尚門檻有多低
    # '''
    # asr_lines: list[SSAEvent] = SSAFile.from_string(subtitles)
    # print(ms_to_str(asr_lines[0].start, True))
    # print(asr_lines[0])
    recognize_template = ""
    estimate_template = ""
    gpt_model = ''
    gpt_model = 'gpt-4-1106-preview'


    request_param = RequestParam(recognize_prompt=recognize_template, estimate_prompt=estimate_template
                                 , gpt_model=gpt_model, language='', clips='')

    print(smasher.test(request_param))


