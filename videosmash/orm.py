from datetime import datetime

from peewee import Model, CharField, IntegerField, DateTimeField, TextField

from playhouse.pool import PooledMySQLDatabase

db = PooledMySQLDatabase('clip', user='admin', password='8ooH4yOIocYnXTZ2yaMN',
                         host='database-1.cduuqqkqmy5y.us-west-1.rds.amazonaws.com', port=3306, max_connections=10,
                         stale_timeout=300)


# 定义模型类
class UserOrder(Model):
    code = CharField()
    email = CharField()
    expire_time = DateTimeField()
    status = IntegerField()
    year_limit = IntegerField()
    month_limit = IntegerField()
    device_limit = IntegerField()
    create_time = DateTimeField()
    update_time = DateTimeField()

    class Meta:
        database = db
        table_name = 'user_order'
        primary_key = False


class UserHistory(Model):
    code = CharField()
    url = CharField()
    token_count = IntegerField()
    content = TextField()
    response = TextField()
    create_time = DateTimeField()
    update_time = DateTimeField()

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


def check_user_valid(code: str) -> str:
    """
    检查用户的有效性
    通过返回None， 其他情况返回相应的字符串说明
    """
    user_order: UserOrder = UserOrder.get_or_none((UserOrder.code == code) & (UserOrder.status == 1))
    if not user_order:
        return 'user does not exist'

    if user_order.expire_time < datetime.now():
        return 'user already expired'

    # TODO 其他限制，如token消耗数、设备数等

    return None


if __name__ == '__main__':
    userOrder = UserOrder(code='bcd', email='yusheng@163.com', status=1, year_limit=100000, month_limit=100000,
                          expire_time='2025/12/31 23:59:59')
    userOrder.save()

    query = UserOrder.select().where(UserOrder.code == 'bcd')
    for order in query:
        print(order.code)
