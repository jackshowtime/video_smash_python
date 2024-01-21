# Python开发环境配置
---

## 背景
目前Python的生态极大丰富，这在极大方便我们开发实现功能的同时，也带来了一些环境配置上的挑战：
- 当前主流使用的Python版本就有不少，`3.8`,`3.9`,`3.10`,`3.11`,`3.12`都能见到。如果从Python官网下载安装使用各种版本会极其不方便。
- 各种Package的版本多样、依赖的Python版本也多种多样，系统平台要求各异，硬件要求各异（如torch）。难以用pip和requirements.txt来描述这些依赖内容。
- `conda`是一个不错的Python虚拟环境和依赖包的整体解决方案，但也有一些小问题：
    - `conda`环境是全局的，需要自行管理好各环境与工程之间的关系，若偷懒复用了其他conda环境，容易导致工程的包依赖错乱或迷失；若不复用，则年长月久下来会积累大量细碎的conda环境难以管理。
    - `conda`的`environment.yml`配置文件的描述内容也比较简单，无法指出一些必要的复杂依赖关系

目前了解到的比较严谨的Python开发环境配置方案是：
- 使用`pyenv`管理多个版本的Python
- 使用`poetry`管理工程的依赖包


## 使用pyenv管理python版本
`pyenv`是一个Python多版本管理工具，类似于Node生态下的`nvm`

- 卸载已安装的Python版本
    - 通过Python官网下载安装的Python可能会与`pyenv`有冲突，建议先卸载掉它们
    ![uninstall_origin_python](./images/uninstall_origin_python.png)
- 安装`pyenv`，以下简单列举win下的安装步骤，具体可参考[pyenv](https://github.com/pyenv/pyenv)或[pyenv-win](https://github.com/pyenv-win/pyenv-win)。
    1. 使用 **管理员权限** 打开PowerShell
    2. 在PowerShell中运行如下命令：
        ```PowerShell
        Set-ExecutionPolicy RemoteSigned

        Invoke-WebRequest -UseBasicParsing -Uri "https://raw.githubusercontent.com/pyenv-win/pyenv-win/master/pyenv-win/install-pyenv-win.ps1" -OutFile "./install-pyenv-win.ps1"; &"./install-pyenv-win.ps1"
        ```
    3. 需要重新打开可能会用到`pyenv`的PowerShell或者cmd终端。
- 通过`pyenv`安装特定版本的Python
    1. 列举可安装的Python版本
        ```powershell
        pyenv install 3.11 -l | findstr 3.11
        ```
        部分样例输出如下：
        ```
        3.11.5-win32
        3.11.5-arm
        3.11.5
        3.11.6-arm
        3.11.6-win32
        3.11.6
        ```
    2. 从以上列出版本中，选择安装指定版本的Python
        ```powershell
        pyenv install 3.11.6
        ```

- 通过`pyenv`切换不同版本的Python
    1. 列举所有已安装的Python版本
        ```powershell
        pyenv versions
        ```
        样例输出如下：
        ```
        * 3.10.11 (set by C:\Users\Admin\.pyenv\pyenv-win\version)
          3.11.6
        ```
    2. 选择使用指定版本的Python
        ```powershell
        pyenv global 3.11.6
        ```

`pyenv`的更多用法请参考[pyenv](https://github.com/pyenv/pyenv)或[pyenv-win](https://github.com/pyenv-win/pyenv-win)，这里不再展开。


## 使用poetry管理项目依赖
`poetry`是一个Python的依赖管理与打包工具，类似于Node生态下的`npm`或者`yarn`

- 完成上文的`pyenv`配置，并切换到适用于本工程的Python版本上来（>=3.10）

- 通过pip安装poetry（安装好poetry以后，我们基本就不会再用到pip了）
    ```powershell
    python -m pip install poetry
    ```

- 进入工程根目录下（pyproject.toml文件所在目录），运行以下命令以创建虚拟环境并安装项目依赖
    ```powershell
    python -m poetry install
    ```
    - 此时会在工程根目录下创建`.venv`子目录，此目录下也就是我们开发所用的python虚拟环境了

- 在vscode下配置使用`.venv`虚拟环境
    - 选择工程用的Python解释器：`ctrl+shift+p`打开命令窗口搜索并选择`Python: Select Interpreter`命令，然后选择`.venv`目录下的解释器。
    ![select python interpreter](./images/select_py_interpreter.gif)
    - 选择notebook所用的kernel：
    ![select jupyter kernel](./images/select_jupyter_kernel.gif)


- 一些后续开发中可能会用到的`poetry操作`
    - 在命令行中可以通过`python -m poetry shell`命令来进入虚拟环境
    - 后续开发若需要添加包依赖时，也应当使用`poetry`来管理，例如`python -m poetry add openai`
    - 建议参看[poetry官方文档](https://python-poetry.org/docs/basic-usage/)以更加全面的了解。