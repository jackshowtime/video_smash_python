from datetime import datetime, timedelta

from peewee import Model, CharField, IntegerField, DateTimeField, TextField, fn, BigIntegerField

from playhouse.pool import PooledMySQLDatabase

db = PooledMySQLDatabase('clip', user='admin', password='8ooH4yOIocYnXTZ2yaMN',
                         host='database-1.cduuqqkqmy5y.us-west-1.rds.amazonaws.com', port=3306, max_connections=20,
                         stale_timeout=300)


# 产品定义类, product_id和variant_id联合主键
class Product(Model):
    product_id = BigIntegerField()  # 产品编号
    product_name = CharField()  # 产品名称
    product_type = CharField()  # Free：免费，Starter：基础版，Pro：高级版，Refueling：加油包
    variant_id = BigIntegerField()  # 变体编号
    variant_name = CharField()  # 变体名称
    total_limit = IntegerField()  # 共计可以消耗的时间上限，单位分钟  -1时不限
    year_limit = IntegerField()  # 每年可以消耗的时间上限，单位分钟  -1时不限
    month_limit = IntegerField()  # 每月可以消耗的时间上限，单位分钟 -1时不限
    create_time = DateTimeField()  # 记录的创建时间
    update_time = DateTimeField()  # 记录的更新时间
    is_online = IntegerField()  # 是否线上产品,  1：线上， 其他测试

    class Meta:
        database = db
        table_name = 'product'
        primary_key = False


# 用户订阅记录表，
class Subscription(Model):
    subscription_id = CharField(primary_key=True)  # 订阅编号
    status = CharField()  # 状态
    order_id = BigIntegerField()  # 订单ID， 唯一索引，
    product_id = BigIntegerField()  # 产品编号
    product_name = CharField()  # 产品名称
    variant_id = BigIntegerField()  # 变体编号
    variant_name = CharField()  # 变体名称
    user_email = CharField()  # 用户的电子邮箱
    user_name = CharField()  # 用户的名称
    ends_at = DateTimeField()  # 订阅结束时间
    trial_ends_at = DateTimeField()  # 试用结束时间
    renews_at = DateTimeField()  # 下次付费时间
    created_at = DateTimeField()  # 创建时间
    updated_at = DateTimeField()  # 更新时间
    test_mode = IntegerField()  # 是否测试模式生成的记录

    class Meta:
        database = db
        table_name = 'subscription'


# 许可证表
class License(Model):
    license_id = CharField(primary_key=True)  # id
    key = CharField()  # 激活码, 唯一
    order_id = BigIntegerField()  # 订单ID
    disabled = IntegerField()  # 是否有效
    status = CharField()  # 状态
    user_email = CharField()  # 用户的电子邮箱
    expires_at = DateTimeField()  # key的过期时间。为空时表示永久，但用户在lemon上取消订阅时，会产生新的值
    created_at = DateTimeField()  # 创建时间
    updated_at = DateTimeField()  # 更新时间
    test_mode = IntegerField()  # 是否测试模式生成的记录
    last_subscription_at = DateTimeField()  # 最近一次订阅更新时间, 用于计算限额
    product_id = BigIntegerField()  # 产品编号

    device_id = CharField()  # 激活的设备编号
    # 以下从product表取，先根据order_id 从 subscription 表中取出 product_id和variant_id，再从product表补齐产品信息
    product_name = CharField()  # 产品名称
    product_type = CharField()  # Free：免费，Starter：基础版，Pro：高级版，Refueling：加油包
    variant_id = BigIntegerField()  # 变体编号
    variant_name = CharField()  # 变体名称
    total_limit = IntegerField()  # 共计可以消耗的时间上限，单位分钟  -1时不限
    year_limit = IntegerField()  # 每年可以消耗的时间上限，单位分钟  -1时不限
    month_limit = IntegerField()  # 每月可以消耗的时间上限，单位分钟 -1时不限

    class Meta:
        database = db
        table_name = 'license'


# 定义用户类
class UserOrder(Model):
    code = CharField(primary_key=True)
    product_id = IntegerField()  # 产品编号
    product_type = CharField()  # Free：免费，Starter：基础版，Pro：高级版，Refueling：加油包
    active_device_id = CharField()  # 激活的设备编号，如uuid等，当product_type=Free时，只允许这个设备才能使用
    email = CharField()  # 用户的电子邮箱
    expire_time = DateTimeField()  # 过期时间
    status = IntegerField()  # 订单状态  当前状态（1：生效中， 0：失效）
    year_limit = IntegerField()  # 年时长限制
    month_limit = IntegerField()  # 月使用时长限制
    test_mode = IntegerField()  # 是否测试模式生成的记录
    month_used_time = 0  # 月使用时长
    year_used_time = 0  # 年使用时长

    class Meta:
        database = db
        table_name = 'user_order'


# 用户使用记录表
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


def active_user(code: str, device_id: str) -> str:
    """
    激活设备
    """
    user_order: UserOrder = UserOrder.get_or_none((UserOrder.code == code) & (UserOrder.status == 1))
    if not user_order:
        return 'license key not exist!'

    # 未激活过，激活
    if not user_order.active_device_id:
        # TODO 更新 active_device_id
        UserOrder.update()
        return

    # 非 Free套餐直接激活成功; 已激活过，设备号与原来的一样，直接通过
    if not user_order.product_type == 'Free' or user_order.active_device_id == device_id:
        return

    # 已激活过，设备号与原来的一样，直接通过
    return 'Free plan does not allow repeated activation'


def get_user_info(code: str) -> UserOrder:
    """
    获取用户的信息以及当前token等限额使用量
    """
    user_order: UserOrder = UserOrder.get_or_none((UserOrder.code == code) & (UserOrder.status == 1))
    if user_order:
        month_used_time, year_used_time = get_used_count(code)
        user_order.month_used_time = month_used_time
        user_order.year_used_time = year_used_time

    return user_order


def get_used_count(code: str) -> tuple[int, int]:
    """
    计算用户最近一个月和年的时长
    """
    # 获取当前时间
    current_time = datetime.now()
    # 计算一个月前的时间
    one_month_ago = current_time - timedelta(days=30)

    # 计算一年前的时间
    one_year_ago = current_time - timedelta(days=365)

    # 计算最近一个月消耗的时长，换算为分钟
    month_used_time = UserHistory.select(fn.SUM(UserHistory.duration)).where(
        (UserHistory.code == code) & (UserHistory.create_time >= one_month_ago)).scalar()

    if not month_used_time:
        month_used_time = 0
    month_used_time = month_used_time / 60

    # 计算最近一年消耗的时长，换算为分钟
    year_used_time = UserHistory.select(fn.SUM(UserHistory.duration)).where(
        (UserHistory.code == code) & (UserHistory.create_time >= one_year_ago)).scalar()

    if not year_used_time:
        year_used_time = 0
    year_used_time = year_used_time / 60

    # 输出结果
    return int(month_used_time), int(year_used_time)


def check_user_valid(code: str, device_id: str = None) -> str:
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

    if user_order.month_used_time > user_order.month_limit:
        return 'used time sum exceed month limit!'

    if user_order.year_used_time > user_order.year_limit:
        return 'used time sum exceed year limit!'

    # TODO Free套餐时的设备ID校验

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
