import logging


LOGGER = logging.getLogger('my_logger')  
LOGGER.setLevel(logging.INFO)  # 设置日志级别 
# 定义handler的输出格式
formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
ch = logging.StreamHandler()  
ch.setFormatter(formatter)
LOGGER.addHandler(ch)


if __name__ == '__main__':
    LOGGER.info(111)
