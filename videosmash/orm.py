from datetime import datetime, timedelta

from peewee import Model, CharField, IntegerField, DateTimeField, TextField, fn

from playhouse.pool import PooledMySQLDatabase

db = PooledMySQLDatabase('clip', user='admin', password='8ooH4yOIocYnXTZ2yaMN',
                         host='database-1.cduuqqkqmy5y.us-west-1.rds.amazonaws.com', port=3306, max_connections=20,
                         stale_timeout=300)


# 定义模型类
class UserOrder(Model):
    code = CharField(primary_key=True)
    product_id = IntegerField()
    email = CharField()
    expire_time = DateTimeField()
    status = IntegerField()
    year_limit = IntegerField()
    month_limit = IntegerField()
    device_limit = IntegerField()
    create_time = DateTimeField()
    update_time = DateTimeField()
    test_mode = IntegerField()
    month_used_token_count = 0
    year_used_token_count = 0

    class Meta:
        database = db
        table_name = 'user_order'


class UserHistory(Model):
    code = CharField()  # 请求使用的token
    url = CharField()  # 内容来源
    token_count = IntegerField()  # 耗费的token数
    request_token_count = IntegerField()  # 请求内容token数
    duration = IntegerField()  # 字幕对应的时长，单位s
    content = TextField()  # 请求的字幕内容
    response = TextField()  # 响应内容，json格式
    create_time = DateTimeField()  # 记录创建时间
    update_time = DateTimeField()  # 记录更新时间
    response_time = IntegerField()  # 处理时长，单位s
    trace_id = CharField()  # trace_id

    class Meta:
        database = db
        table_name = 'user_history'
        primary_key = False


class UserDevice(Model):
    code = CharField()
    device = CharField()
    status = IntegerField()
    create_time = DateTimeField()
    update_time = DateTimeField()

    class Meta:
        database = db
        table_name = 'user_device'
        primary_key = False


def get_user_info(code: str) -> UserOrder:
    """
    获取用户的信息以及当前token等限额使用量
    """
    user_order: UserOrder = UserOrder.get_or_none((UserOrder.code == code) & (UserOrder.status == 1))
    if user_order:
        month_used_token_count, year_used_token_count = get_use_token_count(code)
        user_order.month_used_token_count = month_used_token_count
        user_order.year_used_token_count = year_used_token_count

    return user_order


def get_use_token_count(code: str) -> tuple[int, int]:
    """
    计算用户最近一个月和年的token使用总数
    """
    # 获取当前时间
    current_time = datetime.now()

    # 计算一个月前的时间
    one_month_ago = current_time - timedelta(days=30)

    # 计算一年前的时间
    one_year_ago = current_time - timedelta(days=365)

    # 查询并计算总和
    month_used_token_count = UserHistory.select(fn.SUM(UserHistory.token_count)).where(
        (UserHistory.code == code) & (UserHistory.create_time >= one_month_ago)).scalar()

    if not month_used_token_count:
        month_used_token_count = 0

    year_used_token_count = UserHistory.select(fn.SUM(UserHistory.token_count)).where(
        (UserHistory.code == code) & (UserHistory.create_time >= one_year_ago)).scalar()

    if not year_used_token_count:
        year_used_token_count = 0

    # 输出结果
    return int(month_used_token_count), int(year_used_token_count)


def check_user_valid(code: str) -> str:
    """
    检查用户的有效性
    通过返回None， 其他情况返回相应的字符串说明
    """
    user_order: UserOrder = get_user_info(code)
    db.close()
    if not user_order:
        return 'user does not exist'

    if user_order.expire_time < datetime.now():
        return 'user already expired'

    if user_order.month_used_token_count > user_order.month_limit:
        return 'used token sum exceed month limit!'

    if user_order.year_used_token_count > user_order.year_limit:
        return 'used token sum exceed year limit!'

    return None


if __name__ == '__main__':

    userOrder = UserOrder(code='eersdddds', email='yusheng@163.com', status=1, year_limit=10, month_limit=100000,
                          expire_time='2025/12/31 23:59:59')
    user_order_from_db: UserOrder = UserOrder.get_or_none((UserOrder.code == userOrder.code))
    if user_order_from_db:
        userOrder.save()
    else:
        userOrder.save(force_insert=True)

    print(check_user_valid(userOrder.code))
