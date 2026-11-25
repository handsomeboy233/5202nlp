# Git 服务真实传输验收

## 11 月 25 日模型工具调用与 GitHub 验收

DeepSeek Flash 在一次独立团队会话中发起本地提交和推送请求。操作员批准后，运行时将单个合成文件 `git-runtime-check.md` 推送至私有仓库，任务交付，共 4 次模型调用。独立读取 GitHub 后，提交、目录树和文件对象均与冻结预览一致。[验收分支](https://github.com/handsomeboy233/5202nlp/tree/runtime-git-e2e-20261125-092701) · [验收提交 d9e011c](https://github.com/handsomeboy233/5202nlp/commit/d9e011cefb991d43faa366678c57b11656158534)

当天随后补齐了网页工作台入口。另用 Chromium 建立全新团队，核对推送预览、点击批准，验证本地隔离 Git 接收仓库中的提交和文件内容，并确认任务交付。网页流程使用脚本化模型，不消耗课程 API 额度。[工作台操作说明](../chat_ui.md)

## 11 月 17 日单独验证传输服务

2026-11-17 17:08（UTC+8），用户填入本机私有token后，协调者核对已冻结的单文件预览并显式运行helper。它调用项目原有 `GitWorkspaceService.push`，未调用聊天插件执行这次传输，也未新增模型请求。

- 仓库：handsomeboy233/5202nlp（私有）。
- 隔离分支：[runtime-git-check-20261117](https://github.com/handsomeboy233/5202nlp/tree/runtime-git-check-20261117)。
- 冻结提交：[57b29353edad493a880b860b43f9b6401c451082](https://github.com/handsomeboy233/5202nlp/commit/57b29353edad493a880b860b43f9b6401c451082)。
- 仅含107字节的 `connection-check.md`，作者为明确的系统bot身份；不是学生成果或协作贡献证据。
- 真实push返回pushed，服务状态保存实际时间。随后用独立GitHub API读取远程分支及tree，提交、tree、单文件blob均与本地预览一致。
- 未force/delete/覆盖main；核验时main仍为85c525c。token只在宿主子进程环境使用，本机私有JSON保持Git忽略且权限600，未写入证据或仓库。

[机器可读核验记录](git_transport_check.json)记录来源哈希、实际push及远端结果，不含凭据。

范围：此次证明服务的真实提交传输和冻结目标有效，不冒充Agent自主发起的全链路live演示。审批暂停/精确恢复与Git工具编排已有离线回归；本次未重新运行六任务或新模型驱动团队。主代码仓库的日常同步仍是单独步骤。
