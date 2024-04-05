import hashlib
import hmac
import json

import httpx

from enum import unique

from datetime import datetime
from typing import Any, Union

from dateutil import parser

from quart import abort
from strenum import StrEnum
from werkzeug.datastructures import Headers

from videosmash.logger import LOGGER
from videosmash.orm import UserOrder, Product, Subscription, License

# For checking whether the requests are sent from Lemon Squeezy.
# https://docs.lemonsqueezy.com/help/webhooks#signing-requests
#
# We also use this secret to generate user token with AES-128 algorithm,
# so please make sure that this secret is a **16 characters length** string,
# and do not contain any leading and trailing whitespace characters,
# for example "0123456789abcdef" (don't use it, just a example, haha).
LEMONSQUEEZY_SIGNING_SECRET = 'zapclipl#emonsqueezy$signing@secret'  # string.

# Interact with the Lemon Squeezy backend.
# https://docs.lemonsqueezy.com/guides/developer-guide/getting-started#api-overview
LEMONSQUEEZY_API_KEY = 'lemonsqueezy_api_key'  # string.


# https://docs.lemonsqueezy.com/help/webhooks#event-types
@unique
class Event(StrEnum):
    ORDER_CREATED = 'order_created'
    ORDER_REFUNDED = 'order_refunded'
    SUBSCRIPTION_CREATED = 'subscription_created'
    SUBSCRIPTION_UPDATED = 'subscription_updated'
    SUBSCRIPTION_CANCELLED = 'subscription_cancelled'
    SUBSCRIPTION_RESUMED = 'subscription_resumed'
    SUBSCRIPTION_EXPIRED = 'subscription_expired'
    SUBSCRIPTION_PAUSED = 'subscription_paused'
    SUBSCRIPTION_UNPAUSED = 'subscription_unpaused'
    SUBSCRIPTION_PAYMENT_SUCCESS = 'subscription_payment_success'
    SUBSCRIPTION_PAYMENT_FAILED = 'subscription_payment_failed'
    SUBSCRIPTION_PAYMENT_RECOVERED = 'subscription_payment_recovered'
    LICENSE_KEY_CREATED = 'license_key_created'
    LICENSE_KEY_UPDATED = 'license_key_updated'


# https://docs.lemonsqueezy.com/help/webhooks#signing-requests
def check_signing_secret(headers: Headers, body: bytes, secret: str = ''):
    signature = headers.get(key='X-Signature', default='', type=str)
    if not signature:
        LOGGER.info(f'"X-Signature" not exists')
        abort(400, f'"X-Signature" not exists')

    secret = secret.strip()
    if not secret:
        secret = LEMONSQUEEZY_SIGNING_SECRET

    digest = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(digest, signature):
        LOGGER.info(f'invalid "X-Signature", signature={signature}')
        abort(400, f'invalid "X-Signature", signature={signature}')


# https://docs.lemonsqueezy.com/help/webhooks#webhook-requests
def parse_event(headers: Headers) -> Event:
    event = headers.get(key='X-Event-Name', default='', type=str)
    if not event:
        LOGGER.info('"X-Event-Name" not exists')
        abort(400, '"X-Event-Name" not exists')

    try:
        return Event[event.upper()]
    except Exception:
        LOGGER.info(f'invalid "X-Event-Name", event={event}')
        abort(400, f'invalid "X-Event-Name", event={event}')


def insert_or_update_subscription(body: dict):
    """
    用户订阅记录
    """
    attrs = body['data']['attributes']

    subscription = Subscription()
    subscription.subscription_id = body['data']['id']
    subscription.status = attrs['status']
    subscription.order_id = attrs['order_id']
    subscription.product_id = attrs['product_id']
    subscription.product_name = attrs['product_name']
    subscription.variant_id = attrs['variant_id']
    subscription.variant_name = attrs['variant_name']
    subscription.user_email = attrs['user_email']
    subscription.user_name = attrs['user_name']
    subscription.ends_at = attrs['ends_at']
    subscription.trial_ends_at = attrs['trial_ends_at']
    subscription.renews_at = attrs['renews_at']
    subscription.created_at = attrs['created_at']
    subscription.updated_at = attrs['updated_at']
    subscription.test_mode = attrs['test_mode']

    # 获取产品配额，填充到订单
    subscription_db: Subscription = Subscription.get_or_none(
        Subscription.subscription_id == subscription.subscription_id)

    # 存在就更新，不存在就插入
    subscription.save(force_insert=(not subscription_db))


def insert_or_update_license(body: dict):
    '''
    插入或更新许可证
    '''
    attrs = body['data']['attributes']

    license = License()
    license.license_id = body['data']['id']
    license.key = attrs['key']
    license.order_id = attrs['order_id']
    license.user_email = attrs['user_email']
    license.expires_at = attrs['expires_at']
    license.created_at = attrs['created_at']
    license.updated_at = attrs['updated_at']
    license.test_mode = attrs['test_mode']
    license.product_id = attrs['product_id']
    license.disabled = attrs['disabled']
    license.status = attrs['status']

    # 先根据order_id 从 subscription 表中取出 product_id和variant_id，再从product表补齐限制信息
    subscription_db: Subscription = Subscription.get_or_none(Subscription.order_id == license.order_id)
    if subscription_db:
        license.product_id = subscription_db.product_id
        license.product_name = subscription_db.product_name
        license.variant_id = subscription_db.variant_id
        license.variant_name = subscription_db.variant_name
        license.last_subscription_at = subscription_db.updated_at

        product_db: Product = Product.get_or_none(
            (Product.product_id == license.product_id) & (Product.variant_id == license.variant_id))
        if product_db:
            license.year_limit = product_db.year_limit  # 每年可以消耗的时间上限，单位分钟  -1时不限
            license.month_limit = product_db.month_limit  # 每月可以消耗的时间上限，单位分钟 -1时不限
            license.total_limit = product_db.total_limit  # 共计可以消耗的时间上限，单位分钟 -1时不限
            license.product_type = product_db.product_type  # Free：免费，Starter：基础版，Pro：高级版，Refueling：加油包

    license_db: License = License.get_or_none(License.key == license.key)
    # 存在就更新，不存在就插入
    license.save(force_insert=(not license_db))

    if not subscription_db:
        abort(400, '"X-Event-Name" Subscription not exists')


