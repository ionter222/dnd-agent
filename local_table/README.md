# 夜航团桌

在本地浏览器中主持单人 D&D 战役。网页 DM 和 MCP 客户端共用同一个 SQLite 战役库。支持 Python 3.10+，无需 npm 或云端账号系统。使用云模型时需要自备支持工具调用的 OpenAI 兼容 Chat Completions API；也可以连接本机模型。

## 启动

在完整项目根目录运行：

```sh
python local_table/app.py
```

打开 http://127.0.0.1:8765 。可用 `--port 8770` 更换端口。Windows 可用 `py -3` 代替 `python`。

1. 点 **模型设置**，填入 API Base URL、模型 ID、密钥。本地免鉴权服务的密钥可留空。也可在启动前设置 `DND_BASE_URL`、`DND_MODEL`、`DND_API_KEY`。网页输入的密钥只在服务内存里保存。
2. 点 **新战役**，选择经典 DM 或仓库内的五种人格。点 **车卡** 填入角色名、职业、生命、护甲和六项属性。
3. 点 **导入规则 / 剧本**，选择规则、模组或世界观。支持 UTF-8 Markdown、TXT 和文字版 PDF，每份上限 16 MiB。PDF 需要系统的 pdftotext，或运行 `python -m pip install pypdf`。同名资料覆盖旧文本。DM 可以检索片段及页码，首次行动可明确指定剧本和开场场景。
4. 输入行动。例如「调查矿坑入口，先查模组。遭遇守卫时把双方放到地图上，画出矿车与掩体」。DM 可掷骰、建 NPC 卡、建立遭遇、标地形、移动、推进回合及修改 HP。每格 5 尺；图例列出单位、HP、格坐标和当前行动者。地形用于表示位置，目前未自动裁定视线或通行。
5. 重新启动服务并选择原战役，即可接续对话、当前场景、待玩家选择的问题和战斗。云端请求会包含角色、近期对话、当前战况及检索命中的资料。遇到 API 错误，本轮未完成的状态修改回滚。

默认数据在个人目录下的 `.dnd-agent/table.sqlite`。关停服务后复制此文件即可备份。设置 `DND_TABLE_HOME` 可换目录，网页与 harness 应使用同一位置。原 OpenCode 项目的 JSON 文件仍由原版技能管理；新桌使用独立存档。

## Harness

下列命令输出包含本机 Python 与脚本绝对路径的配置片段。将内容合并至客户端已有配置即可。所有客户端都通过 stdio 使用同一组工具，无需在桥接配置中填写模型密钥。

| 客户端 | 生成配置 | 放置位置 |
| --- | --- | --- |
| Codex | `python local_table/bridge.py config codex` | Codex 的 config.toml |
| DeepSeek Harness (dsh) | `python local_table/bridge.py config dsh` | 将列表中的 dsh-mcp-client 插件条目追加到所用 profile 的插件列表（JSON 也是 YAML 的合法表示） |
| Google Antigravity | `python local_table/bridge.py config antigravity` | MCP Servers 中打开配置文件，合并 mcpServers |
| OpenCode | `python local_table/bridge.py config opencode` | 合并到 opencode.json 的 mcp 节点 |
| Claude Code | `python local_table/bridge.py config claude` | 合并到项目 .mcp.json |

重启客户端，先让它「列出 dnd_table 提供的工具，调用 list_games，打开指定战役，用 table_state 复述留给玩家的问题」。在网页同时打开同一战役，客户端执行 start_battle、draw_terrain 或 move_token 后，页面会自动刷新。宿主可能要求用户批准工具调用。

适配依据：[DeepSeek Harness MCP client](https://github.com/deepseek-ai/deepseek-harness/tree/master/packages/mcp/mcp-client) · [Codex MCP](https://developers.openai.com/codex/mcp/) · [Antigravity MCP](https://antigravity.google/docs/ide-mcp) · [OpenCode MCP](https://opencode.ai/docs/mcp-servers/) · [Claude Code MCP](https://code.claude.com/docs/en/mcp)

## 测试

```sh
python -m unittest discover -s tests
python local_table/test_table.py
```

## 玩家骰盘与角色卡

点击侧栏的角色名打开完整角色卡，可进行技能检定或属性豁免。右侧骰盘支持无角色自由投掷，也能指定投掷者。点击快捷骰直接投掷，或输入 `2d6+3` 等骰式。掷骰无需配置模型 API。法术书展示本角色记录的法术与可用法术位；具体施法仍由 DM 裁定。

[查看更新日志](CHANGELOG.md)
