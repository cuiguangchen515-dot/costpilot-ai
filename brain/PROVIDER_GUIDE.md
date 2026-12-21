# Provider 扩展与密钥边界

官方实现只有 DeepSeek 和离线 Mock。扩展由社区自行维护。应用只信任本地用户输入、工具清单和核心校验结果。模型响应按不可信数据处理。

1. 在 providers 下实现 Provider 协议，提供 name、model 和 complete(text, action, correction)。text 是用户各轮原文组成的 JSON 字符串数组。action 由本地控制，correction 是上一轮的安全错误码。提示和工具从 prompt 及 functions 获取，不附答案、原生文件、报价表或其他用户历史。
2. 在适配器内把供应商协议转换为一个 choices[0].message.tool_calls 的 function 调用。function.name 限定为四个工具，function.arguments 为 JSON 对象字符串。可以改用 content 中的严格 JSON 文本 {"status":"UNSUPPORTED"} 或 {"status":"NEEDS_INPUT","missing":["id"]}。一次只接收一个动作。使用 strict 拒绝重复键和非有限量。供应商错误转换为 Failure 的固定错误码。不要把上游正文、HTTP 头或密钥写入异常。
3. 通过 BACKENDS 登记工厂，受信调用者创建实例后注入 Dispatcher.ask。命令行联网验收固定 DeepSeek，登记扩展不会打开新开关。不可直接调用底层生成函数。错误的模型结构最多三次尝试，记录次数、错误码、计时与可用 token 统计。真实缺参和超范围不做盲重试。认证、网络错误立即停止当前联网批次。
4. 先用模拟传输测试成功、错参、重复键、多工具、越权、断网、缺少密钥和响应含凭据的情形。不要把测试 Key 或真实 Key 放到示例、前端、日志、命令行或仓库。仅给已获授权的固定 HTTPS 目标发请求，校验证书，不接受模型提供的 URL。

## 可选联网验收

示例和普通 ask 默认离线，无需账号或密钥。联网实测仅限本地授权环境，使用系统密钥管理器向进程注入 DEEPSEEK_API_KEY 和 DEEPSEEK_MODEL，密钥仅在请求授权头里使用。模型标识须为可公开的模型名。命令会按量计费，最多 10 题各 3 次。只有在另行启动联网验收后才执行下行。

```sh
python -B brain/main.py live-acceptance --allow-paid-deepseek
```

可选 --rates 指向本地 JSON，字段 prompt_cache_hit_tokens、prompt_cache_miss_tokens、completion_tokens 均为每百万 token 的人民币单价。缺价格、缺统计或缓存和输入数量不一致时 estimatedCNY 为 null。估算含格式重试，与材料核算分开。以实际账单为准。

输出 Muse_return_AI01_live.zip 仅含固定测试的参数、来源片段、脱敏调用摘要、用量和可算的费用、工程与校验清单。留在本地复核，严禁附加凭据或原始响应。LIVE_CALLS_MATCH_PENDING_DRC 表示模型调用与参数结果匹配，尚待嘉立创实测。离线回放器只接受 mock 包。
