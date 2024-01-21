from flask import request, jsonify
from flask import Flask
import smasher

app = Flask(__name__)


@app.route('/api/clip', methods=['POST'])
def clip():
    result = {'code': 200, 'msg': 'success'}
    param_json = request.json
    language = param_json.get("language")
    clips = param_json.get("clips")

    recognize_template = param_json.get("recognize_template")
    estimate_template = param_json.get("estimate_template")


    clip_list, result['token_mount'] = smasher.clips(param_json.get("subtitle"))

    result['data'] = []
    for clip in clip_list:
        result['data'].append(clip.__dict__)

    return result


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=6000)
