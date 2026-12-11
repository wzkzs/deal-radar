# 用 Capy 免费模型，在一台无界面的 Linux 服务器上修好"羊毛雷达"的误报

> 作者：Jupiter（GitHub [@wzkzs](https://github.com/wzkzs)）· 2026-12-11
> 全程使用 Capy Free 计划 + 免费模型 Particle-1，没有花一分钱。

## 背景：羊毛雷达的误报问题

[羊毛雷达 Deal Radar](https://github.com/wzkzs/deal-radar) 是我做的一个小工具：收集各家 AI API、云主机、学生包的免费额度，定时去官方页面复查，判断优惠还在不在。

旧版 `check_deals.py` 的判断方式很粗暴：把整页 HTML 拿下来，只要正则匹配到 `discontinued`、`deprecated`、`has ended` 之类的词，就标成 ⚠️ warning。结果误报很多——这些词经常出现在 `<script>`、导航栏、页脚、Cookie 弹窗，或者页面里跟这个优惠毫无关系的博客摘要里。41 个优惠里有 8 个被标成 warning，其中大部分其实好好的。

这次我想看看：**不用自己写代码，只靠 Capy 的免费模型，能不能把这个问题修掉？**

## 第一步：注册 Capy（免费，不用绑卡）

1. 打开 <https://capy.ai/sign-up>，用邮箱注册，填邮件里的 6 位验证码。
2. 引导流程里选 "Just me"，模型订阅不用连，GitHub 可以先跳过，付费计划全部跳过。
3. 免费计划包含：完整的桌面端/网页端、3 个不限量 1M 上下文的免费模型、每月 100 次 PR Review 额度。

> 注意：Free 计划的 agent 跑在**你自己的机器上**，云端机器要付费。DeepSeek V4.1 Flash 和 GLM-5.3-Flash 只在 6 个国家"带广告免费"，**中国大陆/台湾用户请直接选 Particle-1**，全球免费、无广告。

## 第二步：没有图形界面？用 `capy dock`

我手边没有能装桌面端的电脑，只有一台 Linux 服务器（arm64，无图形界面）。Capy 提供了无界面版本 **Dock CLI**：

```bash
curl -fsSL https://downloads.capy.ai/stable/dock/install.sh | sh
export PATH="$HOME/.capy/bin:$PATH"
capy dock --dir ~/src        # 第一次运行会显示配对码
```

- 安装脚本**拒绝 root 运行**，用普通用户装。
- 第一次运行需要交互式终端，会输出一个链接和 `XXXX-XXXX` 格式的配对码，**5 分钟内有效**。
- 在浏览器打开 <https://capy.ai/settings/devices> → Pair a device，输入配对码，勾选 "This code is on a machine I am setting up right now"，点 Approve。
- 回到终端确认工作区（这里默认选中的是 **No**，要按 `y` 再回车）。
- 之后 token 存在 `~/.capy/dock`，再次运行 `capy dock` 不用重新配对；想常驻可以丢进 `tmux` 或 systemd。

`capy dock status` 能看到在线状态，`capy dock doctor` 可以做完整体检。

## 第三步：开一个 Thread，交给 Particle-1

在 capy.ai 新建 Thread：Machine 选自己的设备，模型选 **Particle-1 (Free)**，然后把需求写清楚。我用的 prompt：

```text
This repo is Deal Radar: check_deals.py flags a deal 'warning' when DEAD_WORDS
matches the raw HTML, which gives false positives. Improve it with standard library only:
1) strip <script>, <style>, <noscript>, nav/footer and tags; match only visible text;
2) only count a dead word within ~120 chars of the deal's own keywords (from name/provider);
3) keep the returned dict shape and add a 'dead_context' field with the matched snippet;
4) add tests/test_check.py with a true positive and two false positives; make
   `python3 -m unittest` pass. Commit on branch 'fewer-false-positives'.
```

Particle-1 做的事：

- 写了 `_TextExtractor`（基于标准库 `html.parser`），跳过 `script/style/noscript/nav/footer/header/template/svg`，块级元素之间补换行，避免单词粘连；
- `deal_keywords()` 从优惠名字和官网域名里提关键词，并过滤掉 `free`、`api`、`credits` 这类所有优惠都有的通用词；
- `find_dead_hits()` 只在关键词 120 字符范围内出现失效词时才算数，并返回 `dead_context` 片段，方便人工复核；
- `check()` 支持注入 `fetch_page`，测试不用联网；
- 写了 8 个单元测试，全部通过。

## 效果

用同一份 41 个优惠、同一时间跑新旧两版：

| 版本 | ✅ ok | ⚠️ warning | ❔ no_url |
|---|---|---|---|
| 旧版（匹配整页 HTML） | 28 | 8 | 5 |
| 新版（Capy 改过） | 33 | 3 | 5 |

warning 从 8 个降到 3 个，剩下 3 个都附带了上下文片段，一眼就能判断是不是真失效。

## 踩过的坑（省你半小时）

1. **项目绑定需要 GitHub remote。** 本地 `git init` 的仓库没有 remote，Capy 会提示 "No GitHub remote"，无法创建 Project。可以直接在 prompt 里写明路径让它在 `~/src/xxx` 里干活，但更推荐先 `git remote add origin ...`。
2. **先配好 git 身份。** 机器上没设 `user.name/user.email` 时，agent 的 `git commit` 会以 exit 128 失败，然后它会反复排查、浪费上下文。开 Thread 前先跑：
   ```bash
   git config --global user.name "你的名字"
   git config --global user.email "you@example.com"
   ```
3. **第一条消息有时没被读到。** 我第一次发完 prompt，它回复"没看到请求"，再发一句"请执行上面的需求"就开始干活了。
4. **dock 掉线不会丢活。** 中途机器断线一分钟，重启 `capy dock` 后 Thread 自动接着跑。
5. **小心误点云机器。** Free 计划点到 Cloud machine 会弹出"需要额度或付费计划"，关掉就行，不会扣钱。

## 总结

一台无界面的 arm64 Linux + Capy Free + Particle-1，大约 20 分钟就把一个真实项目的误报率砍掉了一大半，还顺手补上了测试。对没有 Mac、也不想付费的开发者来说，`capy dock` 是目前最省事的入门方式。

代码改动见本仓库 `fewer-false-positives` 分支 / 对应的 PR。
