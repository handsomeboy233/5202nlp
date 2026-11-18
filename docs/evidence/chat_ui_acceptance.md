# 对话工作台验收

2026-11-18，新增本地网页入口，复用TeamRuntime，不修改旧课程/评测会话。

- `NLP_UI_TESTS=1 uv run pytest -q`：242 passed、7 skipped（Docker opt-in）。新增14项HTTP集成与1项实际Chromium只读渲染回归；后者用离线fixture，不请求模型。默认未设NLP_UI_TESTS时该用例也跳过。ruff、JS语法及wheel资产字节核对通过。
- 覆盖自由任务/代码围栏保存、续问实际排队、修订和累计预算、并发锁、HITL精确回复/审批、私聊投影、文件路径/软链接与请求来源检查。
- 渲染回归检查两条fixture回复各出现一次、预算2/4、批次结束不冒充任务完成，页面加载后请求仍2。
- 真实DeepSeek Flash2次，prompt4848/completion10/total4858、unknown0；收到首条回复与私聊续问回复，私聊未出现在群组。网页多次加载及后台服务重启后预算仍2，没有自动调用；未新增HKGAI调用。
- [桌面1440×1000](chat-ui-desktop.png)与[手机390×844](chat-ui-mobile.png)是实际页面对真实测试会话的本地渲染截图，已审阅；并非虚构对话或示意图。

[机器可读证据及源哈希](chat_ui_acceptance.json)。浏览器控制服务暂不可用，因此不声称所有按钮已完成鼠标键盘手动遍历；依据是HTTP集成、只读DOM渲染与截图审阅。此UI验收不并入原六任务完成率。
