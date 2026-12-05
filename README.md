8<div align="center">
  <a href="https://github.com/mikumifa/cppTickerBuy" target="_blank">
    <img width="160" src="icon.ico" alt="logo">
  </a>
  <h1 id="koishi">cppTickerBuy</h1>

![GitHub all releases](https://img.shields.io/github/downloads/mikumifa/cppTickerBuy/total)
![GitHub release (with filter)](https://img.shields.io/github/v/release/mikumifa/cppTickerBuy)
![GitHub issues](https://img.shields.io/github/issues/mikumifa/cppTickerBuy)
![GitHub Repo stars](https://img.shields.io/github/stars/mikumifa/cppTickerBuy)

</div>

开源免费，简单易用，图形界面, 速度极快的CPP抢票辅助工具


## 快速安装

Windows 下载最新的release文件 (cppTickerBuy.zip) [下载链接](https://github.com/mikumifa/cppTickerBuy/releases)
> **NOTE**
>
> 如果你对Github一点也不了解, 不知道在哪下载
>
> 这里有一份小白指南 [点我前往小白指南](https://github.com/mikumifa/biliTickerBuy/wiki/%E5%B0%8F%E7%99%BD%E4%B8%8B%E8%BD%BD%E6%8C%87%E5%8D%97)

## 使用说明书
重构了UI，启动终端第一行会显示

```
Running on local URL:  http://127.0.0.1:xxx
```

访问对应的网址即可

使用源码手动启动 `main.py` 时可带有如下参数：

- `--share` 选择是否创建sharelink，需传入布尔值 `True/False` ，默认为 `False`

### 购票渠道

- **网页（微信支付）**：原有下单方式，需要选择实名人，成功后展示微信支付二维码。
- **App（支付宝）**：使用 App 端签名调用支付宝下单接口，复用当前登录 Cookie 中的 `token`，无需额外抓取 App 登录态。成功后会返回订单号，请在支付时限内前往 CPP App 的“我的订单”付款。
  - 无需实名的展会：在“配置”页勾选“允许空购票人”，生成 `people_cur` 为空的配置，再在“抢票”页设置 App 购票数量。
  - 需要实名的展会：照常选择购票人，App 渠道会将其 ID 以逗号连接后传入。
  - `timeStamp` 使用 13 位毫秒时间戳且有效期较短，请确保系统时间准确；签名实现见 `util/AppTicket.py`。

说明书暂时没时间写，用以前的项目代替一下
[点我前往更加详细的使用说明书](https://github.com/mikumifa/biliTickerBuy/wiki/%E6%8A%A2%E7%A5%A8%E8%AF%B4%E6%98%8E)


## 项目问题

程序使用问题： [点此链接前往discussions](https://github.com/mikumifa/cppTickerBuy/discussions)

反馈程序BUG或者提新功能建议： [点此链接向项目提出反馈BUG](https://github.com/mikumifa/cppTickerBuy/issues/new/choose)

## 其他可用脚本

| 链接                                                      | 主要特色               |
| --------------------------------------------------------- | ---------------------- |
| https://github.com/Koileo/ticket_for_allcpp | 能同时开多张票               |



## 项目贡献者

<!-- readme: collaborators,contributors -start -->
<table>
	<tbody>
		<tr>
            <td align="center">
                <a href="https://github.com/mikumifa">
                    <img src="https://avatars.githubusercontent.com/u/99951454?v=4" width="100;" alt="mikumifa"/>
                    <br />
                    <sub><b>mikumifa</b></sub>
                </a>
            </td>
            <td align="center">
                <a href="https://github.com/WittF">
                    <img src="https://avatars.githubusercontent.com/u/108567138?v=4" width="100;" alt="WittF"/>
                    <br />
                    <sub><b>W1ttF</b></sub>
                </a>
            </td>
		</tr>
	<tbody>
</table>
<!-- readme: collaborators,contributors -end -->


## Star History

[![Star History Chart](https://api.star-history.com/svg?repos=mikumifa/cppTickerBuy&type=Date)](https://star-history.com/#mikumifa/cppTickerBuy&Date)

## 免责声明

详见[MIT License](./LICENSE)，切勿进行盈利，所造成的后果与本人无关。

