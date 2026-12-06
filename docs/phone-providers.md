# 接码平台兼容说明

凭证刷新页的长效手机池只管理用户**已经拥有**的号码和订单：校验平台连接、同步活跃订单、读取新短信、手动填写验证码，以及把号码与刷新账号建立 1 对 1 关系或按空闲池顺序分配。**不在本项目内创建、批量购买、租用或续费任何第三方平台订单。**

---

## 平台支持矩阵

| 平台 | 默认兼容端点 | 已接入操作 | 明确边界（不做） |
| --- | --- | --- | --- |
| **HeroSMS** | `https://hero-sms.com/stubs/handler_api.php` | `getBalance`、`getStatusV2`、`getActiveActivations(start, limit)`、`setStatus`（`3`/`6`/`8`） | 不调用 `getNumber`/`getNumberV2` 买号或租号接口 |
| **SMSBower** | `https://smsbower.page/stubs/handler_api.php` | `getBalance`、`getStatus`、`getActiveActivations(start, limit)`、`setStatus` | 不创建新订单或自动续费 |
| **自定义 API** | 用户自行配置 `http`/`https` GET URL | 按占位符请求并返回 4-8 位验证码提取 | 不托管第三方账户或扣费状态 |

---

## 1. HeroSMS

- 默认兼容端点：`https://hero-sms.com/stubs/handler_api.php`
- 官方文档：<https://hero-sms.com/api>
- 已接入操作：
  - `getBalance`：验证 API Key 并显示余额。
  - `getStatusV2`：按已有激活订单读取验证码。
  - `getActiveActivations(start, limit)`：按每页最多 100 条同步当前活跃订单，导入号码、订单 ID、服务、国家、运营商、费用、有效期和最近短信信息。
  - `setStatus`：管理已有订单，`3` 请求下一条短信、`6` 完成订单、`8` 取消订单。

HeroSMS 的官方文档同时提供 SMS-Activate 兼容接口和 REST API。当前使用兼容接口与“手机号 + 订单 ID”模型一一对应，不替用户发起购买或租号请求。

---

## 2. SMSBower

- 默认兼容端点：`https://smsbower.page/stubs/handler_api.php`
- 已接入操作：
  - `getBalance`：验证 API Key 并显示余额。
  - `getStatus`：按已有激活订单读取验证码。
  - `getActiveActivations(start, limit)`：同步当前活跃订单。
  - `setStatus`：兼容支持请求下一条短信、完成和取消已有订单。

SMSBower 兼容接口可能返回纯文本或 JSON，系统会统一识别 `BAD_KEY`、`No access`、余额不足、订单不存在、等待验证码与已收到验证码等状态，避免把订单号或手机号误识别为验证码。

---

## 3. 自定义 API

使用 GET 请求访问用户配置的 `http` 或 `https` 地址，支持以下占位符：

- `{phone}`：手机号
- `{email}` 或 `{account}`：当前绑定刷新账号的邮箱
- `{since}`：上一次查询时间
- `{ts}`：当前 Unix 时间戳

响应支持纯文本、JSON 对象或 JSON 数组，优先从键名包含 `code`、`otp`、`sms`、`message`、`content` 或 `text` 的字段中提取 4 到 8 位验证码。

---

## 4. 手机池字段与分配规则

| 字段 | 说明 |
| --- | --- |
| `手机号` | 需要接收短信验证码的号码 |
| `API Key` | HeroSMS / SMSBower 平台密钥，仅保存在当前浏览器工作区配置中 |
| `订单 ID` | 已有激活订单标识，同步活跃订单后自动填入 |
| `接口地址` | 可选；留空使用内置默认端点，仅有私有兼容地址时填写 |
| `服务 / 国家 / 运营商 / 费用 / 有效期` | 同步活跃订单时保留的只读元信息 |
| `最近短信` | 优先复用订单里的 `smsCode` / `smsText`，后续可点击该行「取码」拉取新短信 |
| `可继续收码` | 根据 `canGetAnotherSms` 等返回判断；不支持继续收码时隐藏「下一条」按钮 |

- **1 对 1 模式**：选中刷新队列中某个账号后保存手机号，建立专用绑定。
- **批量池模式**：导入号码进入空闲池，由刷新队列按顺序自动分配；已完成或已取消的订单不再分配。
