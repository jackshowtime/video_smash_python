import time

import openai
from flask import request
from flask import Flask
import json
import uuid

from pysubs2 import SSAEvent, SSAFile

from videosmash import smasher
from videosmash.lemonsqueezy import parse_event, convert_id_to_str_in_json, \
    convert_at_to_datetime_in_json, dispatch_event
from videosmash.logger import LOGGER, get_content_and_delete_logger, getLogger
from videosmash.orm import UserHistory, db, get_user_info, check_user_valid, active_user, License
from videosmash.smasher import RequestParam, get_request_content_tokens

app = Flask(__name__)


@app.route('/status')
def status():
    """
    健康检查使用
    """
    return {'code': 200, 'msg': 'success'}


@app.route('/api/active', methods=['POST'])
def active():
    """
     激活码激活, 要注意， device_id如果被Free token激活过，则不允许再激活， 同时用户使用的时候也要判断
    """
    token = request.headers.get("token")
    device_id = request.headers.get("device_id")
    active_status = active_user(token, device_id)
    if active_status:
        return {'code': 403, 'msg': active_status}
    return {'code': 200, 'msg': 'success', 'msg': 'Activation successful'}


@app.route('/api/user_info', methods=['POST'])
def user_info():
    """
     获取用户的信息：包括用户邮箱、套餐限制、已使用的量等
    """
    token = request.headers.get("token")
    user_info: License = get_user_info(token)
    if not user_info:
        return {'code': 403, 'msg': 'license key does not exist'}

    expires_at = None
    if user_info.expires_at:
        expires_at = int(user_info.expires_at.timestamp() * 1000)
    info = {
        'user_email': user_info.user_email,
        'limit_type': user_info.limit_type,
        'limit_value': user_info.limit_value,
        'used_time_within_period': user_info.used_time_within_period,
        'usable_time_within_period': user_info.usable_time_within_period,
        'expires_at': expires_at,
        'product_type': user_info.product_type,
        'disabled': user_info.disabled

    }
    return {'code': 200, 'msg': 'success', 'email': user_info.user_email, 'info': info}


@app.route('/api/clip_verify', methods=['POST'])
def clip_with_token():
    """
    带token的clip接口，用户不存在，或者配额使用完，提示相应的内容
    """
    token = request.headers.get("token")
    device_id = request.headers.get("device_id")
    app_version = request.headers.get("app_version")

    valid_result = check_user_valid(token, device_id)
    if valid_result:
        return {'code': 403, 'msg': valid_result}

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

    # is_debug_model = recognize_template or estimate_template or gpt_model or estimate_gpt_model
    is_debug_model = True

    trace_id = str(uuid.uuid4()).replace('-', '')
    trace_logger = getLogger(trace_id)
    request_param = RequestParam(recognize_prompt=recognize_template, estimate_prompt=estimate_template
                                 , gpt_model=gpt_model, estimate_gpt_model=estimate_gpt_model, language=language,
                                 clips=clips, trace_logger=trace_logger)
    trace_logger.info(f"request_param: {request_param}")
    # 记录用户使用情况
    user_history: UserHistory = UserHistory(code=token, content=subtitle, url=url, trace_id=trace_id)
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

        if is_debug_model:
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

    # 只要有一个参数传进来，即算进入debug模式
    if is_debug_model:
        result['log'] = log_content

    return result


# https://docs.lemonsqueezy.com/help/webhooks#webhook-requests
@app.post('/api/webhooks/lemonsqueezy')
def lemonsqueezy_webhooks_debug():
    """
    webhook的测试地址及实现
    """
    # Always record webhooks body for debugging.
    body: dict = request.get_json() or {}
    LOGGER.info(f'/api/debug/webhooks/lemonsqueezy, body={json.dumps(body)}')

    LOGGER.info(f'/api/debug/webhooks/lemonsqueezy, X-Event-Name={request.headers.get("X-Event-Name")}, X-Signature={request.headers.get("X-Signature")}')

    data = request.get_data()  # raw body.
    # check_signing_secret(request.headers, data)

    event = parse_event(request.headers)
    convert_id_to_str_in_json(body)
    convert_at_to_datetime_in_json(body)
    dispatch_event(event, body)

    LOGGER.info("执行成功")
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
