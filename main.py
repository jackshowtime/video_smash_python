from flask import request
from flask import Flask

from videosmash import smasher
from videosmash.smasher import RequestParam

app = Flask(__name__)


@app.route('/api/clip', methods=['POST'])
def clip():
    result = {'code': 200, 'msg': 'success'}
    param_json = request.json
    language = param_json.get("language")
    clips = param_json.get("clips")

    # 测试用的提示词
    recognize_template = param_json.get("recognize_prompt")
    estimate_template = param_json.get("estimate_prompt")
    gpt_model = param_json.get("gpt_model")

    request_param = RequestParam(recognize_prompt=recognize_template, estimate_prompt=estimate_template
                                 , gpt_model=gpt_model, language=language, clips=clips)

    clip_list, result['token_amount'], hook_samples = smasher.clips(param_json.get("subtitle"), request_param)

    result['hooks'] = ''

    result['data'] = []
    for clip in clip_list:
        result['data'].append(clip.__dict__)

    return result


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8080)
