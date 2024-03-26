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
from videosmash.orm import UserOrder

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


def insert_license(body: dict):
    attrs = body['data']['attributes']
    key = attrs['key']
    user_email = attrs['user_email']
    product_id = attrs['product_id']
    expire_at = attrs['expires_at']
    status = 0 if attrs['disabled'] else 1
    test_mode = 1 if attrs['test_mode'] else 0

    userOrder = UserOrder(code=key, email=user_email, product_id=product_id, status=status, year_limit=100000,
                          month_limit=100000,
                          expire_time=expire_at, test_mode=test_mode)

    # 存在就更新，不存在就插入
    user_order_from_db: UserOrder = UserOrder.get_or_none((UserOrder.code == key))
    if user_order_from_db:
        userOrder.save()
    else:
        userOrder.save(force_insert=True)


# https://docs.lemonsqueezy.com/help/webhooks#webhook-requests
def dispatch_event(event: Event, body: dict):
    if str(event).startswith('license_'):
        insert_license(body)
        LOGGER.info(f"license回调， body：{body}")
    else:
        LOGGER.info(f'unsupported event, event={str(event)}')
        abort(400, f'unsupported event, event={str(event)}')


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


if __name__ == '__main__':
    pass
