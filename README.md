# VideoSmash 长视频节选工具
---

## 运行前依赖
- 准备基于`pyenv` + `poetry`的Python开发环境，详见[Python开发环境](./doc/PythonDevEnv.md)
  - 如果已配置并熟悉`pyenv`和`poetry`，可在工程目录下直接运行以下命令以配置环境并安装依赖
    ```
    python -m poetry install
    ```
  - 添加包依赖时，也应当使用poetry来管理，例如 python -m poetry add openai

## 开发
代码实现都在`videosmash`目录下
- `smasher.py`脚本是实现精彩片段节选的功能细节的脚本
- `templates`目录里包含了所有询问GPT的prompt的模板
  - `recognize_hook.jinja2`，用于从长文本中挑选出有趣的话题线头
  - `estimate_context.jinja2`，用于在话题线头的上下文里找出完整的话题片段

## 运行
- docker 方式运行
  - sudo docker-compose build
  - sudo docker-compose up -d
  - docker-compose start
  - docker-compose stop
  - docker-compose restart
  - docker-compose logs