import shlex
import asyncio
import subprocess
import concurrent.futures


_GLOBAL_THREAD_POOL_EXECUTOR = concurrent.futures.ThreadPoolExecutor()


def run_cmd(cmd: str) -> int:
    args = shlex.split(cmd)
    proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    out, err = proc.communicate()
    print(out.decode("utf8"))
    print(err.decode("utf8"))
    return proc.returncode


async def async_run_cmd(cmd: str) -> int:
    return await asyncio.get_running_loop().run_in_executor(
        _GLOBAL_THREAD_POOL_EXECUTOR,
        lambda: run_cmd(cmd)
    )
    # NOTE 下面这个实现方法，在win下跑不通，不便于测试开发，暂时舍弃
    # proc = await asyncio.create_subprocess_shell(
    #     cmd,
    #     stdout=asyncio.subprocess.PIPE,
    #     stderr=asyncio.subprocess.PIPE)

    # stdout, stderr = await proc.communicate()

    # # print(f'[{cmd!r} exited with {proc.returncode}]')
    # if stdout:
    #     print(f'[stdout]\n{stdout.decode()}')
    # if stderr:
    #     print(f'[stderr]\n{stderr.decode()}')
    # return proc.returncode
