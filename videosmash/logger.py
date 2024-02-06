import logging
import os

LOGGER = logging.getLogger('my_logger')  
LOGGER.setLevel(logging.INFO)  # 设置日志级别 
# 定义handler的输出格式
formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
ch = logging.StreamHandler()  
ch.setFormatter(formatter)
LOGGER.addHandler(ch)


def get_req_log_name(request_id: str):
    return "logs/" + request_id

def getLogger(request_id: str) -> logging.Logger:
    """
    根据生成
    """
    os.makedirs("logs", exist_ok=True)
    file_name = get_req_log_name(request_id)
    log = logging.getLogger(file_name)
    log.setLevel(logging.INFO)  # 设置日志级别
    # 定义handler的输出格式
    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s'))
    log.addHandler(stream_handler)

    file_handler = logging.FileHandler(file_name)
    file_handler.setFormatter(logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s'))
    file_handler.setLevel(logging.INFO)  # 设置日志级别
    log.addHandler(file_handler)
    return log


def get_content_and_delete_logger(request_id: str) -> str:
    """
    获取日志文件字符
    清理logger注册信息
    删除日志文件
    """
    file_name = get_req_log_name(request_id)
    with open(file_name, 'r') as file:
        # 读取文件内容
        content = file.read()

    # 销毁logger对象
    if file_name in logging.getLoggerClass().manager.loggerDict:
        del logging.getLoggerClass().manager.loggerDict[file_name]

    if os.path.isfile(file_name):
        os.remove(file_name)

    return content


if __name__ == '__main__':
    request_id = "12sqesfs"
    logger = getLogger(request_id)
    logger.info("sfwrewrwer")
    logger.info("sfwrewrwsdfwrwrwer")
    content = get_content_and_delete_logger(request_id)
    print(content)

