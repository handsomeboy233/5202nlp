# Go8Team｜5 分钟单人英文讲稿

**上台直接打开第 1 页。** 英文段落是台词。中文是给主讲人的操作提示。第 4 页有两段可选台词，上台前按课堂实际进度选一段，把方括号替换成当天事实。

| 时间 | 老师要求 | 你在屏幕上做什么 |
| --- | --- | --- |
| 0:00–2:00 | Method | 第 1 页讲分工，第 2 页讲开发与验证。 |
| 2:00–3:00 | Mid-test results | 第 3 页指向六项交付和取消率的现场可讲例证。 |
| 3:00–4:00 | In-class test results | 第 4 页展示当天文件、截图或工作台实际进度，指明一项核验。 |
| 4:00–5:00 | Reflection | 第 5 页讲一次奏效的分工、一次漏检及下一步。 |

原稿按每分钟约 115–120 个英文词安排。第 4 页预留约 20 秒指向产物和切屏。填入较长的题名或文件名时可用口语简称。

## 1. How four agents share one task　0:00–1:00

*操作提示　直接说第一句。讲到两份图书馆通知时，指向并行分工。这个例子来自自拟彩排，角色职责由题面指定。*

I built a workbench where one person can give a four-role team a single brief. The lead decides which parts to delegate. In a newsroom rehearsal, two notices gave different closing times for a library. The reporter collected the facts while the fact-checker compared the notices. The editor reviewed the wording, and the editor-in-chief published the bulletin. Each role has its own conversation and files. Passing a document to another role means sharing a specific version with that recipient. I can follow progress in the group chat or answer a blocking question privately. The course runs used HKGAI or DeepSeek.

## 2. How I built and tested the workbench　1:00–2:00

*操作提示　这页说清开发顺序和一次真实失败。最后两句话是从方法切到中期结果的过渡。若进度慢，省略浏览器自动执行一句。*

I started with file tools and an isolated Docker environment for each role. Next I added a persistent task queue so the team could resume after a human reply. When I tested a new task, a reporter returned a draft as plain text. The queue emptied before the chief editor received it. I changed how the system handles that reply and replayed the recorded messages to verify that the parent resumed exactly once. I then added automatic execution in the browser. My tests cover two questions. Did the work reach the right agent? And does the final file actually meet the brief? Only the second check earns my acceptance.

## 3. All six mid-test outputs passed local review　2:00–3:00

*操作提示　可以停留在本页指最后一行，或切到预开的中期总览。25% 与 50% 是同一测试数据库取消前后两次观测，归档截图只显示前者。2:52 前切回当天结果。*

The course supplied two tasks in each of three settings. All six outputs passed local acceptance after review and, where needed, repairs. The newsroom check traced a six-credit claim back to the university sources. For the fund, I checked whether the allocations added up and whether the ten slides opened and advanced. Here is the software check I would highlight. The dashboard’s arithmetic passed, but the first version failed when I opened the page. After the fix, I cancelled one booking in the test database and refreshed. The cancellation rate moved from twenty-five to fifty percent. All nine dashboard check groups passed.

## 4. What the team produced in class　3:00–4:00

*操作提示　只选一种话术。先打开当天真实产物，用鼠标指到一个具体位置，读一条短证据。没有文件时展示当天会话最后状态。若尚无可核验内容，直接说“I have no completed output to verify yet.” 现场计时从打开题目起算并说明截止事件。切回反思页最晚 3:55。*

**已得到可检查的交付物时，读这一段。**

Today’s task asked for [deliverable] under one important constraint, [constraint]. I ran the [team] with [model]. After [minutes and seconds], I could open [file]. Here is the part that matters for this task. The brief says [short requirement]. In the output you can see [quote, number or behavior]. I checked it by [action]. The result was [observation]. [If applicable, state the remaining issue or the correction you requested.]

**上台时任务仍在运行、失败或只得到部分结果时，改读这一段。**

At the cutoff, the team had reached [observed stage] after [elapsed time]. Its last recorded action was [action]. I can show [saved excerpt or visible workbench status]. I checked [specific item] and observed [result]. The outstanding requirement is [missing item].

## 5. What still needs a human check　4:00–5:00

*操作提示　用这道自拟彩排说明问题。3 分 22 秒含人工复核和一次修订。最后一句说明可验证的下一步；5:00 之前停。*

The library rehearsal showed both the value and the limit of the team. The reporter and fact-checker helped resolve the conflicting notices. The first bulletin gave the correct closing time, but its body was only sixty-eight words. I asked for one revision. Three minutes and twenty-two seconds after opening the task, I checked the revised body myself. It contained one hundred and fifty-one words. Memory is another open question. A reporter can retrieve a verified lesson in a later session, but neither small comparison improved the whole-task pass rate. My next step is to check measurable requirements, such as word count, before release and repeat the evaluation on fresh tasks. Thank you.

## 单人现场顺序

1. **展示前**打开幻灯片、工作台和中期结果三个标签页。确认共享屏幕时能看到切页后的浏览器。按公告到教室，用自己的电脑加入共同的 Zoom。 [到场公告](https://canvas.ust.hk/courses/73253/discussion_topics/659506) · [工作台](http://127.0.0.1:17860/) · [中期结果](http://127.0.0.1:17860/midtest)
2. **第 3 组开始时留意题目链接。** Go8Team 排在第 6。老师按提前三个顺位发题。题目一到就记录时间，按实际题目选择团队和 DeepSeek 或 HKGAI，把原始要求与材料送入工作台并启动。课堂题使用给定资料。 [出场顺序](https://canvas.ust.hk/courses/73253/discussion_topics/659125) · [展示流程](https://canvas.ust.hk/courses/73253/discussion_topics/659120)
3. **轮到你之前**打开最新产物，找一个可检查的细节。例如核对指定数字、运行一个实际行为，或把一句事实与题面原文并排读。记下截止时刻、实际状态和你的观察，把短摘录或截图贴进第 4 页。需要澄清或修订时，把这一步计入耗时。
4. **第 3 分钟**屏幕上显示当天产物。点到证据所在位置，报一个观察结果，再切回第 5 页。5:00 结束，随后 30 秒是换场时间。

**排练提醒**　如果前两页超时，省略第 1 页的群聊例子和第 2 页浏览器自动执行的一句。保留第 3 页的人工验收口径和第 4 页的实际证据。
