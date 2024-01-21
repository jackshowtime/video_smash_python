# VideoSmash 长视频节选工具
---

## 介绍
- 目前版本功能为：输入 bilibili视频链接 或 本地视频路径，从中剪出精彩的视频片段

## 运行前依赖
- 将`secret.json`放置到此工程根目录下，详见[secret.json说明](./doc/Secret.md)

- 更新显卡驱动（显卡建议2080以上，显存8G以上）

- 安装ffmpeg（可在命令行可执行ffmpeg命令，用于处理视音频）
  - 注意：需要6.0以上版本（ubuntu默认装的可能是4.x版本）
  - windows平台推荐先安装[choco包管理工具](https://chocolatey.org/install)，然后运行
    ```
    choco install ffmpeg
    ```

- 准备基于`pyenv` + `poetry`的Python开发环境，详见[Python开发环境](./doc/PythonDevEnv.md)
  - 如果已配置并熟悉`pyenv`和`poetry`，可在工程目录下直接运行以下命令以配置环境并安装依赖
    ```
    python -m poetry install
    ```

- 运行单元测试
  - 所有单元测试均可通过，则说明环境配置正确，可以开始试用或者开发了。
    ```
    python -m poetry run pytest -s -vv -k tests
    ```

## 功能尝试
- 推荐打开`notebooks/try_smash.ipynb`体验：
  - 准备：选择合适的jupyter kernel![alt text](./doc/images/select_jupyter_kernel.gif)
  - 步骤一：输入![alt text](./doc/images/try_smash_input.gif "视频节选输入")
  - 步骤二：等待...
  - 步骤三：查看结果![alt text](./doc/images/try_smash_result.gif "视频节选结果")


## 开发
代码实现都在`videosmash`目录下
- `smasher.py`脚本是实现精彩片段节选的功能细节的脚本
- `templates`目录里包含了所有询问GPT的prompt的模板
  - `recognize_hook.jinja2`，用于从长文本中挑选出有趣的话题线头
  - `estimate_context.jinja2`，用于在话题线头的上下文里找出完整的话题片段

## TODO
- LLM Prompt调优以节选出质量更好的片段
- 视频裁剪的前后预留时间（视频首尾需要有切入谈话内容的准备时间和离开谈话的消化时间）
- 视频区域裁剪（横版视频中截取说话人所在的竖屏区域）
- 其他如字幕、Emoji、给缺少合适hook的优质内容生成hook等等。。。
