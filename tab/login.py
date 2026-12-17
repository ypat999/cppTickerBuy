import gradio as gr
from loguru import logger

from config import main_request, configDB, global_cookieManager
from util.KVDatabase import KVDatabase

names = []


@logger.catch
def login_tab():
    gr.Markdown("""
> **补充**
>
> 在这里，你可以
> 1. 去更改账号，
> 2. 查看当前程序正在使用哪个账号
> 3. 使用配置文件切换到另一个账号
>
""")
    with gr.Row():
        username_ui = gr.Text(
            main_request.get_request_name(),
            label="账号名称",
            interactive=False,
            info="当前账号的名称",
        )
        gr_file_ui = gr.File(label="当前登录信息文件",
                             value=configDB.get("cookie_path"))
    gr.Markdown("""🏵️ 登录

    > 点击登录会使用下方保存的账号密码请求登录（不再在终端输入）。
    > 请先在下方填写账号密码。
    > 请不要一个程序打开多次
    > 如果这些程序都是同一个文件打开的，当你修改其中这个程序的账号时候，也会影响其他程序""")
    info_ui = gr.TextArea(
        info="此窗口为输出信息", label="输出信息", interactive=False
    )
    with gr.Row():
        upload_ui = gr.UploadButton(label="导入")
        add_btn = gr.Button("登录")

        def upload_file(filepath):
            main_request.cookieManager.db.delete("cookie")
            yield ["已经注销，请选择登录信息文件", gr.update(), gr.update()]
            try:
                configDB.insert("cookie_path", filepath)
                global_cookieManager.db = KVDatabase(filepath)
                main_request.refresh_cookies()
                name = main_request.get_request_name()
                yield [gr.update(value="导入成功"), gr.update(value=name), gr.update(value=configDB.get("cookie_path"))]
            except Exception:
                name = main_request.get_request_name()
                yield ["登录出现错误", gr.update(value=name), gr.update(value=configDB.get("cookie_path"))]

        upload_ui.upload(upload_file, [upload_ui], [info_ui, username_ui, gr_file_ui])

        def add():
            main_request.cookieManager.db.delete("cookie")
            yield ["已经注销，使用下方保存的账号密码登录", gr.update(value="未登录"),
                   gr.update(value=configDB.get("cookie_path"))]
            try:
                main_request.cookieManager.get_cookies_str_force()
                main_request.refresh_cookies()
                name = main_request.get_request_name()
                yield [f"登录成功", gr.update(value=name), gr.update(value=configDB.get("cookie_path"))]
            except Exception as e:
                name = main_request.get_request_name()
                yield [f"登录出现错误: {e}", gr.update(value=name), gr.update(value=configDB.get("cookie_path"))]

        add_btn.click(
            fn=add,
            inputs=None,
            outputs=[info_ui, username_ui, gr_file_ui]
        )
    gr.Markdown(
        """
        🔑 保存账号密码（供抢票开抢前 30 秒自动刷新登录）
        > 控制台登录成功后账号密码会自动保存；也可在此手动填写。
        > 未保存时开抢前不会自动刷新登录。
        """)
    with gr.Row():
        phone_saved_ui = gr.Textbox(
            value=global_cookieManager.get_config_value("phone") or "",
            label="账号（手机号）",
            interactive=True,
        )
        password_saved_ui = gr.Textbox(
            value=global_cookieManager.get_config_value("password") or "",
            label="密码",
            type="password",
            interactive=True,
        )

        def save_phone(x):
            global_cookieManager.set_config_value("phone", x)

        def save_password(x):
            global_cookieManager.set_config_value("password", x)

        phone_saved_ui.change(fn=save_phone, inputs=phone_saved_ui)
        password_saved_ui.change(fn=save_password, inputs=password_saved_ui)
    gr.Markdown(
        """
        🗨️ 抢票成功提醒
        > 你需要去对应的网站获取key或token，然后填入下面的输入框  
        > [Server酱](https://sct.ftqq.com/sendkey) | [pushplus](https://www.pushplus.plus/uc.html)  
        > 留空以不启用提醒功能  
        """)
    with gr.Row():
        serverchan_ui = gr.Textbox(
            value=configDB.get("serverchanKey") if configDB.get("serverchanKey") is not None else "",
            label="Server酱的SendKey",
            interactive=True,
            info="https://sct.ftqq.com/",
        )

        pushplus_ui = gr.Textbox(
            value=configDB.get("pushplusToken") if configDB.get("pushplusToken") is not None else "",
            label="PushPlus的Token",
            interactive=True,
            info="https://www.pushplus.plus/"
        )

        def inner_input_serverchan(x):
            return configDB.insert("serverchanKey", x)        
        def inner_input_pushplus(x):
            return configDB.insert("pushplusToken", x)

        serverchan_ui.change(fn=inner_input_serverchan, inputs=serverchan_ui)

        pushplus_ui.change(fn=inner_input_pushplus, inputs=pushplus_ui)
