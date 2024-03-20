import time

import openai
from flask import request
from flask import Flask
import json
import uuid

from pysubs2 import SSAEvent, SSAFile

from videosmash import smasher
from videosmash.lemonsqueezy import check_signing_secret, parse_event, convert_id_to_str_in_json, \
    convert_at_to_datetime_in_json, dispatch_event
from videosmash.logger import LOGGER, get_content_and_delete_logger, getLogger
from videosmash.orm import UserHistory, db, get_user_info, check_user_valid
from videosmash.smasher import RequestParam, get_request_content_tokens

app = Flask(__name__)


@app.route('/status')
def status():
    """
    健康检查使用
    """
    return {'code': 200, 'msg': 'success'}


@app.route('/api/user_info', methods=['POST'])
def user_info():
    """
     获取用户的信息：包括用户邮箱、套餐限制、已使用的量等
    """
    token = request.headers.get("token")
    user_info = get_user_info(token)
    if not user_info:
        return {'code': 403, 'msg': 'user forbidden'}

    expire_time = None
    if user_info.expire_time:
        expire_time = int(user_info.expire_time.timestamp() * 1000)
    info = {
        'year_limit': user_info.year_limit,
        'year_used_token_count': user_info.year_used_token_count,
        'month_limit': user_info.month_limit,
        'month_used_token_count': user_info.month_used_token_count,
        'expire_time': expire_time

    }
    return {'code': 200, 'msg': 'success', 'email': user_info.email, 'info': info}


@app.route('/api/clip_verify', methods=['POST'])
def clip_with_token():
    """
    带token的clip接口，用户不存在，或者配额使用完，提示相应的内容
    """
    token = request.headers.get("token")
    valid_result = check_user_valid(token)
    if valid_result:
        return {'code': 403, 'msg': valid_result}

    return clip(token)


def clip(token: str):
    """
    clip接口
    """
    result = {'code': 200, 'msg': 'success'}
    param_json = request.json
    language = param_json.get("language")
    clips = param_json.get("clips")
    subtitle = param_json.get("subtitle")
    url = param_json.get("url")
    if not url:
        url = ""

    # 测试用的提示词
    recognize_template = param_json.get("recognize_prompt")
    estimate_template = param_json.get("estimate_prompt")
    gpt_model = param_json.get("gpt_model")
    estimate_gpt_model = param_json.get("estimate_gpt_model")

    trace_id = str(uuid.uuid4()).replace('-', '')
    trace_logger = getLogger(trace_id)
    request_param = RequestParam(recognize_prompt=recognize_template, estimate_prompt=estimate_template
                                 , gpt_model=gpt_model, estimate_gpt_model=estimate_gpt_model, language=language,
                                 clips=clips, trace_logger=trace_logger)
    trace_logger.info(f"request_param: {request_param}")
    # 记录用户使用情况
    user_history: UserHistory = UserHistory(code=token, content=subtitle, url=url)
    # 记录开始时间
    start_time = time.time()
    try:
        asr_lines: list[SSAEvent] = SSAFile.from_string(subtitle)

        # 用户输入的字幕token数记录与长度校验，避免一次传入太多内容，消耗过多token
        request_token_count = get_request_content_tokens(asr_lines)
        user_history.request_token_count = request_token_count
        # 5w token输入，时长在半小时左右
        if request_token_count > 50000:
            return {'code': 403, 'msg': 'token count limit within 50000.'}

        # 时长记录，用于计算时长和token数的对应关系
        duration = (asr_lines[-1].end - asr_lines[0].start) // 1000
        user_history.duration = duration

        clip_list, token_amount, hook_samples = smasher.clips_from_asr_event(asr_lines, request_param)
        result['token_amount'] = token_amount
        # 消耗的token数
        user_history.token_count = token_amount

        result['hook'] = []
        for hook in hook_samples:
            result['hook'].append(hook.__dict__)
        result['hooks'] = json.dumps(result['hook'])

        result['data'] = []
        for clip in clip_list:
            result['data'].append(clip.__dict__)

        user_history.response = json.dumps(result['data'])

    except openai.BadRequestError as e:
        result['code'] = e.status_code
        result['msg'] = e.message
    except Exception as ee:
        result['code'] = 500
        result['msg'] = 'system exception'
        LOGGER.exception(ee)

    # 记录结束时间
    end_time = time.time()
    user_history.response_time = int(end_time - start_time)

    user_history.save()

    # 销毁日志处理器
    trace_logger.handlers.clear()
    log_content = get_content_and_delete_logger(trace_id)

    result['log'] = log_content
    return result


# https://docs.lemonsqueezy.com/help/webhooks#webhook-requests
@app.post('/api/debug/webhooks/lemonsqueezy')
def lemonsqueezy_webhooks_debug():
    """
    webhook的测试地址及实现
    """
    # Always record webhooks body for debugging.
    body: dict = request.get_json() or {}
    LOGGER.info(f'/api/debug/webhooks/lemonsqueezy, body={json.dumps(body)}')

    LOGGER.info(f'/api/debug/webhooks/lemonsqueezy, X-Event-Name={request.headers.get("X-Event-Name")}, X-Signature={request.headers.get("X-Signature")}')

    data = request.get_data()  # raw body.
    check_signing_secret(request.headers, data)

    event = parse_event(request.headers)
    convert_id_to_str_in_json(body)
    convert_at_to_datetime_in_json(body)
    dispatch_event(event, body)

    LOGGER.info("执行成功")
    return {}  # 200.


@app.post('/api/webhooks/lemonsqueezy')
def lemonsqueezy_webhooks():
    """
    webhook的测试地址及实现
    """
    body: dict = request.get_json() or {}
    LOGGER.info(f'/api/webhooks/lemonsqueezy, body={json.dumps(body)}')

    # data = request.get_data()  # raw body.
    # check_signing_secret(request.headers, data)
    #
    # event = parse_event(request.headers)
    # convert_id_to_str_in_json(body)
    # convert_at_to_datetime_in_json(body)
    # dispatch_event(event, body)

    return {}  # 200.
#
# # This hook ensures that a connection is opened to handle any queries
# # generated by the request.
# @app.before_request
# def _db_connect():
#     db.connect()


# This hook ensures that the connection is closed when we've finished
# processing the request.
@app.teardown_request
def _db_close(exc):
    if not db.is_closed():
        db.close()


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8080)
