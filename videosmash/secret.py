import os
import json5
from pydantic import BaseModel


class _GPTSecretModel(BaseModel):
    """OpenAI的密钥配置"""
    base_url: str = "https://api.openai.com/v1"
    api_key: str


class _AzureGPTSecretModel(BaseModel):
    """OpenAI的密钥配置"""
    azure_endpoint: str
    api_version: str
    api_key: str


class _SecretModel(BaseModel):
    gpt: _GPTSecretModel | None = None
    azure_gpt: _AzureGPTSecretModel | None = None
    ffmpeg: str = "ffmpeg"
    """FFMPEG 路径，查看：http://ffmpeg.org/，windows下建议通过choco安装 """


def _load_secret_model() -> _SecretModel:
    secret_json_str = '''
        {
        "gpt": {
            "api_key": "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",
            "base_url": "https://chatgpt.upupbox.com/api/openai/v1"
            }
        }
    '''
    secrets = json5.loads(secret_json_str)
    return _SecretModel.model_validate(secrets)

# TODO 这里的secret.json文件路径后续需要根据最终部署方案进行调整
# def _load_secret_model() -> _SecretModel:
#     secret_path = 'D:\\video_smash_python_test-main\\secret.json'
#     if os.path.exists(secret_path):  # NOTE 这里加这个判断的目的在于，不在import ai_service时报错，以便编写测试代码
#         with open(secret_path, "r") as f:
#             secrets = json5.load(f)
#             return _SecretModel.model_validate(secrets)
#     raise FileNotFoundError(secret_path)


SECRET_MODEL = _load_secret_model()
