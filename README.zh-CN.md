# Agent Relay · 给 AI 定时任务加一道交付检查

[English](README.md) · Python 3.11 及以上 · MIT · 候选版

每天生成一份简报。主模型额度用完，可以交给备用模型。发出后如果没等到对方确认，直接重发可能让人收到两份。这个小工具把生成和投递分开处理。

## 本地试跑

在源码目录执行以下命令。示例只用虚构数据，无需账号。

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
agent-relay demo
printf '%s\n' '{"ready":true}' | agent-relay check --format json
python examples/quickstart.py
```

如果已下载 wheel，安装行可以换成 `python -m pip install --no-index --no-deps /实际目录/agent_relay_local-0.1.0rc1-py3-none-any.whl`。从源码构建需要 Hatchling。

演示的预期结果是两次生成尝试、一次模拟投递。模拟丢失确认后，再次提交仍显示 ambiguous，程序不会自动补发。

## 接入自己的任务

从 [示例](examples/quickstart.py) 开始，把两个函数替换成自己的模型调用。每个函数接收 prompt 和关键字参数 timeout，自行执行超时限制，成功时返回字符串。只把可以安全重复的操作放在生成阶段。

- 默认只尝试一次，不会切换。显式配置 fallbacks 后，备用模型也会收到完整提示词。
- 限流、连接问题和超时可按 attempts_per_provider 和 retry_delay 重试。额度不足、服务不可用会直接尝试下一个已配置的提供方。
- 认证、拒绝请求、未知异常和输出不合格都会停止。JSON 只接收对象，NDJSON 要求每个非空行都是对象。格式合格不能证明事实正确。
- 日志优先用 result.summary()。只有成功后才使用 result.output，正文保留在调用进程中。

## 处理投递回执

示例使用临时数据库。实际接入要在私有目录保留同一个 SQLite 文件，并为每次预期交付指定稳定编号，包含收件目标与周期。只有发送函数明确返回 True 才算确认。

| 状态 | 后续动作 |
| --- | --- |
| committed | 已确认，相同编号与正文再次提交不会重复发送 |
| conflict | 同一编号出现不同正文，先核对内容 |
| pending | 已登记，可能还在发送，或进程中断 |
| ambiguous | 无法确认结果，先去接收端核实 |

程序不会自动清掉未决回执。进程可能刚完成登记就崩溃，导致实际没发出。跨设备、分离的数据库或丢失数据库都无法保证全局只送一次。不要通过删除回执或随手换编号来重试。

[开发与测试](CONTRIBUTING.md) · [安全说明](SECURITY.md) · [许可证](LICENSE)
