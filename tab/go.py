import hashlib
import json
import os
import secrets
import string
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from json import JSONDecodeError
from urllib.parse import quote

import gradio as gr
import qrcode
import requests
from gradio import SelectData
from loguru import logger
from playsound import playsound
from requests import HTTPError, RequestException

from config import global_cookieManager, main_request, configDB, time_service
from util import PushPlusUtil
from util import ServerChanUtil
from util.AppTicket import create_ali_order
from util.error import ERRNO_DICT, withTimeString


def format_dictionary_to_string(data):
    formatted_string_parts = []
    for key, value in data.items():
        if isinstance(value, list) or isinstance(value, dict):
            formatted_string_parts.append(
                f"{quote(key)}={quote(json.dumps(value, separators=(',', ':'), ensure_ascii=False))}"
            )
        else:
            formatted_string_parts.append(f"{quote(key)}={quote(str(value))}")

    formatted_string = "&".join(formatted_string_parts)
    return formatted_string


def go_tab():
    isRunning = False

    gr.Markdown("""""")
    with gr.Column():
        gr.Markdown(
            """
            ### 上传或填入你要抢票票种的配置信息
            """
        )
        with gr.Row(equal_height=True):
            upload_ui = gr.Files(label="上传多个配置文件，点击不同的配置文件可快速切换", file_count="multiple")
            ticket_ui = gr.TextArea(
                label="填入配置",
                info="再次填入配置信息 （不同版本的配置文件可能存在差异，升级版本时候不要偷懒，老版本的配置文件在新版本上可能出问题",
                interactive=True
            )
        gr.HTML(
            """<label for="datetime">选择抢票的时间</label><br>
                <input type="datetime-local" id="datetime" name="datetime" step="1">""",
            label="选择抢票的时间",
            show_label=True,
        )

        def upload(filepath):
            try:
                with open(filepath[0], 'r', encoding="utf-8") as file:
                    content = file.read()
                return content
            except Exception as e:
                return str(e)

        def file_select_handler(select_data: SelectData, files):
            file_label = files[select_data.index]
            try:
                with open(file_label, 'r', encoding="utf-8") as file:
                    content = file.read()
                return content
            except Exception as e:
                return str(e)

        upload_ui.upload(fn=upload, inputs=upload_ui, outputs=ticket_ui)
        upload_ui.select(file_select_handler, upload_ui, ticket_ui)

        # 手动设置/更新时间偏差
        with gr.Accordion(label='手动设置/更新时间偏差', open=False):
            time_diff_ui = gr.Number(label="当前脚本时间偏差 (单位: ms)",
                                     info="你可以在这里手动输入时间偏差, 或点击下面按钮自动更新当前时间偏差。正值将推迟相应时间开始抢票, 负值将提前相应时间开始抢票。",
                                     value=format(time_service.get_timeoffset() * 1000, '.2f'))
            refresh_time_ui = gr.Button(value="点击自动更新时间偏差")
            refresh_time_ui.click(fn=lambda: format(float(time_service.compute_timeoffset()) * 1000, '.2f'),
                                  inputs=None, outputs=time_diff_ui)
            time_diff_ui.change(fn=lambda x: time_service.set_timeoffset(format(float(x) / 1000, '.5f')),
                                inputs=time_diff_ui, outputs=None)

        with gr.Accordion(label='配置抢票成功声音提醒[可选]', open=False):
            with gr.Row():
                audio_path_ui = gr.Audio(
                    label="上传提示声音", type="filepath")

        def input_phone(_phone):
            global_cookieManager.set_config_value("phone", _phone)

        with gr.Row():

            interval_ui = gr.Number(
                label="抢票间隔",
                value=300,
                minimum=1,
                info="设置抢票任务之间的时间间隔（单位：毫秒），建议不要设置太小",
            )
            concurrency_ui = gr.Number(
                label="并发请求数",
                value=1,
                minimum=1,
                maximum=20,
                precision=0,
                info="每轮同时发出的抢票请求数。1 表示单请求（与原版一致）；调大可提高命中率，但会显著增加服务端压力与风控风险，建议从 1 开始",
            )
            channel_ui = gr.Radio(
                label="购票渠道",
                choices=["网页（微信支付）", "App（支付宝）"],
                value="网页（微信支付）",
                info="App 渠道使用 App 端签名与支付宝下单接口；无需实名的展会无需选择实名人，直接设置购票数量即可",
                type="index",
                interactive=True,
            )
            app_count_ui = gr.Number(
                label="App 购票数量",
                value=1,
                minimum=1,
                maximum=10,
                precision=0,
                visible=False,
                info="仅 App 渠道使用；未选择实名人时按此数量下单",
            )
            mode_ui = gr.Radio(
                label="抢票模式",
                choices=["无限", "有限"],
                value="无限",
                info="选择抢票的模式",
                type="index",
                interactive=True,
            )
            total_attempts_ui = gr.Number(
                label="总过次数",
                value=100,
                minimum=1,
                info="设置抢票的总次数",
                visible=False,
            )

    validate_con = threading.Condition()

    def start_go(tickets_info_str, time_start, interval, mode,
                 total_attempts, audio_path, concurrency, channel, app_count):
        nonlocal isRunning
        isRunning = True
        left_time = total_attempts
        succeeded = []  # 已抢到的票种 ID（str）
        last_login_refresh = 0.0  # 上次自动重新登录的时间戳（防抖）
        concurrency = int(concurrency or 1)
        is_app_channel = channel == 1
        yield [
            gr.update(value=withTimeString("详细信息见控制台"), visible=True),
            gr.update(visible=True),
            gr.update(),
        ]
        while isRunning:
            # 本轮是否成功（成功后无需再等待下一轮间隔）
            round_success = False
            try:
                if time_start != "":
                    logger.info("0) 等待开始时间")
                    timeoffset = time_service.get_timeoffset()
                    logger.info("时间偏差已被设置为: " + str(timeoffset) + 's')
                    login_refreshed = False
                    while isRunning:
                        try:
                            time_difference = (
                                    datetime.strptime(time_start, "%Y-%m-%dT%H:%M:%S").timestamp()
                                    - time.time() + timeoffset
                            )
                        except ValueError as e:
                            time_difference = (
                                    datetime.strptime(time_start, "%Y-%m-%dT%H:%M").timestamp()
                                    - time.time() + timeoffset
                            )
                        if time_difference > 0:
                            if time_difference > 5:
                                # 开抢前 30 秒用保存的账号密码自动刷新登录，换取新 token
                                if not login_refreshed and time_difference <= 30:
                                    login_refreshed = True
                                    if global_cookieManager.have_cookies():
                                        logger.info("开抢前 30 秒，自动刷新登录...")
                                        try:
                                            new_cookies = global_cookieManager.refreshToken()
                                            if new_cookies:
                                                main_request.refresh_cookies()
                                                logger.info("登录刷新成功，token 已更新")
                                            else:
                                                logger.warning("登录刷新失败（无 token 返回），继续使用现有登录态")
                                        except Exception as e:
                                            logger.warning(f"登录刷新异常: {e}，继续使用现有登录态")
                                    else:
                                        logger.warning("未保存账号密码，跳过开抢前自动刷新登录")
                                yield [
                                    gr.update(value="等待中，剩余等待时间: " + (str(int(
                                        time_difference)) + '秒') if time_difference > 6 else '即将开抢',
                                              visible=True),
                                    gr.update(visible=True),
                                    gr.update()
                                ]
                                time.sleep(1)
                            else:
                                # 准备倒计时开票, 不再渲染页面, 确保计时准确
                                # 使用 time.perf_counter() 方法实现高精度计时, 但可能会占用一定的CPU资源
                                start_time = time.perf_counter()
                                end_time = start_time + time_difference
                                current_time = start_time
                                while current_time < end_time:
                                    current_time = time.perf_counter()
                                break
                            if not isRunning:
                                # 停止定时抢票
                                yield [
                                    gr.update(value='手动停止定时抢票', visible=True),
                                    gr.update(visible=True),
                                    gr.update(),
                                ]
                                logger.info("手动停止定时抢票")
                                return
                        else:
                            break
                if not isRunning:
                    gr.update(value="停止", visible=True),
                    return

                # 数据准备
                tickets_info = json.loads(tickets_info_str)
                people_cur = tickets_info.get("people_cur") or []
                ticket_ids = tickets_info["tickets"]
                if not isinstance(ticket_ids, (list, tuple)):
                    ticket_ids = [ticket_ids]
                ticket_ids = [str(t) for t in ticket_ids]
                if not ticket_ids:
                    raise ValueError("配置中未包含任何票种")
                _request = main_request
                purchaser_ids = ",".join(str(p["id"]) for p in people_cur)
                if not is_app_channel and not people_cur:
                    raise ValueError("网页渠道需要选择实名人；空购票人仅适用于 App 渠道")
                # App 渠道允许不选实名人；网页渠道保持原有的按人数下单逻辑。
                order_count = len(people_cur) if people_cur else int(app_count or 1)
                app_cookies = global_cookieManager.get_cookies() if is_app_channel else None
                # 订单准备（每轮实际请求哪些票种在下方循环里按剩余票种打印）

                # 单次请求，每次生成独立签名
                def single_request(ticket_id):
                    if not isRunning:
                        raise ValueError("抢票结束")
                    if is_app_channel:
                        # 直接复用当前网页登录 Cookie 中的 token，无需单独抓取 App 登录态。
                        return create_ali_order(
                            ticket_type_id=ticket_id,
                            count=order_count,
                            purchaser_ids=purchaser_ids,
                            cookies=app_cookies,
                            timeout=_request.timeout,
                        )
                    timestamp = int(time.time())
                    n = string.ascii_letters + string.digits
                    nonce = ''.join(secrets.choice(n) for i in range(32))
                    sign = hashlib.md5(f"2x052A0A1u222{timestamp}{nonce}{ticket_id}2sFRs".encode('utf-8')).hexdigest()
                    url = (f"https://www.allcpp.cn/allcpp/ticket/buyTicketWeixin.do?ticketTypeId={ticket_id}"
                           f"&count={len(people_cur)}&nonce={nonce}&timeStamp={timestamp}&sign={sign}&payType=0&"
                           f"purchaserIds={purchaser_ids}")
                    # 并发模式下每个线程独立请求，避免共享 Session 的线程竞争
                    if concurrency <= 1:
                        return _request.post(url=url).json()
                    hdrs = dict(_request.headers)
                    hdrs["cookie"] = _request.get_cookies_str()
                    return requests.post(url=url, headers=hdrs, timeout=_request.timeout).json()

                # 单票种一轮抢票：并发发出 concurrency 个请求，任一成功即返回成功结果
                def attempt_ticket(ticket_id):
                    if concurrency <= 1:
                        return single_request(ticket_id)
                    with ThreadPoolExecutor(max_workers=concurrency) as executor:
                        futures = [executor.submit(single_request, ticket_id) for _ in range(concurrency)]
                        ret = None
                        for future in as_completed(futures):
                            ret = future.result()
                            if ret.get("isSuccess"):
                                return ret
                        return ret

                # 一轮：对每个未抢到的票种各发起一轮请求（已成功的票种跳过，不再发请求）
                def try_refresh_login(reason):
                    """检测到登录态失效时自动重新登录，60 秒内最多触发一次。"""
                    nonlocal last_login_refresh
                    if time.time() - last_login_refresh < 60:
                        return
                    last_login_refresh = time.time()
                    logger.info(f"检测到登录态失效（{reason}），自动重新登录...")
                    try:
                        new_cookies = global_cookieManager.refreshToken()
                        if new_cookies:
                            main_request.refresh_cookies()
                            logger.info("自动重新登录成功，登录态已更新")
                        else:
                            logger.warning("自动重新登录失败（无 token 返回），请检查保存的账号密码")
                    except Exception as e:
                        logger.warning(f"自动重新登录异常: {e}")

                remaining = [t for t in ticket_ids if t not in succeeded]
                if not remaining:
                    break
                logger.info(f"1）发起抢票请求，剩余票种={','.join(remaining)}（已成功: {','.join(succeeded) if succeeded else '无'}），渠道={'App/支付宝' if is_app_channel else '网页/微信'}")
                new_successes = []
                failure_details = []
                left_time_str = "无限" if mode == 0 else left_time
                for tid in remaining:
                    try:
                        request_result = attempt_ticket(tid)
                    except Exception as tid_error:
                        status = getattr(getattr(tid_error, "response", None), "status_code", None)
                        if status in (401, 403):
                            try_refresh_login(f"HTTP {status}")
                        logger.warning(f"票种 {tid} 本轮请求异常: {tid_error}")
                        failure_details.append(f"票种{tid}: 请求异常 {type(tid_error).__name__}")
                        continue
                    errno = bool(request_result.get("isSuccess")) if request_result else False
                    logger.info(
                        f'票种 {tid} 状态码: {errno}({ERRNO_DICT.get(errno, "未知错误码")}), 请求体: {request_result} 剩余次数: {left_time_str}'
                    )
                    if errno:
                        succeeded.append(tid)
                        new_successes.append((tid, request_result))
                    else:
                        msg = ""
                        if isinstance(request_result, dict):
                            msg = str(request_result.get("message") or request_result.get("msg") or "")
                        if msg and any(k in msg for k in ("未登录", "请登录", "登录失效", "token失效", "token 失效")):
                            try_refresh_login(f"响应提示: {msg}")
                        failure_details.append(f"票种{tid}: 状态码 {errno} ({ERRNO_DICT.get(errno, '未知错误码')})")
                round_success = len(new_successes) > 0
                status_text = ""
                if succeeded:
                    status_text += f"已成功票种: {','.join(succeeded)}\n"
                if failure_details:
                    status_text += "\n".join(failure_details)
                yield [
                    gr.update(
                        value=withTimeString(
                            f"正在抢票，具体情况查看终端控制台。\n剩余次数: {left_time_str}\n{status_text}"),
                        visible=True,
                    ),
                    gr.update(visible=True),
                    gr.update()]
                first_success = round_success and len(succeeded) == len(new_successes)
                if round_success:
                    if is_app_channel:
                        # App 支付宝下单返回 orderInfo，而不是微信 code；
                        # 不在网页端生成无效二维码，提示订单号并到 App/支付宝完成付款。
                        order_lines = []
                        for tid, result in new_successes:
                            out_trade_no = result.get("outTradeNo")
                            if not out_trade_no:
                                out_trade_no = (result.get("result") or {}).get("outTradeNo")
                            order_lines.append(f"票种 {tid} → 订单号 {out_trade_no}")
                            logger.info(f"2）App 渠道下单成功，票种 {tid}，订单号: {out_trade_no}")
                        yield [
                            gr.update(
                                value=withTimeString(
                                    "App 渠道下单成功！\n" + "\n".join(order_lines) + "\n"
                                    "请在订单支付时限内前往 CPP App“我的订单”使用支付宝付款。"),
                                visible=True,
                            ),
                            gr.update(visible=False),
                            gr.update(visible=False),
                        ]
                    else:
                        logger.info(f"2）扫码支付")
                        qr_gen = qrcode.QRCode()
                        qr_gen.add_data(new_successes[0][1]['result']['code'])
                        qr_gen.make(fit=True)
                        qr_gen_image = qr_gen.make_image()
                        yield [
                            gr.update(value=withTimeString("生成付款二维码（仅展示第一个成功票种）"), visible=True),
                            gr.update(visible=False),
                            gr.update(value=qr_gen_image.get_image(), visible=True)
                        ]
                    if first_success:
                        pushplusToken = configDB.get("pushplusToken")
                        if pushplusToken is not None and pushplusToken != "":
                            PushPlusUtil.send_message(pushplusToken, "抢票成功", "付款吧")
                        serverchanKey = configDB.get("serverchanKey")
                        if serverchanKey is not None and serverchanKey != "":
                            ServerChanUtil.send_message(serverchanKey, "抢票成功", "付款吧")

                    # 全部票种都已抢到才算结束
                    if set(ticket_ids) <= set(succeeded):
                        if audio_path is not None and audio_path != "":
                            def play_sound_in_loop(file_path):
                                while True:
                                    try:
                                        playsound(file_path)
                                    except Exception as e:
                                        logger.info(f"播放音乐失败: {e}")
                                    time.sleep(1)

                            yield [
                                gr.update(value="开始放歌, 暂未实现关闭音乐功能，想关闭音乐请重启程序", visible=True),
                                gr.update(visible=False),
                                gr.update()
                            ]
                            play_sound_in_loop(os.path.normpath(audio_path))
                        break
                if mode == 1:
                    left_time -= 1
                    if left_time <= 0:
                        break
            except JSONDecodeError as e:
                logger.error(f"配置文件格式错误: {e}")
                return [
                    gr.update(value=withTimeString("配置文件格式错误"), visible=True),
                    gr.update(visible=True),
                    gr.update()
                ]
            except ValueError as e:
                logger.info(f"{e}")
                yield [
                    gr.update(value=withTimeString(f"有错误，具体查看控制台日志\n\n当前错误 {e}"), visible=True),
                    gr.update(visible=True),
                    gr.update()
                ]
            except HTTPError as e:
                logger.error(f"请求错误: {e}")
                yield [
                    gr.update(value=withTimeString(f"有错误，具体查看控制台日志\n\n当前错误 {e}"), visible=True),
                    gr.update(visible=True),
                    gr.update()

                ]
            except Exception as e:
                logger.exception(e)
                yield [
                    gr.update(value=withTimeString(f"有错误，具体查看控制台日志\n\n当前错误 {e}"), visible=True),
                    gr.update(visible=True),
                    gr.update()
                ]
            finally:
                # 成功后无需再等下一轮间隔；失败则按配置间隔重试
                if not round_success:
                    time.sleep(interval / 1000.0)

        yield [
            gr.update(value="抢票结束", visible=True),
            gr.update(visible=False),  # 当设置play_sound_process,应该有提示声音
            gr.update()
        ]

    mode_ui.change(
        fn=lambda x: gr.update(visible=True)
        if x == 1
        else gr.update(visible=False),
        inputs=[mode_ui],
        outputs=total_attempts_ui,
    )
    channel_ui.change(
        fn=lambda x: gr.update(visible=x == 1),
        inputs=[channel_ui],
        outputs=app_count_ui,
    )
    with gr.Row():
        go_btn = gr.Button("开始抢票")
        stop_btn = gr.Button("停止", visible=False)

    with gr.Row():
        go_ui = gr.Textbox(
            info="此窗口为临时输出，具体请见控制台",
            label="输出信息",
            interactive=False,
            visible=False,
            show_copy_button=True,
            max_lines=10,

        )
        qr_image = gr.Image(label="支付二维码（网页渠道为微信扫码；App 渠道请前往 App 付款）",
                            visible=False, elem_classes="pay_qrcode")

    time_tmp = gr.Textbox(visible=False)

    go_btn.click(
        fn=None,
        inputs=None,
        outputs=time_tmp,
        js='(x) => document.getElementById("datetime").value',
    )

    def stop():
        nonlocal isRunning
        isRunning = False

    go_btn.click(
        fn=start_go,
        inputs=[ticket_ui, time_tmp, interval_ui, mode_ui,
                total_attempts_ui, audio_path_ui, concurrency_ui,
                channel_ui, app_count_ui],
        outputs=[go_ui, stop_btn, qr_image],
    )
    stop_btn.click(
        fn=stop,
        inputs=None,
        outputs=None,
    )
