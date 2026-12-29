<p align="center"><img src="docs/assets/logo.svg" width="160" alt="PromptForge logo"></p>

# PromptForge AI 🔨

**一句话进去，一套能直接拍、机器验过的生产包出来。**

本地优先的 AI 视频工具箱：分镜生成器、角色定妆表、真实感与人像保脸层、
Agent Skill 安全体检，以及 40 个工具的 MCP 服务器。没有 API key 也能全程（三个 `atlas_*` 工具调用时会拉取 MiseAtlas 图库的公开索引）
离线工作；填上任意一家厂商的 key（Grok、OpenAI、Claude、Gemini、DeepSeek、
OpenRouter，或任意 OpenAI 兼容接口），同一套分镜会被该厂商的模型增强。
纯 Python 标准库，零依赖，两种模式都是。

[English](README.md) | **中文版**

![CI](https://github.com/lis022892-dot/misevane/actions/workflows/ci.yml/badge.svg)
[![PyPI](https://img.shields.io/pypi/v/promptforge-video)](https://pypi.org/project/promptforge-video/)
[![Python](https://img.shields.io/pypi/pyversions/promptforge-video)](https://pypi.org/project/promptforge-video/)
[![M8ven Verified](https://m8ven.ai/badge/mcp/lis022892-dot-misevane-cgde4q?v=558106ff8baee0933ab019c5055f6489&variant=verified)](https://m8ven.ai/mcp/lis022892-dot-misevane)

> **Forge 系列** —— 分镜做完之后，用 [ClipForge](https://github.com/lis022892-dot/clipforge) 把长视频切片。

<p align="center"><img src="docs/assets/demo.svg" width="880" alt="终端演示：promptforge auto 一句话生成生产包，每镜提示词 lint 18/18"></p>

*v2.8.0 真实输出，全程离线。也可以看 [52 秒演示视频](docs/demo/promptforge-demo.mp4)，
或[在浏览器里试 PromptForge Studio](https://lis022892-dot.github.io/promptforge-studio/)——
不用安装、不用 key、全程本地运行。*

## 快速上手

```bash
pip install promptforge-video

promptforge auto "a girl cycles along the sea in Japan at dusk"
```

一条命令在 `./promptforge-package/` 写出完整生产包：分镜表
（`storyboard.md/json`）、逐镜提示词（`shots/shot-*.txt`，每镜 lint 18/18）、
构图卡、音频计划、剪辑决策表、帧 QC 清单、预览页与分享卡，以及记录每个
分数和已知短板的 `MANIFEST.md`。确定性输出：同一句话永远产出字节一致的文件。

```bash
promptforge storyboard "一只小羊在海边看日落的治愈日常" --seconds 25 --shots 5
promptforge character "Mooncurl" "cream-yellow lamb, two moon curls" "mint pajamas"
promptforge check-skill ~/.claude/skills/some-skill-you-downloaded   # 装别人技能前先体检
promptforge fix-prompt "epic cinematic 4K video of a cat chef"      # 2/18 → 18/18
promptforge eval                                                     # 136 条回归用例
```

## 能做什么

| 层 | 内容 |
|---|---|
| 🎬 **分镜** | 一句话 → 分镜表：画面/负面提示词、运镜、时间戳、音乐方向、英文旁白。32 个双语题材包、平台预设（抖音/TikTok/YouTube/B站/方屏）、10 个故事节拍，导出 Markdown / JSON / SRT / CSV。 |
| 🔒 **连续性锁** | 素材只编号一次（`@C01` 角色、`S01` 场景、`P01` 道具）；每镜带 50% **动作切点**与**起止状态链**，镜头边界是具名快照（`SNAP-NN`）——连续性是可核查的契约，不是感觉。续拍逐字继承锁定。 |
| 🧍 **角色与人像** | 三段式身份锁（令牌+继承清单+不继承清单）加**动作签名**——角色独有的动法。人像层（v2.7）防换脸：参考图冲突 lint、不规则眨眼表、眼→头→发丝滞后链、动态负面词。 |
| 🪞 **真实感** | 八个真实活动流程包（美妆、烹饪、饮品、手作……）写清真实流程怎么走；假感筛查给提示词打 0–100 分并自动修复。假来自太完美，不是太有瑕疵。 |
| 🎥 **电影感提示词** | 五段式模型就绪提示词（Seedance / Kling / Veo / Sora / Runway），真实摄影机/镜头锚定、逐秒节拍；`lint-prompt` 用 18 项清单给任意提示词打分。方言校验按各模型公开上限精确警告，绝不静默改写。 |
| ⏱️ **动效与代码动画** | 量化时序：四种动效人格、缓动/弹簧表、迪士尼量化 lint（v2.1）；代码动画层（v2.8）：Manim 式 rate 函数、精确落点的数字补间、编排组合子，导出 Remotion / Manim / GIF。 |
| 🛡️ **技能安全体检** | 扫描 `SKILL.md` 里的硬编码密钥、破坏性命令、管道装脚本、提示词注入、隐藏 Unicode、未锁定下载。0–100 分、A–F 等级、SARIF 输出。**只读，永不执行被检技能。** 自检 100/100。 |
| 🔌 **MCP 服务器** | **40 个工具**，stdio JSON-RPC，Claude Code / Cursor / VS Code 即插即用，含 MiseAtlas 图库桥（`atlas_search` / `atlas_random_recipe` / `atlas_build_prompt`，姿势/服装/人像/饰品参考库实时索引），安装片段见下，完整表见 [docs/MCP.md](docs/MCP.md)。 |
| 🤖 **可选大模型增强** | `--provider grok\|openai\|claude\|gemini\|deepseek\|openrouter\|custom\|auto`。key 只从环境变量读、永不打印；无 key 或接口报错自动回退本地结果并明说。 |
| ✅ **生产护栏** | 成本守卫（重抽缓冲+审批阈值）、素材授权台账、分段检查点 SHA-256 续跑、编译干跑门、帧 QC 裁决、WhisperX 词级字幕。 |

完整命令参考：[docs/USAGE.md](docs/USAGE.md) · 配方：
[docs/COOKBOOK.md](docs/COOKBOOK.md) · 版本历史：[CHANGELOG.md](CHANGELOG.md)。

## 用 PromptForge 拍出的片子

真实成片：一句话进去，分镜和逐镜提示词出来，生成、剪辑、验收全走 Forge
流水线。完整案例库：**[PromptForge Studio 案例库](https://lis022892-dot.github.io/promptforge-studio/#showcase)**。

| 片子 | 一句话想法 | 实测证据 |
|---|---|---|
| 黄昏海边骑行（20 秒） | 男孩骑车载女孩沿海骑行，咖啡桌边两只手差一点碰到 | 两段以 50% 动作切点拼接，切点偏差 **0 帧**，−14.24 LUFS / TP −1.48 |
| 西藏女孩纪录片（15 秒竖屏） | 观察式纪录片：西藏田野录音师，@C01 身份锁 | 转头、低头、手过脸全程同一张脸；切点偏差 **0 帧**，−13.92 LUFS |
| 海边骑行·动漫版（17.9 秒） | 动漫男孩骑车载女孩沿日本海边骑行，夏日 | 自行车机械逐帧核对正确，结尾精美特写，1920×1080 |

## MCP 安装

用 `uvx` 免安装——服务器就是 PyPI 上的
[`promptforge-video`](https://pypi.org/project/promptforge-video/)，以 `mcp`
参数启动：

**Claude Code**

```bash
claude mcp add promptforge -- uvx promptforge-video mcp
```

**Cursor**（`.cursor/mcp.json`）/ **Claude Desktop**（`claude_desktop_config.json`）

```json
{
  "mcpServers": {
    "promptforge": { "command": "uvx", "args": ["promptforge-video", "mcp"] }
  }
}
```

**VS Code**（`.vscode/mcp.json`——注意顶层键是 `servers`）

```json
{
  "servers": {
    "promptforge": { "command": "uvx", "args": ["promptforge-video", "mcp"], "type": "stdio" }
  }
}
```

已 `pip install` 的把 `uvx promptforge-video` 换成 `promptforge`。厂商 key
从服务器进程环境变量读，可加 `env` 块（如 `"env": { "XAI_API_KEY": "…" }`），
真实 key 不要提交进仓库。40 个工具全表与调试方法见 [docs/MCP.md](docs/MCP.md)。

## 作为 Agent Skill 使用

```bash
/plugin marketplace add lis022892-dot/misevane   # 在 Claude Code 里
/plugin install misevane@misevane
```

或把 `skills/promptforge/` 复制到宿主的技能目录。技能会教 agent 上面全部
命令（和 key 安全规矩：只从环境变量读，永不经聊天传递）。

## 安全与合规

只做防御与创作工具：生成提示词、*检测*风险模式。不抓取、不自动化账号、
不刷互动、不克隆声音/人脸、不绕过任何平台规则。见 [SECURITY.md](SECURITY.md)。
全部示例内容为原创。

## 路线图

已发布历史见 [CHANGELOG.md](CHANGELOG.md)；后续待办见
[docs/ROADMAP.md](docs/ROADMAP.md)。当前版本：**2.10.0**。

## 参与贡献

见 [CONTRIBUTING.md](CONTRIBUTING.md)。推送前跑测试（v2.8.0：929 个测试 +
136 条 eval 用例）：

```bash
python -m pytest tests/ -q
promptforge eval
```

## 许可证

MIT © 2026 PromptForge Contributors
