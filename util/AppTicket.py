"""CPP App 渠道（支付宝）下单支持。

App 端 ``/api/ticket/pay/ali.do`` 的签名与网页渠道不同：

    plaintext = PREFIX + reverse(ticketTypeId)
                + reverse(nonce).upper()
                + reverse(timeStamp) + SUFFIX
    sign = md5(plaintext)

其中 ticketTypeId、timeStamp 都是整个数字字符串反转；
count 和 purchaserIds 不参与签名。该算法已用历史请求及真实下单验证。
"""

import hashlib
import random
import re
import string
import time
from urllib.parse import unquote

import requests

APP_SIGN_PREFIX = "PWFSJVAEQYUSNDEFNMHSISJISKHSULDESKM"
APP_SIGN_SUFFIX = "L9D2A7M0U5Y2T0C2PPC"

# App 公共请求参数。deviceId 目前未与登录 token 强绑定，保留抓包默认值即可。
APP_VERSION = "3.27.0"
DEVICE_VERSION = "32"
BID = "cn.comicup.apps.cppub"
DEFAULT_DEVICE_ID = "3a4cea42735eead268b242e386041195"
DEVICE_SPEC = "DCO-AL00=origin"

PAY_ALI_URL = "https://www.allcpp.cn/api/ticket/pay/ali.do"


def make_app_sign(ticket_type_id, nonce, timestamp):
    """生成 App 渠道 sign（32 位小写 MD5）。"""
    plaintext = (
        APP_SIGN_PREFIX
        + str(ticket_type_id)[::-1]
        + str(nonce)[::-1].upper()
        + str(timestamp)[::-1]
        + APP_SIGN_SUFFIX
    )
    return hashlib.md5(plaintext.encode("utf-8")).hexdigest()


def new_app_nonce(length=5):
    alphabet = string.ascii_letters + string.digits
    return "".join(random.choice(alphabet) for _ in range(length))


def _cookie_string(cookies):
    if isinstance(cookies, dict):
        return "; ".join(f"{key}={value}" for key, value in cookies.items())
    return str(cookies or "")


def _extract_token(cookies):
    """从 cookie 字典或 cookie 字符串中提取不带引号的 token。"""
    if isinstance(cookies, dict):
        raw = str(cookies.get("token", ""))
    else:
        match = re.search(r"(?:^|;\s*)token=([^;]+)", str(cookies or ""))
        raw = match.group(1) if match else ""
    return unquote(raw).strip().strip('"')


def create_ali_order(ticket_type_id, count, purchaser_ids, cookies,
                     timeout=10, device_id=DEFAULT_DEVICE_ID):
    """调用 App 支付宝下单接口并返回 JSON。

    ``cookies`` 可传 CookieManager 的字典，也可传 ``get_cookies_str()``。
    购票人 ID 使用英文逗号连接；无需实名的展会可传空字符串。
    """
    token = _extract_token(cookies)
    if not token:
        raise ValueError("登录信息中缺少 token，请先在“登录管理”页重新登录")

    timestamp = str(int(time.time() * 1000))
    nonce = new_app_nonce()
    params = {
        "appVersion": APP_VERSION,
        "mobileSource": "Android",
        "deviceVersion": DEVICE_VERSION,
        "bid": BID,
        "deviceId": device_id,
        "equipmentType": "1",
        "deviceSpec": DEVICE_SPEC,
        "token": token,
    }
    headers = {
        "content-type": "application/json; charset=UTF-8",
        "user-agent": "okhttp/4.9.2",
        "appheader": "mobile",
        "equipmenttype": "1",
        "deviceversion": DEVICE_VERSION,
        "devicespec": DEVICE_SPEC,
        "appversion": APP_VERSION,
        "mobilesource": "Android",
        "cookie": _cookie_string(cookies),
    }
    body = {
        "count": int(count),
        "nonce": nonce,
        "purchaserIds": purchaser_ids,
        "sign": make_app_sign(ticket_type_id, nonce, timestamp),
        "ticketTypeId": int(ticket_type_id),
        "timeStamp": timestamp,
    }
    response = requests.post(
        PAY_ALI_URL,
        params=params,
        headers=headers,
        json=body,
        timeout=timeout,
    )
    response.raise_for_status()
    return response.json()
