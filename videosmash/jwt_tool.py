import uuid

import jwt

from videosmash.logger import LOGGER

# 设置headers，即加密算法的配置
headers = {
    "alg": "HS256",
    "typ": "JWT"
}

_SALT = "#$%@&Dsf4BF#@"

_admin_set = {"yusheng.lv@163.com", "aaaaaa"}


def is_admin(token: str) -> bool:
    email = decode_email(token)
    return email in _admin_set

# 生成 jwt token
def gen_token(email: str) -> str:
    payload = {
        "email": email
    }
    return jwt.encode(payload=payload, key=_SALT, algorithm='HS256', headers=headers)


# 返回空时表示解析不出来，有问题
def decode_email(token: str) -> str:
    try:
        payload = jwt.decode(token, _SALT, algorithms='HS256', options={"verify_signature": False})
        return payload["email"]
    except Exception as e:
        LOGGER.error("jwt decode error: {0}".format(e))
    return ""


if __name__ == '__main__':
    # token = gen_token("yusheng.lv@163.com")
    # print(token)
    email = decode_email('eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJlbWFpbCI6InpoYW5ncnVveGlAemFwY2xpcC5jb20ifQ.dcjAvsTT5Oy3UrpZA-aAQaBEc0XV6dXF9E3sD-NiCIg')
    print(email)

    print(str(uuid.uuid4()))
