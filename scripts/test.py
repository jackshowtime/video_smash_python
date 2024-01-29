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
    aa = '''
    '注意：以下是演示回答，并非最终版本。\n\n```json\n{\n    "seq": [30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41],\n    "score": 0.8,\n    "reason": "这个片段从主角面临的脱发问题出发，结合了时尚与外 貌的话题，逐渐引出了关于整容的讨论，具有一定的趣味性和信息量。",\n    "title": "时尚与外貌：脱发与整容的关系"\n}\n```\n\n解释：这个片段以脱发问题作为开端，通过讨论男性在外貌与整容方面的观念和行为，带出了时尚和整容的关系。这个话题对读者来说可能是有吸引力的，因为它探讨了外貌对于男性自信的影响，同时涉及了整容与时尚的关联，并以一种幽默的方式讲述了直男对于整容 的态度。整个片段具有趣味性和较高的信息量，以及结论性的内容，能吸引读者的关注。'
    '''

    print(gpt_client.md_to_text(aa))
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
    estimate_gpt_model = 'gpt-4-1106-preview'
    gpt_model = ''


    request_param = RequestParam(recognize_prompt=recognize_template, estimate_prompt=estimate_template
                                 , gpt_model=gpt_model, estimate_gpt_model= estimate_gpt_model, language='', clips='')

    LOGGER.info("request_param:{0}".format(request_param))

    print(smasher.test(request_param))