# def insert_license(body: dict):
#     attrs = body['data']['attributes']
#     key = attrs['key']
#     user_email = attrs['user_email']
#     product_id = attrs['product_id']
#     expire_at = attrs['expires_at']
#     status = 0 if attrs['disabled'] else 1
#     test_mode = 1 if attrs['test_mode'] else 0
#
#     # 获取产品配额，填充到订单
#     product: Product = Product.get_or_none(Product.product_id == product_id)
#     user_order = UserOrder(code=key, email=user_email, product_id=product_id, product_type=product.product_type,
#                            status=status, year_limit=product.year_limit,
#                            month_limit=product.month_limit,
#                            expire_time=expire_at, test_mode=test_mode)
#
#     # 存在就更新，不存在就插入
#     user_order_from_db: UserOrder = UserOrder.get_or_none((UserOrder.code == key))
#     if user_order_from_db:
#         user_order.save()
#     else:
#         user_order.save(force_insert=True)


# https://docs.lemonsqueezy.com/help/webhooks#webhook-requests
def dispatch_event(event: Event, body: dict):
    if str(event).startswith('license_'):
        insert_or_update_license(body)
        LOGGER.info(f"license回调， body：{body}")
    elif str(event).startswith('subscription_'):
        insert_or_update_subscription(body)
        LOGGER.info(f"subscription回调， body：{body}")
    else:
        LOGGER.info(f'unsupported event, event={str(event)}')


# https://docs.lemonsqueezy.com/api/license-keys#retrieve-a-license-key
async def retrieve_license(license_id: str, api_key: str = '') -> dict:
    if not api_key:
        api_key = LEMONSQUEEZY_API_KEY

    headers = {
        'Accept': 'application/json',
        'Content-Type': 'application/vnd.api+json',
        'Authorization': f'Bearer {api_key}',
    }

    transport = httpx.AsyncHTTPTransport(retries=2)
    client = httpx.AsyncClient(transport=transport)

    try:
        response = await client.get(
            url=f'https://api.lemonsqueezy.com/v1/license-keys/{license_id}',
            headers=headers,
            timeout=10,
            follow_redirects=True,
        )
    finally:
        await client.aclose()

    if not response.is_success:
        abort(response.status_code, response.text)

    # Automatically .aclose() if the response body is read to completion.
    data: dict = response.json()
    LOGGER.info(
        f'retrieve license, '
        f'license_id={license_id}, '
        f'body={json.dumps(data)}'
    )

    return data


# https://lemonsqueezy.nolt.io/234
#
# The `id` and `_id` fields are mixing str and int in origin webhooks request,
# don't know why, but we should choose str as the type based on the following reasons:
#
# 1. We should avoid id number of int insufficient (get rich).
# 2. Go unmarshall JSON number as float64 (loss of precision).
def convert_id_to_str_in_json(data: Any):
    if isinstance(data, list):
        for item in data:
            convert_id_to_str_in_json(item)
    elif isinstance(data, dict):
        for key, value in data.items():
            if not isinstance(key, str):
                raise TypeError(f'key must be string instead of {type(key)}')
            if (key == 'id' or key.endswith('_id')) and isinstance(value, int):
                data[key] = str(value)
            else:
                convert_id_to_str_in_json(value)


# Assume that `data` is created from `json.loads()`,
# convert all ISO-8601 formatted date-time `_at` fields to datetime type,
# so we don't need to use MongoDB Aggregation Operations in those fields.
#
# Same as:
# https://pymongo.readthedocs.io/en/stable/examples/datetimes.html
def convert_at_to_datetime_in_json(data: Any):
    if isinstance(data, list):
        for item in data:
            convert_at_to_datetime_in_json(item)
    elif isinstance(data, dict):
        for key, value in data.items():
            if not isinstance(key, str):
                raise TypeError(f'key must be string instead of {type(key)}')
            if not isinstance(value, str) or not key.endswith('_at'):
                convert_at_to_datetime_in_json(value)
                continue
            try:
                data[key] = parser.isoparse(value)
            except Exception:
                pass  # DO NOTHING.


# https://stackoverflow.com/a/42777551
def convert_datetime_to_isoformat_with_z(dt: Union[datetime, str]) -> str:
    if isinstance(dt, str):
        return dt
    return dt.isoformat().replace('+00:00', 'Z')


@unique
class Status(StrEnum):
    ON_TRIAL = 'on_trial'
    ACTIVE = 'active'
    PAUSED = 'paused'
    PAST_DUE = 'past_due'
    UNPAID = 'unpaid'
    CANCELLED = 'cancelled'
    EXPIRED = 'expired'


def convert_subscription_to_response(subscription: dict) -> dict:
    status = subscription['data']['attributes']['status']

    created_at = subscription['data']['attributes']['created_at']
    created_at = convert_datetime_to_isoformat_with_z(created_at)

    updated_at = subscription['data']['attributes']['updated_at']
    updated_at = convert_datetime_to_isoformat_with_z(updated_at)

    return {
        'available': status == str(Status.ON_TRIAL) or status == str(Status.ACTIVE),
        'status': status,
        'created_at': created_at,
        'updated_at': updated_at,
    }


if __name__ == '__main__':
    pass
