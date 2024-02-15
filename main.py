import openai
from flask import request
from flask import Flask
import json
import uuid

from videosmash import smasher, jwt_tool
from videosmash.logger import LOGGER, get_content_and_delete_logger, getLogger
from videosmash.orm import UserHistory
from videosmash.smasher import RequestParam

app = Flask(__name__)


@app.route('/status')
def status():
    """
    健康检查使用
    """
    return {'code': 200, 'msg': 'success'}


@app.route('/api/gen_token', methods=['POST'])
def gen_token():
    """
    用于管理员生成token，分发给其他人试用
    """
    jwt_token = request.headers.get("token")
    is_admin = jwt_tool.is_admin(jwt_token)
    if not is_admin:
        return {'code': 403, 'msg': 'user forbidden'}

    email = request.json.get('email')
    token = ''
    if email:
        token = jwt_tool.gen_token(email)

    return {'code': 200, 'msg': 'success', 'token': token}


@app.route('/api/user_info', methods=['POST'])
def user_info():
    """
     获取用户的邮箱地址
    """
    jwt_token = request.headers.get("token")
    email = jwt_tool.decode_email(jwt_token)
    if not email:
        return {'code': 403, 'msg': 'user forbidden'}

    return {'code': 200, 'msg': 'success', 'email': email}


@app.route('/api/clip_verify', methods=['POST'])
def clip_with_jwt_token():
    """
    带token的clip接口，权限不足时返回403
    """
    jwt_token = request.headers.get("token")
    email = jwt_tool.decode_email(jwt_token)
    if not email:
        return {'code': 403, 'msg': 'user forbidden'}
    return clip(jwt_token)


def clip(token: str):
    """
    clip接口，未来会去掉，只保留带校验的接口
    """
    result = {'code': 200, 'msg': 'success'}
    param_json = request.json
    language = param_json.get("language")
    clips = param_json.get("clips")
    subtitle = param_json.get("subtitle")

    # 测试用的提示词
    recognize_template = param_json.get("recognize_prompt")
    estimate_template = param_json.get("estimate_prompt")
    gpt_model = param_json.get("gpt_model")
    estimate_gpt_model = param_json.get("estimate_gpt_model")
    context_size = param_json.get("context_size")

    trace_id = str(uuid.uuid4()).replace('-', '')
    trace_logger = getLogger(trace_id)
    request_param = RequestParam(recognize_prompt=recognize_template, estimate_prompt=estimate_template
                                 , gpt_model=gpt_model, estimate_gpt_model=estimate_gpt_model, language=language,
                                 clips=clips, context_size=context_size, trace_logger=trace_logger)
    # 记录用户使用情况
    user_history: UserHistory = UserHistory(code=token, content=subtitle)
    trace_logger.info("request_param: {0}".format(request_param))
    try:
        clip_list, token_amount, hook_samples = smasher.clips(subtitle, request_param)
        result['token_amount'] = token_amount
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

    user_history.save()
    trace_logger.handlers.clear()
    log_content = get_content_and_delete_logger(trace_id)
    result['log'] = log_content
    return result


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8080)
