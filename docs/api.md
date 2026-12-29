# CSV 与本机 HTTP 接口

AI QA Lab 在本机保存任务、模型判定、人工结论和历史快照。可以用 CSV 建立一批任务，再通过接口逐步处理，也可以直接从[空库示例](#example)开始。判定口径见[指标与流转规则](metrics.md)。

## 导入一批图稿

每行一张图稿。使用 UTF-8、英文逗号和下列完整表头，允许文件开头带 BOM。空字段也要保留占位逗号。文本中含逗号、双引号或换行时，建议用 Python 的 `csv.writer` 生成内容。

```csv
task,image,lang,batch,scope,topic,source,target,version,resource,tag,a,a_version,a_origin,b,b_version,b_origin,human,human_version
```

| 字段 | 填写规则 |
| --- | --- |
| `task`、`image` | 必填字符串，分别为全库任务编号和单内图稿编号。各 1–40 个字符，以英文字母或数字开头，其余可含英文字母、数字、下划线和短横线。 |
| `lang` | 必填。两位英文字母，可接单个短横线或下划线及 2–4 位英文字母。例如 `en-GB` 归为 `en`，`pt_BR` 归为 `pt`。支持的主码列在下方。 |
| `batch`、`topic` | 必填批次和场景，分别最多 40 和 50 字符。 |
| `scope` | 必填。`weekly` 常规抽检，`targeted` 专项复核。 |
| `source`、`target` | 原文必填。素材可用时译文必填，缺素材时译文必须为空。每项最多 500 字符。 |
| `version` | 当前图稿版本，必填。所有版本字段填写时均为 1–8 位正整数，不带前导零。 |
| `resource` | 必填。`1` 表示有素材，`0` 表示缺素材。缺素材时两模型均须未执行，人工判定及人审版本也须为空。 |
| `tag` | 关注点，最多 24 字符，空值归入「其他」。 |
| `a`、`b` | 各模型的结果，可填 `Q`、`UQ`、`MR`、`timeout`、`pending`。留空等同 `pending`。 |
| `a_version`、`b_version` | 模型判断时使用的图稿版本。未执行时须空。已有结论时，自行保留实际版本，未知可以留空，缺失或不一致的版本不能用于同版配对。 |
| `a_origin`、`b_origin` | **已有返回或超时时必须明确填 `blind` 或 `assisted`**，分别表示独立结果和非独立结果。未执行时须空。 |
| `human`、`human_version` | 人工结论限 `Q` 或 `UQ`。没有人审时两个字段均须空。有人审时填当时的图稿版本，未知可留空，旧版或未知版本的人工记录不能参与同版配对。 |

支持 `en es fr ja de pt vi zh ko th id it ar ru tr nl hi`。系统将语种主码转为小写，并将 `vn jp kr cn` 分别映射到 `vi ja ko zh`。同一任务内须使用一致的原始语种写法、批次、抽样范围和场景。例如 `en-GB` 和 `en-US` 统计时都归入英语，但不能混填在同一个任务中。

**模型字段成组填写。** 下面展示一个模型的三列，B 同理。

| 判定 | 图稿版本 | 来源 | 含义 |
| --- | --- | --- | --- |
| `Q` | `2` | `blind` | 独立判断第 2 版通过 |
| `MR` | `2` | `blind` | 独立返回转人工 |
| `UQ` | `2` | `assisted` | 保留非独立结果，不计入独立评测 |
| `timeout` | `2` | `blind` | 独立运行超时 |
| `pending` | 留空 | 留空 | 未执行 |
| 留空 | 留空 | 留空 | 未执行 |

表里的「留空」表示 CSV 空字段，不能填文字、`0` 或 `null`。尤其注意，`pending` 后面的版本和来源必须同时为空。

### 限制与重复导入

- 每批最多 100 万字符、1,000 行数据。空白行也占行数限额。每单最多 12 张不同图稿。单元格首尾空白会被移除，文本字段中的连续空白会合并。
- 批内同一任务、同一图稿的内容一致时合并，冲突时整批失败。
- 库中已有同编号任务时，按原始入库快照对照整单。完全一致时跳过并保留后续进度，冲突时整批回滚。要补判或改稿，请对已有任务提交操作。
- 导入接口接收 CSV 全文组成的 JSON 对象。编码后整个 HTTP 请求体另有 4 MiB 上限。

## 读取与导出

默认基址为 `http://127.0.0.1:8761`。仅通过本机脚本或同源页面调用。查询参数不要重名，中文批次等内容须进行 URL 编码。

| 请求 | 结果 |
| --- | --- |
| `GET /api/view` | 返回汇总 `summary`、当前任务 `tasks`、当前节点计数 `stages`、历史申诉计数 `rulings`、历史送验计数 `outcomes` 及筛选选项、标签字典。 |
| `GET /api/task?id=TRY-01` | 返回当前 `task`、按修订号倒序排列的 `events` 以及当前可执行动作和配对分类 `info`。每个历史事件都有 UTC 时间、修订号、动作、说明和当时的整单快照。 |
| `GET /api/export?kind=template` | 导入模板，含可直接导入的示例任务。 |
| `GET /api/export?kind=images` | 当前图稿明细，含模型来源、版本和人审判定。 |
| `GET /api/export?kind=issues` | 当前 A 或 B 至少有一项漏放或误杀的图稿，每图一行。 |
| `GET /api/export?kind=summary` | 汇总、语种和批次统计，包含分子、分母和共同样本计数。 |
| `GET /api/export?kind=appeals` | 每次申诉的争议版本、依据和裁决，含尚未裁决的记录。 |

总览和数据导出支持 `scope`、`lang`、`batch`，按交集筛选。默认只看 `weekly`，语种使用归一后的主码。比如 `/api/view?scope=weekly&lang=en&batch=Trial`。模板固定，不受筛选影响。

下载的 CSV 带 UTF-8 BOM。为降低表格软件将单元格当成公式的风险，以等号、加号、减号或 @ 开头的值会加前导单引号，全角符号同样处理。只有模板采用导入表头，其他文件用于分析和留档。

## 提交操作

POST 采用 UTF-8 JSON 对象，请求头包含 `Content-Type: application/json` 和 `X-QA: 1`。客户端需发送准确的 `Content-Length`，不支持分块传输。下方示例使用的标准库会自动填写长度。

- `POST /api/import` 的请求对象包含字符串 `csv`。成功返回 HTTP 201，`count` 为新增任务单数，`skipped` 为跳过的任务单数。
- `POST /api/act` 的每次请求都需提供任务编号 `id`、当前非负整数修订号 `rev` 和操作名 `action`。成功返回 HTTP 200 并给出新的 `rev`。任务每次成功操作都会增加修订号。图稿 `version` 只在该图更新时增加，任务 `round` 随任一图稿更新而增加。

先读任务详情。`info.allowed` 给出当前整单动作，`info.images[图稿编号].actions` 给出每张图稿的动作。列表中的 `recordB` 对应提交 `action="record"` 配合 `model="B"`，`replayA` 同理。下列 `image` 为本单内的字符串图稿编号，`note` 为 1–500 字符的说明。

| `action` | 额外字段和用途 |
| --- | --- |
| `record` | `image`、`model`、`verdict`、`note`。模型为 `A` 或 `B`，判定为 `Q`、`UQ`、`MR` 或 `timeout`。用于补录当前版本的独立结果。非独立结果在初始 CSV 里声明。 |
| `replay` | `image`、`model`。只有自带模拟图稿支持预设重跑，CSV 导入的图稿用 `record`。 |
| `review` | `image`、`verdict`、`note`。当前版人工判定只能填 `Q` 或 `UQ`。 |
| `revise` | `image`、`target`、`note`。补齐素材或提交不同的译文，触发该图重新评审。 |
| `appeal` | `note`。系统记录本轮涉及的全部争议图稿及版本。 |
| `uphold`、`deny` | `note`。分别支持或驳回整单申诉。 |
| `submit` | 无需额外字段，按当前全部图稿版本送验。 |
| `accept` | `note`。省略 `images` 或传空数组。 |
| `return` | `note` 和 `images`。至少提供一个本单图稿编号，不能重复。 |

应用错误响应提供 `error` 字段。400 表示参数、数据或流程无效，403 表示来源或提交头不符合要求，404 表示任务或路径不存在，409 表示任务修订号或导入原件冲突，413 表示请求体为空或超出大小限制，500 表示服务端错误。并发操作遇到 409 时，先重新读取任务和历史，再决定是否继续。

<a id="example"></a>
## 空库示例 · 从一条分歧走到验收

在项目根目录打开终端，选择一个未用过的数据目录。`--empty` 会跳过模拟任务初始化，保留目录中已有记录。下面的脚本只对空库执行。

```sh
python3 run.py --empty --data .qalab/test --port 8762
```

保持服务运行。在另一个终端用 Python 3.10+ 执行下面的脚本。它只使用标准库，下载模板后导入一单两图，给缺少人审的图稿补判，提交申诉，完成仲裁和验收，再检验原始人机分歧仍然存在。

```python
import json
from urllib.request import Request, urlopen

base = "http://127.0.0.1:8762/api/"


def call(path, payload=None):
    data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = Request(base + path, data=data, headers={
        "Content-Type": "application/json",
        "X-QA": "1",
    })
    with urlopen(req, timeout=10) as response:
        return json.load(response)


if any(call("view")["scope_counts"].values()):
    raise SystemExit("请使用新的空目录启动示例服务。")

with urlopen(base + "export?kind=template", timeout=10) as response:
    template = response.read().decode("utf-8-sig")
print(call("import", {"csv": template}))

detail = call("task?id=TRY-01")
rev = detail["task"]["rev"]
for action, fields in [
    ("review", {"image": "1", "verdict": "Q", "note": "服务台所在楼层与原文一致。"}),
    ("appeal", {"note": "本例以二楼对应 second floor，请复核图稿 1。"}),
    ("uphold", {"note": "本例楼层编号约定一致，支持申诉。"}),
    ("submit", {}),
    ("accept", {"note": "两张图稿已核对，确认通过。"}),
]:
    reply = call("act", {"id": "TRY-01", "rev": rev, "action": action, **fields})
    rev = reply["rev"]

final = call("task?id=TRY-01")
assert final["info"]["stage"] == "accepted"
assert final["info"]["images"]["1"]["codes"]["B"] == "UQQ"
print("验收状态", final["info"]["stage"], "历史版本数", len(final["events"]))
print("重复导入", call("import", {"csv": template}))
```

首次导入新增一单。完成五次操作后应看到 `accepted`，历史共六个快照，含最初入库版本。再次导入同一模板会跳过一单，已验收的结果保留。按 Ctrl+C 停止服务。若要重新运行脚本，请换用新的数据目录。


## 入库对照与批量补跑

- `GET /api/view?compare=1&scope=weekly` 在同一个 SQLite 读取事务中取出每单的入库和最新记录。返回字段 `initial` 是入库汇总，`summary` 是当前汇总，`changed` 是有后续操作的任务数，`revised` 是图稿版本已改变的图数。两边遵循相同的顶部筛选。
- 给 CSV 请求加 `snapshot=initial` 可导出入库版本，省略或使用 `snapshot=current` 则导出当前版本。入库指各单首次写入数据库时的样子，后续新增的任务也会进入范围。
- `POST /api/retry` 接受下方格式的 JSON。客户端应从当前视图每单的 `retries.A` 或 `retries.B` 获取可补跑图号和任务修订号。每批 1–100 张，只接受超时且仍可处理的内置示例，不重跑已经成功的独立结果。

```json
{"model":"B","items":[{"id":"ES-01","rev":0,"images":["1","2"]}]}
```

初始样例中，该请求成功返回 `{"tasks":1,"images":2}`，每张图产生一项独立历史快照，任务修订号由 0 变为 2。同一请求不可重复任务或单内图号。发现任一任务已更新、状态无效或超出数量限制，整个批次均不写入。

## 记录模型 B 的发布建议

通过 `GET /api/view?compare=1&scope=weekly` 读取本轮 `release` 评测摘要、`release_filters` 当前范围、`decisions` 最新 20 条建议。将下面各字段以 JSON 提交到 `POST /api/decisions`，请求头同其他写入接口。

| 字段 | 含义 |
| --- | --- |
| `filters` | 原样使用本轮的 `release_filters`，包含 scope、lang 和 batch |
| `revisions` | 用返回的 tasks 构造任务编号到整数修订号的完整映射 |
| `previous` | 该范围最近一次建议的 id，没有时填 0 |
| `decision` | hold 暂缓全量，sample 扩大抽检，pilot 分语种试点 |
| `pilot` | 仅试点时填写 `release.pilots` 中的一个语种代码，其他情况省略或传空字符串 |
| `reason` | 决策依据和复核计划，共 1 至 500 字 |

服务端在写事务中重新计算评测摘要，检查整批任务修订号和上条建议，再保存记录。成功返回 HTTP 201、编号和 UTC 时间。数据变化或重复提交返回 409，请刷新核对。操作不会改变图稿、模型判定和整单验收状态。在线版只在当前标签页保存，本机 SQLite 版可持久保留。
