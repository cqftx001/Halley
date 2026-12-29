# Halley 开发计划 v1.3

2026-12-29，基于 v1.0 和已确认的 docs/review.md 修订。仓库名 Halley，命令 bagu。每个任务的代码、测试与实际结果记录到 task.md。未实测的内容标记未验证。当前不向用户库导入题目，开发测试使用临时库。

## v1.3 卡片作答方式

- 「自己回答」统一使用可编辑的文本框。可只打字、只口述或混用。点录音才访问麦克风，转写追加到已有草稿，提交前可修改。录音和转写不记为作答。提交走统一文字判分，首选 Ollama 的 qwen4:35b-a3b-nvfp4。
- 「要点多选」按原卡的每一个得分点出选项，不限四个。离线包提供本题专用干扰项时混排、多选并判错；没有干扰项时清楚标为自查，勾选回忆出的要点，也能标记一个都没想到。结果标明漏项和误选。无需模型，保留传统离线选择题与翻面自评。
- 看过要点的轮次按识别练习计，最高升 L1，阶段 3 起只记录。作答草稿在本卡内切换时保留。未配置语音或拒绝授权不影响打字、要点和自评。
- 优先复用本机已安装的 whisper.cpp 与本地多语言模型，语音输入是可选功能。T0.2 保留真实样本对比和判分校准，暂不默认下载、安装其他引擎。

## 本轮确认的验收规则

- 优先完成导入、题库、每日卡片、自评、文字判分、打卡和离线选择题。T4.2、T4.1 基础功能与 V1、V2 同期交付。文字判分可先完成接口、校验与隔离测试，真实模型选型和默认参数在 T0.2 后定。V3 语音、V5 面试不阻塞卡片使用。
- 速记顶部过时警告按内容识别，适用于所有项目。保留入库和查看能力，默认不参与练习、判分、选择题生成或面试。同步去掉警告后自动恢复。仅警告变化保留阶段。不得按项目名写死。
- 实际学习日按洛杉矶 04:00 切换。每日首次开始后冻结题单，保留轮次、版本与进度，提交幂等；作答、排期与打卡同事务。0 题不打卡，组末补练不重复计数。正式答错后只补练一次，补练不改排期与错次。每天最多升一档。高阶段识别类作答只留记录，提示仍需口述或手打。自评“模糊”算不通过。
- 同步按来源范围处理，空文件、缺目录、解析异常不得导致批量停用。题包增量导入不删除未出现的题。预览绑定文件内容、规则和库版本，写入前重验。内部稳定 uid 关联记录，题号作展示键。改号需提示，歧义暂停。仅答案、得分点等实质变更降低阶段、使旧选择题失效。生成包绑定版本并拒绝过期结果。
- 判分下标必须完整、唯一、合法。无评分点、超时或两次响应无效允许改自评。演示判分不能更新正式状态。模型等待期间不持有数据库写锁。音频默认转写后立即清理。模型预先本地准备，运行时不联网下载。
- 追问缺独立评分依据时只练不评，不提升 L3。项目题展示字节、腾讯、百度各自的来源频次。候选不足缩短题单。模拟面试按 Interview.md 的 CLAUDE.md（2026-12-17）只导出中文，优先于旧版 mock/README.md。
- 私有题库、个人路径配置、截图、音频及数据目录不进公开仓库。设置页、停用错误选项与备份纳入验收。

---

## 0. 一页看懂

- **是什么：** 一个只在 Kevin 自己 Mac 上运行的八股模拟面试网页应用。后端在本机跑，浏览器打开 `http://127.0.0.1:8791`。
- **解决什么：** OfferForge 的题目频率只挂在知识点上，同一知识点下的冷门子问题也显示成高频，导致复习范围太大；作答主要靠手打，太慢；没有追问式的模拟面试。
- **怎么解决：**
  1. 题库从 `Interview.md` 导入，按**每道题的来源频次**分成核心、常考、扩展三层，先刷核心，再逐步扩到常考和扩展。
  2. 作答方式可混用，包括自己回答（手打、语音转写或混用）、要点多选、离线选择题、翻面自评。
  3. 复习用艾宾浩斯间隔；选择题答对不等于掌握，高阶段必须用语音或手打说出来。
  4. 每天打卡，像 LeetCode 一样有年度格子图和连续天数。
  5. 模拟面试按公司的面经分布抽题，模型只决定追问还是换题，题目全部来自题库。
- **成本：** 语音识别使用本机 Whisper，判分使用本地 Ollama，不调用任何付费 API。选择题由 Kevin 自己用 Codex 或 Claude Code 离线生成后导入。

---

## 1. 目标与非目标

### 1.1 目标

| # | 目标 | 验收口径 |
|---|---|---|
| G1 | 从 Interview.md 一键导入/增量同步题库，复习记录不丢 | 重跑导入后，已有题目的复习状态不变；新增/修改/删除的题有差异报告 |
| G2 | 来源频次 + 三层分级，可按层级、分类、公司筛选出题 | 导入报告列出每层题数；任一题能看到来源原题和按公司的次数 |
| G3 | 四种作答方式可在同一组题里混用 | 每道题按数据支持自己回答（可选语音）、要点多选、离线选择题、自评 |
| G4 | 本地判分：按得分点逐条判断，给固定格式的反馈 | 反馈依次是：完整问题 → 参考答案 → 点评 → 下一题 |
| G5 | 艾宾浩斯复习 + 每日自动组题 + 打卡 | 首页显示今日到期数、新题数、连续天数、年度格子图 |
| G6 | 模拟面试：按公司分布抽题、追问链、面试报告 | 一场面试结束后生成报告，可导出成 Interview.md `mock/` 目录格式的 Markdown |
| G7 | 项目题（Aquarius、Polaris）和八股题同一套机制 | 项目题能单独练，也能进模拟面试 |

### 1.2 非目标（这一版不做）

- 手机端、多用户、登录、云同步、部署到服务器。
- 让模型现场出新题或改写题目内容。
- 自动修改或提交 Interview.md / myNotes 仓库（只读；导出文件由 Kevin 自己决定是否提交）。
- 英文模式、BQ 行为面。
- 算法手撕题（`notes/算法/` 不导入）。
- 调用任何云端模型 API（接口留好，默认禁用）。

---

## 2. 用户流程

### 2.1 每日复习（主流程，目标 20 分钟内）

1. 终端输入 `bagu` 启动，浏览器自动打开首页。
2. 首页显示：今日到期复习 N 道、新题 M 道、预计用时、连续打卡天数、年度格子图、最弱的 5 个知识点。
3. 点"开始今日任务"，进入练习页，题目按"先到期复习、再新题"排好。
4. 每题默认作答方式由调度器给出（见 §5.3）：低阶段有离线题时可快速选择，高阶段默认自己回答，语音可选。Kevin 可以随时切换。
5. 提交后看结果：完整问题、参考答案（30 秒版 + 得分点）、点评、"下一题"按钮放在最下面。
6. 做完今日目标题数即打卡成功。

### 2.2 专项刷题

在练习页左侧选范围：层级（核心/常考/扩展，可多选）、分类（Java、MySQL、Redis、AI Agent……）、公司（字节/腾讯/百度/不限）、项目（Aquarius/Polaris）。点"开始"。可选"只刷没学过的"或"只刷错题"。

### 2.3 模拟面试

1. 配置：公司、方向（后端/Agent/混合）、时长（30/45/60 分钟）、是否含项目、自己回答（语音可选）。
2. 对话式进行：面试官出题 → Kevin 作答 → 判分 → 系统给反馈，并决定追问还是换题。
3. 结束后生成报告：每题得分、漏掉的得分点、追问表现、按知识点的薄弱项。可一键把错题加入复习队列、导出 Markdown。

### 2.4 题库维护

- Interview.md 有更新时：在"导入"页点"同步"，看差异预览，确认后写入。
- 选择题：在"导入"页下载生成任务包（提示词 + 题目数据），交给 Codex 或 Claude Code 生成 JSON，再上传导入。

---

## 3. 术语

| 术语 | 含义 |
|---|---|
| 知识点（topic） | 速记文件里的 `## N. 标题`，例如"HashMap 底层" |
| 题（question） | 速记文件里的 `### N.M 题目`，有 30 秒版和来源 |
| 原题来源（source ref） | `EXP-xxx-Qyy`、`WEB-BYTE-xxx-Qyy`、`ML-BYTE-Qxxx`、`ML-TX-Qxxx`、`ML-BD-Qxxx`、`QB-BYTE-xxx` 等 ID |
| 来源频次 | 按场次、网页及题单篇数汇总（§4.3） |
| 层级（tier） | core 核心 / common 常考 / extended 扩展 |
| 阶段（stage） | 艾宾浩斯复习阶段，0–6 |
| 掌握级别（level） | L0 未学 / L1 认得出 / L2 说得出 / L3 扛得住追问 |
| 作答方式（mode） | text 自己回答（键入或语音转写） / points 要点多选 / mcq 选择题 / self 自评 |

---

## 4. 题库导入

### 4.1 数据来源（只读）

默认使用以下 GitHub 题源，两边都可独立设置仓库地址和分支，也可各自切换到“使用本地目录”。

| 题源 | 仓库 | 默认分支 |
|---|---|---|
| Interview.md | https://github.com/cqftx001/Interview.md | main |
| myNotes（私有） | https://github.com/cqftx001/myNotes | main |

- 只在用户主动预览同步时拉取。首次在临时目录执行 git clone --depth 1，已有应用副本则在副本的临时拷贝执行 git fetch + reset 到指定远程分支。只使用本机 Git 已配置的凭据，应用不接收、保存或记录 token。
- 两个题源都就绪、解析和预览通过后才更新 data/sources/ 下以仓库命名的副本。拉取失败保留两份旧副本，预览显示错误，禁止确认写入，题库和进度不变。确认时重验预览版本和本地内容，不再次拉取。记录各仓库分支和提交。
- 本地目录模式仅读取指定路径，不对该来源执行 Git 操作。应用不在用户目录中 reset。data/sources/ 不提交版本库。

| 文件 | 用途 |
|---|---|
| `notes/<分类>/00_面经<分类>题速记.md` | 八股题：知识点、题目、来源、30 秒版、正文 |
| `projects/StreamHub/00_项目考点速记.md` | 项目题（Aquarius，原名 StreamHub，目录名没改） |
| `projects/Polaris/00_项目考点速记.md` | 项目题（Polaris） |
| `index/topics-detail.md` | 每个原始问法的 ID、公司、篇数、最近月份、原文 |
| `index/topics.md` | 知识点合计次数（只用于"高频知识点主问题"规则和展示） |
| `index/project-questions.md` | 项目追问模式 `ML-BYTE-Pxx`、`TX-Pxx`、`BD-Pxx` 的篇数，原题追问链 |
| `myNotes/tools/points_all.json` | 题号 → 得分点列表（现有 415 条） |

分类目录映射（沿用 myNotes `tools/convert.py` 的 `CATS`，题号前缀保持一致，这样和 OfferForge 的题号对得上）：

| 目录 | 题号前缀 | 显示名 |
|---|---|---|
| Java基础与并发 | Java | Java 基础与并发 |
| JVM | JVM | JVM |
| Spring | Spring | Spring |
| MySQL | MySQL | MySQL |
| Redis | Redis | Redis |
| 网络 | Net | 计算机网络 |
| OS | OS | 操作系统 |
| 分布式 | Dist | 分布式与消息队列 |
| AI-Agent | Agent | AI Agent |
| 其他 | Other | 其他 |
| projects/StreamHub | SH | 项目：Aquarius |
| projects/Polaris | Polaris | 项目：Polaris |

题号格式：`<前缀>-<知识点号>.<题号>`，例如 `Java-2.1`。

### 4.2 速记文件解析规则

以 `convert.py` 的 `parse_note` 为参考，用 Python 重写成带测试的解析器：

- `## N. 标题` → 知识点。
- `### N.M 题目` → 题。
- 题下第一行 `来源：...` → 用正则 `` `([A-Z0-9-]+)` `` 提取 ID，展开 EXP 连续编号以及 P08、P12 等省略前缀的写法，保留所有原文；项目题的来源形如 `项目追问模式 ML-BYTE-P01` 或"简历钩子"，也要识别。
- `**30 秒版：**` 或带括号说明的变体开头的段落 → `answer_short`。
- `**得分点：**` 行（以 `｜` 分隔）→ 得分点；没有时用 `points_all.json` 里同题号的得分点；两处都没有时标记 `needs_points=true`。
- `**追问：xxx？** 答案` → 该题的追问（项目题常见），存为 `follow_ups`。
- 其余正文 → `answer_detail`（折叠显示）。
- 跳过 `**接回项目**` 段（与 convert.py 一致）。
- 文件开头的 🛑 / ⚠️ 引用块（例如 Polaris 速记标了"本文件已过时，待重写"）→ 记为文件级警告，显示在导入报告和该项目所有题的详情里，不拦截导入。项目顶部标为过时则默认停用，警告去除后下次同步恢复。
- 标题里带"（计划中）"的项目题 → `planned=true`，练习时在题目旁显示"只能讲设计"的标记。

解析器必须对真实仓库跑通：测试里放几段从真实文件截取的样例做单元测试，另加一个集成测试（读环境变量 `INTERVIEW_REPO`，没有就跳过），断言八股题数和项目题数与 `grep -c '^### '` 的结果一致。

### 4.3 来源频次算法

1. 解析 `index/topics-detail.md` 的每一行原始问法：
   `` - `ML-BD-Q045`（百度·改写，3 篇，最近 2026-10）HashMap 为什么线程不安全？... ``
   得到 `raw_id`、公司（字节/腾讯/百度/未注明）、是否原题（`EXP-` 开头为原题）、篇数（括号里有"N 篇"用 N，没有记 1）、最近月份、原文。
2. 公司映射：`ML-BYTE`、`WEB-BYTE`、`QB-BYTE` → 字节；`ML-TX` → 腾讯；`ML-BD` → 百度；`EXP-xxx` 以 topics-detail 括号里写的公司为准，没写记"未注明"，**不推断**。
3. 一道题的 `freq` = EXP 按不同场次、WEB 按不同网页、ML/QB 按不同完整 ID 篇数相加，显式 0 保留，U 只取新增篇数。展开后保留全部来源，重复 ID 不重复计数；找不到的 ID 计 0，并在导入报告里列出。
4. `freq_by_company` = 按公司分别求和。
5. `exp_sets` = 来源里不同 `EXP-xxx` 套数（`EXP-006-Q18`、`EXP-006-Q19` 算同一套）。
6. 项目题按模式编号去重，分别累计字节、腾讯、百度各公司的篇数。凡 `project-questions.md` 第一节汇总表已收录的模式，都采用汇总的篇数。简历钩子和“简历第 n 条”均记为 `hook=true`，列入核心，不虚增频次。
7. 项目速记第 0 节标题包含“口径”时，节内条目标为只读参考。可在题库浏览，不进入练习、模拟面试或复习进度统计。
8. **口径说明要显示在题库页：** 网页提要和面灵题单都来自面灵，同一篇面经可能在两批里各计一次，所以字节题的次数可能偏高。这句照 `index/topics.md` 的口径写，不要改成更确定的说法。
9. 已知缺口：`raw/面经_2026-12-25.md`（MJ2612 批次）不在 `topics.md` 合计里，本版不计入。以后 Interview.md 把它并进 index，重新同步即可。

### 4.4 三层分级（Kevin 已确认）

八股题（满足任一条即为核心）：

| 层级 | 规则 |
|---|---|
| **core 核心** | `freq ≥ 10`；**或** `exp_sets ≥ 2`（在 2 套以上原题里出现）；**或** 是高频知识点（`topics.md` 合计 ≥ 15）下的第一道主问题（`N.1`） |
| **common 常考** | 不是核心，且 `5 ≤ freq ≤ 9` |
| **extended 扩展** | 其余 |

项目题：`hook=true` 或模式篇数 ≥ 10 → 核心；模式篇数 5–9 → 常考；其余 → 扩展。

阈值放在配置里（`tier_rules`），可调，改了以后重新计算层级，不影响复习记录。

原始参考数字（Claude 在 2026-12-29 用脚本对当前 main 粗算，**只作对照，以 Codex 实现后的导入报告为准**）：八股题 414 道，按上表规则核心约 131、常考约 102、扩展约 181。实现完成后在 `task.md` 里写出真实导入报告的数字，如果和这组数差很多，要查原因并说明。

修订后去掉 HR 行为面（Other 第 1 节），按新口径试算 407 题，核心 125、常考 99、扩展 183。正式报告按索引锚点重新核对。

### 4.5 增量同步

- 每道题算 `content_hash = sha256(标题 + 短答 + 正文 + 得分点 + 追问 + 计划标记)`。
- 同步时按完整内容和元数据给出三类差异：新增、修改（含元数据更新）、删除（仓库里没了）。先给预览，确认后写入。
- 内容 hash 改变的题：保留历史，但把 `stage` 降一档（内容变了要重新确认）；修改前的版本存进 `question_history`。
- 删除的题：`active=false`，不删复习记录，不再出题。
- 每次同步记录 `import_run`：仓库路径、当前 commit（`git rev-parse HEAD`）、各类数量、警告列表。

### 4.6 选择题生成包（离线，Kevin 用 Codex / Claude Code 生成）

首版使用等价的单文件下载，JSON 顶层包含 prompt、schema、packs，每批带独立 pack_id 和 input，输出仍按下方格式逐批导入。目录形式保留为后续可选方案。

**为什么离线生成：** 本地模型现场出选择题慢，质量不稳；一次性生成、校验、入库后，刷题时零延迟。

流程：

1. 导入页点"导出选择题生成包"，按层级和分类选题（默认只选核心题），每 30 题一个批次，生成 `packs/mcq-<日期>-<批次>/`：
   - `prompt.md`：生成规则（见下）。
   - `input.json`：本批每道题的 `id`、`title`、`answer_short`、`points`。
   - `schema.json`：输出 JSON Schema。
2. Kevin 把这个文件夹交给 Codex 或 Claude Code："按 prompt.md 读 input.json，生成 output.json"。
3. 导入页上传 `output.json`，软件校验后入库，显示校验报告。

`prompt.md` 的生成规则（写死在模板里）：

- 只能根据该题的 `answer_short` 和 `points` 出题，不许引入它们以外的知识点、版本号、默认值。
- 每道题出 2 道选择题：1 道单选（考核心概念），1 道多选（考得分点组合）。
- 每道 4 个选项；干扰项要是常见误解（例如把 JDK 7 和 JDK 8 的行为混淆），不能是一眼就能排除的错误。
- 每个选项附一句解释，说明为什么对或错。
- 中文。

输出格式：

```json
{
  "pack_id": "mcq-2026-12-29-01",
  "items": [
    {
      "question_id": "Java-2.1",
      "mcqs": [
        {
          "type": "single",
          "stem": "JDK 8 的 ConcurrentHashMap 在桶为空时如何放入第一个节点？",
          "options": ["...", "...", "...", "..."],
          "answer": [1],
          "explanations": ["...", "...", "...", "..."],
          "point_refs": [0, 1]
        }
      ]
    }
  ]
}
```

校验规则（不通过的条目拒绝并列出原因，其余照常导入）：`question_id` 必须存在；`type` 为 single 时 `answer` 恰好 1 个，multiple 时 ≥ 2 个；`options` 恰好 4 个且不重复；`answer` 下标合法；`explanations` 与 `options` 等长；`point_refs` 下标合法。同一题重复导入时，新批次替换旧批次（旧的标记 `retired`，答题记录保留）。

### 4.7 项目题生成包（备用）

项目题首选从 `projects/*/00_项目考点速记.md` 导入（§4.2）。当速记过时（例如 Polaris 当前标了"待重写"）或要加新项目时，用生成包：

- 导出 `packs/project-<项目名>-<日期>/prompt.md`，内容是：让 Codex / Claude Code 读该项目仓库的 README、计划文档、任务记录和代码，按 `project-questions.md` 的 17 类追问模式（P01–P17）各出 1–3 题，每题给 30 秒版、得分点、2–3 个追问；数字只能用仓库里评测报告写过的，没有的写"无数据"。
- 输出 JSON 结构与速记解析结果相同（`id` 由软件分配，前缀用项目名），来源字段填模式 ID。
- 导入后同样走 §4.4 的分级。

---

## 5. 复习与组题

### 5.1 掌握级别

| 级别 | 条件 |
|---|---|
| L0 未通过 | 尚未通过 |
| L1 认得出 | 选择题答对过 |
| L2 说得出 | 语音或手打判分通过（§6.3） |
| L3 扛得住追问 | 在模拟面试里主问题和至少一个追问都通过 |

自评"会"只算 L1，不升到 L2。级别只升不降；答错时降的是复习阶段，不是级别（级别表示"曾经达到过"，统计页同时显示最近一次结果）。

### 5.2 艾宾浩斯间隔

阶段 0–6，对应下次复习间隔：

| 阶段 | 0 | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---|---|---|---|---|---|---|
| 间隔 | 当天稍后 | 1 天 | 2 天 | 4 天 | 7 天 | 15 天 | 30 天 |

- 通过 → 阶段 +1；阶段 6 再通过保持 6。
- 不通过 → 阶段回到 1（次日再练），`lapses +1`；当天还会在本组末尾再出一次（阶段 0 语义）。
- 间隔表放配置里，可改。
- 日期按 Kevin 本地时区（America/Los_Angeles）计算，凌晨 4 点前算前一天。

### 5.3 作答方式门槛（回忆检查）

面试考的是说出来，不是认出来，所以：

- 阶段 0–2：要点多选全对、选择题全对、自己回答通过和自评会都可以推进阶段。
- 阶段 ≥ 3：**只有语音或手打判分通过**才能推进。用要点多选、选择题或自评作答只记录，不推进阶段，题目会在下次复习时默认用自己回答。
- 核心题要算"已掌握"，必须到 L2。
- 调度器给每道题一个 `suggested_mode`：阶段 0–2 且有选择题 → mcq；没有选择题 → text；阶段 ≥ 3 → text；缺少得分点时回退自评。

### 5.4 每日组题

输入：每日目标题数（默认 20）、新题上限（默认 8）、当前选中的层级范围（默认"核心"）。

1. 取出所有 `next_due ≤ 今天` 的题，按"层级（核心优先）→ 逾期天数 → freq"排序。
2. 到期题超过目标数时，只取前 `目标数` 道，其余顺延（不丢）。
3. 剩余名额补新题：在当前层级范围内、没有正式作答记录 的题，按 `freq` 降序，同一知识点每天最多 2 道新题。
4. **逐步扩展：** 当前层级的题全部至少到 L1 后，首页提示"核心题已过一遍，要不要加入常考题？"，Kevin 点确认才扩大范围（不自动扩）。
5. "扫盲区"按钮：从扩展层里按 freq 最多取 10 道有选择题且未作答的题，单独成组，只用选择题过一遍。

### 5.5 薄弱点

按知识点统计最近 30 天的通过率和 `lapses`，取通过率最低的 5 个（至少答过 3 次的才参与），显示在首页和统计页，点击直接开一组该知识点的题。

---

## 6. 作答与判分

### 6.1 要点多选与离线选择题

按 P 或点「要点多选」时固定本轮要点顺序，快捷键 1–9 勾选，超过 9 个仍可逐一点击。再次进入保留已查看标志。离线多选题可附带 point_distractors 数组，每个元素有 text 和 why，专用于原始卡片。未提供时仅自查。全部覆盖且无误选才通过。

下面四选项规则仅用于原有离线题。

- 单选点选即提交；多选勾完点提交。快捷键 1–4 选择、Enter 提交。
- 完全正确算通过，多选少选或错选算不通过。
- 结果页显示每个选项的解释，再显示该题的参考答案。
- 一道题有多道选择题时轮换出，优先出上次答错的。

### 6.2 自己回答中的可选语音输入

- 前端用 `MediaRecorder` 录音（点击开始或停止），上传到后端 `/api/asr`。
- 后端统一转成 16kHz 单声道 WAV（需要 ffmpeg），交给 ASR 引擎。
- 转写结果显示在可编辑文本框里，Kevin 可以改错字后再提交判分。
- **ASR 引擎接口**：`transcribe(wav_path, language="zh") -> {text, duration_ms}`。拟对比以下两种候选方案：
  - `mlx-whisper`（Apple Silicon 优先）；
  - `faster-whisper`（备用）。
  - 本机当前优先使用 whisper-cli 和已有模型，T0.2 对比结果写进 `docs/dependencies.md`，不要在没测过的情况下写死。
- 不使用浏览器的 Web Speech API（Chrome 会把音频发到云端，不是本地）。
- 备选：macOS 自带听写可以在任何输入框里用，作为零配置后备方式写进 README，不需要开发。
- 临时音频和转写文件无论成功或失败都清理。仅主动提交后保存回答文本。

### 6.3 判分（本地模型）

**原则：模型只判断每个得分点答没答到，分数由代码算。** 这样结果稳定，可解释。

`Grader` 接口：

```python
class Grader(Protocol):
    def grade(self, question: QuestionView, answer_text: str) -> GradeResult: ...
```

`GradeResult`：

```json
{
  "points": [
    {"index": 0, "verdict": "hit", "evidence": "回答里提到桶为空时 CAS 放入"},
    {"index": 1, "verdict": "partial", "evidence": "提到 synchronized 但没说锁头节点"},
    {"index": 2, "verdict": "miss", "evidence": ""}
  ],
  "errors": ["把 JDK 8 说成仍然使用 Segment"],
  "comment": "一句话点评，指出最该补的一点"
}
```

- 分数：hit = 1，partial = 0.5，miss = 0，取平均。
- 通过：分数 ≥ 0.7 且 `errors` 为空。阈值可配。
- 项目题的得分点同样处理；`planned=true` 的题，如果回答把计划中的东西说成已完成，要列进 `errors`。

实现 `OllamaGrader`：

- 走 Ollama 的 OpenAI 兼容接口：`POST {base_url}/v1/chat/completions`，默认 `base_url = http://localhost:11434`，模型名在设置里填（Kevin 当前用的是 `qwen4:35b-a3b-nvfp4`）。
- 请求 JSON 输出（`response_format: {"type": "json_object"}`）；收到后先去掉 `<think>...</think>` 段，再用 Pydantic 校验。
- 校验失败重试 1 次（把错误信息带回去）；仍失败返回 `grader_failed`，前端提示"判分失败，可以自评"，不中断练习。
- 超时默认 60 秒，可配。
- 判分请求由**后端**发出（不像 OfferForge 那样从浏览器直连模型），所以没有跨域问题。
- 设置里有"只用本地模型"开关，默认开；开着时后端拒绝任何非 `localhost`/`127.0.0.1` 的 `base_url`。
- 保留 `OpenAICompatibleGrader` 的实现位置，但这一版不开放云端配置。

判分提示词（模板放 `prompts/grade.md`，中文）要点：给出题目、参考答案、编号的得分点、Kevin 的回答；要求只依据参考答案和得分点判断，口语化、顺序不同、用词不同都算答到；只有说错的事实才列进 `errors`；不要输出 JSON 以外的内容。

另外实现一个 `MockGrader`（按关键词命中判分），用于测试和模型不可用时的演示。

### 6.4 结果展示（固定格式，Kevin 的偏好）

作答提交后，结果区**依次**显示：

1. **完整问题**
2. **参考答案**：30 秒版；下面列得分点，每条前面标 ✅ / 🟡 / ❌（用判分结果）；展开版默认折叠。
3. **点评**：`comment` + `errors`（红色）+ 漏掉的得分点。
4. **下一题**：按钮放在最下面（模拟面试里是下一个问题或追问的文字）。

只用中文。

---

## 7. 模拟面试

### 7.1 组卷器（代码实现，不用模型）

输入：公司 C（字节/腾讯/百度/不限）、方向（后端/Agent/混合）、时长 T、是否含项目、层级范围（默认核心 + 常考）。

1. **题量：** 按每题平均 4 分钟估算（含追问），`主问题数 = floor(T / 4)`；含项目时，项目题占 40%（面经里项目深挖是最常被问的部分，这个比例可配）。
2. **知识点权重：** 对候选知识点，权重 = 该知识点下各题在公司 C 的 `freq_by_company` 之和（C=不限时用 `freq`）。方向为后端时排除 AI Agent 分类；Agent 时 Agent 分类权重 ×3；混合不调整（倍数可配）。
3. **抽题：** 按权重不放回地抽知识点，每个知识点取该知识点下 freq 最高、且最近 7 天没在模拟面试里出过的主问题。
4. **顺序：** 项目题在前（先 P01 介绍项目，再按抽到的模式），八股题按分类分组，组内按 freq 降序。
5. **追问池：** 每道主问题的追问池 = 同一知识点下的其他题（按 freq 降序）+ 该题的 `follow_ups`（项目题）。

### 7.2 面试循环

```
for 主问题 in 题单:
    出题 -> 作答 -> 判分 -> 展示结果（§6.4 格式）
    depth = 0
    while depth < 2 and 时间未超:
        决策 = 追问决策器(主问题, 本轮判分, 追问池, 已问过的题)
        if 决策.action == "follow_up": 出追问 -> 作答 -> 判分 -> 展示; depth += 1
        else: break
```

**追问决策器：** 先用本地模型决定，失败或超时就用规则。

- 模型输入：主问题、Kevin 的回答、判分结果、追问池（只给 `id + 标题`）。输出 `{"action": "follow_up" | "next", "question_id": "...", "reason": "..."}`。
- **校验器**：`question_id` 必须在追问池里且没问过；深度不超过 2；不合法就当作规则兜底。
- **规则兜底：** 主问题通过 → 追问池里 freq 最高的未问题；不通过 → 换下一道主问题（同时把该知识点记入报告的薄弱项）。
- 决策器只能选题，不能生成新题目文字。面试官说的每一句题目都来自题库。

### 7.3 报告

- 总览：题数、通过数、平均分、用时、按分类的通过率。
- 每题：问题、得分、漏掉的得分点、追问表现。
- 操作：把没通过的题设为阶段 1（明天复习）；导出 Markdown。
- 只导出中文，遵循 Interview.md `CLAUDE.md`，文件名沿用 `mock/README.md`：文件名 `YYYY-MM-DD-<类型>-<主题>.md`，内容包括日期、题目、回答要点、追问、自评（✅/🟡/❌）。导出只生成文件到 `data/exports/`，不写进 Interview.md 仓库。

### 7.4 通过的题如何影响复习

模拟面试里的作答和普通练习一样记录，按 §5.2 推进阶段；主问题和至少一个追问都通过时，主问题升到 L3。

---

## 8. 打卡

- 完成当天冻结题单的实际题数即打卡成功（配置上限默认 20，实际 8 题即 8/8）；做了一部分显示浅色。
- 首页：年度格子图（类似 LeetCode / GitHub，53 列 × 7 行，颜色深浅按当天作答数），当前连续天数、最长连续天数、本月打卡天数。
- 不做补卡。

---

## 9. 架构

### 9.1 总体

```
浏览器（React 单页）
   │  HTTP JSON
   ▼
FastAPI（127.0.0.1:8791，同时托管前端静态文件）
   ├── importer   题库导入、频率、分级、增量同步、生成包导入导出
   ├── scheduler  艾宾浩斯、每日组题、薄弱点
   ├── practice   练习会话、作答记录
   ├── grading    Grader 接口、OllamaGrader、MockGrader
   ├── asr        本地 whisper-cli 转写（可选）
   ├── mock       组卷器、面试循环、追问决策、报告、导出
   ├── stats      打卡、统计
   └── settings
   │
   ├── SQLite（data/bagu.db，WAL 模式）
   ├── Ollama（localhost:11434）
   └── 只读：Interview.md、myNotes 的应用副本或自选本地目录
```

单进程，不需要消息队列、缓存或后台任务框架。判分和 ASR 是同步请求（前端显示等待状态）。

### 9.2 仓库目录

```
Halley/
├── Plan.md                 本文件
├── task.md                 任务进度和每个任务的说明
├── README.md
├── pyproject.toml
├── backend/
│   └── bagu/
│       ├── main.py          FastAPI 入口，托管 frontend/dist
│       ├── cli.py           `bagu` 命令：启动、打开浏览器、导入
│       ├── config.py
│       ├── db.py            建表、连接
│       ├── models.py        数据模型
│       ├── importer/        parser.py, sources.py, frequency.py, tiers.py, sync.py, packs.py
│       ├── scheduler/       ebbinghaus.py, daily.py, weak.py
│       ├── grading/         base.py, ollama.py, mock.py, prompts/
│       ├── asr.py           本地语音识别
│       ├── mock/            composer.py, loop.py, decider.py, report.py, export.py
│       ├── stats/           checkin.py, stats.py
│       └── api/             各模块路由
├── backend/tests/
├── frontend/
│   ├── package.json
│   └── src/
│       ├── pages/           Today, Practice, Mock, MockReport, Bank, Stats, Import, Settings
│       ├── components/      QuestionCard, McqPanel, VoiceRecorder, ResultPanel, Heatmap, ScopePicker ...
│       └── api/
├── docs/                   review.md, dependencies.md, spike.md
└── data/                   运行时生成：bagu.db、audio/、exports/、packs/（加入 .gitignore）
```

### 9.3 数据模型（SQLite）

```sql
-- 原始面经问法
CREATE TABLE source_ref (
  raw_id      TEXT PRIMARY KEY,      -- 如 ML-BD-Q045、EXP-006-Q18、ML-BYTE-P01
  company     TEXT NOT NULL,         -- 字节/腾讯/百度/未注明
  is_original INTEGER NOT NULL,      -- EXP 原题为 1
  count       INTEGER NOT NULL,      -- 篇数，没写记 1
  last_month  TEXT,                  -- 2026-10
  text        TEXT
);

CREATE TABLE question (
  id              TEXT PRIMARY KEY,  -- Java-2.1
  kind            TEXT NOT NULL,     -- bagu / project
  category        TEXT NOT NULL,     -- Java / MySQL / SH / Polaris ...
  topic_no        INTEGER NOT NULL,
  topic_title     TEXT NOT NULL,
  topic_total     INTEGER,           -- topics.md 合计（项目题为空）
  title           TEXT NOT NULL,
  answer_short    TEXT NOT NULL,     -- 30 秒版
  answer_detail   TEXT,
  points          TEXT NOT NULL,     -- JSON 数组
  follow_ups      TEXT,              -- JSON：[{q, a}]
  freq            INTEGER NOT NULL,
  freq_by_company TEXT NOT NULL,     -- JSON
  exp_sets        INTEGER NOT NULL,
  tier            TEXT NOT NULL,     -- core / common / extended
  planned         INTEGER DEFAULT 0,
  hook            INTEGER DEFAULT 0,
  needs_points    INTEGER DEFAULT 0,
  file_warning    TEXT,
  content_hash    TEXT NOT NULL,
  active          INTEGER DEFAULT 1,
  updated_at      TEXT NOT NULL
);

CREATE TABLE question_source (
  question_id TEXT REFERENCES question(id),
  raw_id      TEXT,                  -- 可能找不到对应 source_ref，保留以便报告
  PRIMARY KEY (question_id, raw_id)
);

CREATE TABLE question_history (
  id INTEGER PRIMARY KEY, question_id TEXT, content_hash TEXT, snapshot TEXT, replaced_at TEXT
);

CREATE TABLE mcq (
  id           INTEGER PRIMARY KEY,
  question_id  TEXT REFERENCES question(id),
  type         TEXT NOT NULL,        -- single / multiple
  stem         TEXT NOT NULL,
  options      TEXT NOT NULL,        -- JSON
  answer       TEXT NOT NULL,        -- JSON 下标数组
  explanations TEXT NOT NULL,
  point_refs   TEXT,
  pack_id      TEXT NOT NULL,
  retired      INTEGER DEFAULT 0
);

CREATE TABLE review_state (
  question_id TEXT PRIMARY KEY REFERENCES question(id),
  stage       INTEGER NOT NULL DEFAULT 0,
  level       INTEGER NOT NULL DEFAULT 0,  -- 0..3
  next_due    TEXT,                        -- 日期
  reps        INTEGER DEFAULT 0,
  lapses      INTEGER DEFAULT 0,
  last_result TEXT,                        -- pass / fail
  last_at     TEXT
);

CREATE TABLE session (
  id INTEGER PRIMARY KEY,
  type TEXT NOT NULL,                -- daily / drill / sweep / mock
  config TEXT NOT NULL,              -- JSON
  started_at TEXT NOT NULL, ended_at TEXT, summary TEXT
);

CREATE TABLE attempt (
  id INTEGER PRIMARY KEY,
  session_id INTEGER REFERENCES session(id),
  question_id TEXT REFERENCES question(id),
  mode TEXT NOT NULL,                -- mcq / points / text / self
  mcq_id INTEGER,
  answer_text TEXT,
  passed INTEGER NOT NULL,
  score REAL,
  grade_detail TEXT,                 -- JSON GradeResult
  grader TEXT,                       -- 模型名或 mock / self
  asr_ms INTEGER, grade_ms INTEGER,
  stage_before INTEGER, stage_after INTEGER,
  created_at TEXT NOT NULL
);

CREATE TABLE mock_turn (
  id INTEGER PRIMARY KEY,
  session_id INTEGER REFERENCES session(id),
  seq INTEGER NOT NULL,
  question_id TEXT NOT NULL,
  parent_turn_id INTEGER,            -- 追问指向主问题那一轮
  attempt_id INTEGER REFERENCES attempt(id),
  decision TEXT                      -- JSON：action、question_id、reason、by(model/rule)
);

CREATE TABLE checkin_day (
  day TEXT PRIMARY KEY, answered INTEGER, goal INTEGER, minutes INTEGER
);

CREATE TABLE import_run (
  id INTEGER PRIMARY KEY, repo TEXT, commit_sha TEXT, stats TEXT, warnings TEXT, created_at TEXT
);

CREATE TABLE setting (key TEXT PRIMARY KEY, value TEXT);
```

### 9.4 API

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 后端、数据库、Ollama、ASR 的状态 |
| POST | `/api/import/preview` | 解析仓库，返回差异预览和警告 |
| POST | `/api/import/apply` | 写入同步结果 |
| GET | `/api/import/runs` | 历史导入记录 |
| POST | `/api/packs/mcq/export` | 生成选择题生成包，返回文件夹路径 |
| POST | `/api/packs/mcq/import` | 上传 output.json，返回校验报告 |
| POST | `/api/packs/project/export` / `import` | 项目题生成包 |
| GET | `/api/questions` | 题库列表，支持 tier、category、company、kind、level、q 关键词 |
| GET | `/api/questions/{id}` | 题详情：答案、得分点、来源原题、按公司次数、作答历史、选择题 |
| GET | `/api/today` | 今日任务、打卡、薄弱点 |
| POST | `/api/sessions` | 开始练习会话（daily / drill / sweep），返回题单 |
| GET | `/api/sessions/{id}/next` | 下一题（含 suggested_mode） |
| POST | `/api/attempts` | 提交作答（mcq / text / self），返回判分和结果 |
| POST | `/api/turns/{turn}/points` | 查看本轮多选要点，不产生作答 |
| GET | `/api/asr` | 检查本机可选转写依赖 |
| POST | `/api/asr` | 上传音频，返回转写文本 |
| POST | `/api/mock` | 开始模拟面试，返回题单 |
| POST | `/api/mock/{id}/answer` | 提交一轮回答，返回判分和下一步决策 |
| GET | `/api/mock/{id}/report` | 报告 |
| POST | `/api/mock/{id}/export` | 导出 Markdown |
| GET | `/api/stats` | 统计页数据 |
| GET/PUT | `/api/settings` | 设置 |

---

## 10. 前端

### 10.1 总体

- 左侧固定导航：今日、练习、模拟面试、题库、统计、导入、设置。
- 浅色/深色跟随系统。字体系统默认。中文界面。
- 桌面宽屏优先（≥ 1280px），不做手机适配。
- 所有作答相关操作都有快捷键，页面右下角有"?"显示快捷键表。

### 10.2 页面

**今日（首页）**
- 顶部一行：连续打卡天数、今日进度（已答 / 目标）、当前层级范围（例如"核心 131 道，已学 46"）。
- 主卡片：今日到期 N、新题 M、预计用时；大按钮"开始今日任务"；次按钮"扫盲区（扩展题 10 道）"。
- 年度格子图。
- 薄弱知识点 Top 5，每个一行：知识点名、通过率、"练这个"按钮。
- 层级扩展提示（§5.4 第 4 条）出现时显示在主卡片上方。

**练习**
- 左栏（可收起）：范围选择 `ScopePicker`（层级多选、分类多选、公司单选、项目多选、"只刷错题"/"只刷未学"开关）+ 开始按钮。
- 中间 `QuestionCard`：
  - 顶部：题号、知识点、层级标签（核心/常考/扩展）、freq、`planned` 标记、作答方式切换（自己回答 T / 要点多选 P / 离线选择题 M / 自评 S）。
  - 题目大字显示。
  - 作答区按方式切换：
    - `McqPanel`：4 个选项，单选/多选标识。
    - `VoiceRecorder`：回答框内的可选录音按钮（点击开关）、录音时长、转写中状态、转写文本框（可编辑）、提交。
    - 手打：多行文本框，Cmd+Enter 提交。
    - 自评：翻面后点"会 / 模糊 / 不会"。
  - `ResultPanel`：按 §6.4 的顺序；判分中显示进度，判分失败显示"改用自评"。
  - 最底部"下一题"按钮（→ 键）。
- 右栏：本组进度条、已答对/错数、本题来源原题列表（可折叠，显示公司和篇数）。

**模拟面试**
- 配置页：公司、方向、时长、是否含项目、作答方式、层级范围，"开始面试"。
- 面试页：对话式布局。面试官的问题在左，Kevin 的回答在右；每轮判分结果作为一张可折叠卡片插在回答下方（格式同 §6.4）；底部是录音/输入区；顶部显示用时和第几题，右侧小栏是题单进度（只显示知识点，不剧透题目）。
- 报告页：总览数字、按分类通过率条形图、每题明细表、"没通过的题明天复习"按钮、"导出 Markdown"按钮。

**题库**
- 表格：题号、题目、知识点、层级、freq、各公司次数、掌握级别、阶段、下次复习日期。可排序、筛选、搜索。
- 点行打开右侧抽屉：参考答案、得分点、展开版、来源原题（原文、公司、篇数、最近月份）、选择题列表、作答历史。
- 顶部显示 §4.3 第 7 条的口径说明。

**统计**
- 层级覆盖：核心/常考/扩展各自 L0–L3 的数量（堆叠条）。
- 分类掌握度：每个分类的 L2 以上占比。
- 最近 30 天每天作答数和通过率。
- 错题榜：lapses 最多的 20 题。

**导入**
- 仓库路径、上次同步的 commit 和时间、"同步"按钮。
- 差异预览：新增 / 修改 / 删除三栏，警告列表（找不到的来源 ID、缺得分点的题、文件级警告）。确认后写入。
- 生成包：选择层级和分类 → "导出选择题生成包" → 显示文件夹路径和给 Codex / Claude Code 的一句话说明；"上传 output.json" → 校验报告。
- 项目题生成包：同上。

**设置**
- 判分模型：base_url、模型名、超时、"测试连接"按钮、"只用本地模型"开关。
- ASR 使用本机可用模型，语音按钮按需检查，不保存录音。
- 学习：每日目标、新题上限、间隔表、通过阈值、层级阈值（改了以后提示"重新计算层级"）。
- 数据：仓库路径、数据库备份（用 sqlite3.Connection.backup 在线备份 到 `data/backups/`）。

---

## 11. 技术栈

| 层 | 选择 | 理由 |
|---|---|---|
| 后端 | Python 3.12 + FastAPI + Pydantic v2 | 本地 ASR 库都是 Python；Kevin 用过 FastAPI |
| 数据库 | SQLite（标准库 sqlite3 或 SQLAlchemy 2 Core，Codex 选一个并说明） | 单用户本地，零运维 |
| 模型调用 | httpx | 直接调 Ollama 的 OpenAI 兼容接口，不引入 LangChain |
| ASR | whisper.cpp（可选，后续 T0.2 对比其他引擎） | 本地、中文可用 |
| 音频转换 | ffmpeg（Kevin 用 Homebrew 安装，写进 README 前置条件） | 浏览器录音是 webm |
| 前端 | React + TypeScript + Vite + CSS + React Router + fetch | Kevin 会一点 React；不引入组件库也能做 |
| 图表 | 格子图手写 SVG；其他图用一个轻量图表库（Codex 选，写进 dependencies.md） | |
| 包管理 | uv（Python）、npm（前端） | |
| 测试 | pytest；前端 vitest（只测纯逻辑组件） | |
| 启动 | `bagu` 命令（argparse）：构建好的前端由 FastAPI 托管，启动后自动打开浏览器 | 与 OfferForge 的 `offer` 用法一致 |

端口默认 8791（OfferForge 用 8790，两者可同时开）。所有依赖版本在 T0.1 锁定，写进 `docs/dependencies.md`。

---

## 12. 工程约束

1. 代码注释、文档、界面文字用中文；标识符用英文。
2. 每个任务完成时：代码 + 测试 + 实际运行结果（命令和输出摘要）+ 说明，写进 `task.md`，再开始下一个。
3. 不编造数据：导入报告、实测延迟、题数都来自真实运行；没测的写"未验证"。
4. 不得回写源仓库和用户本地克隆。仅更新应用管理的 data/sources/ 副本。
5. 仅主动同步远程题源时允许系统 Git 访问配置的 GitHub 仓库；作答、判分与常规启动不请求外网。
6. 纯函数优先：频率计算、分级、调度、组卷、追问校验都写成不依赖数据库的纯函数，单独测试。
7. 不加计划外组件（不加 Redis、MQ、向量库、LangChain、用户系统）。
8. 数据库结构变更用编号的 SQL 迁移文件（`backend/bagu/migrations/001_init.sql` ……），启动时自动执行。

---

## 13. 任务拆分与验收

### V0 骨架

**T0.1 仓库骨架**
- 内容：目录结构、pyproject、前端脚手架、`bagu` 命令、`/api/health`、FastAPI 托管前端、迁移机制、README（含前置条件：Python 3.12、uv、Node、ffmpeg、Ollama）。
- 验收：`bagu` 启动后浏览器打开首页占位页；`/api/health` 返回数据库正常；pytest 通过。


### V1 题库导入

**T1.1 速记解析器**
- 内容：§4.2 全部规则；八股和项目两类文件。
- 验收：单元测试覆盖：普通题、多来源、项目题追问、缺得分点、文件级警告、"计划中"标记、跳过"接回项目"段。集成测试题数与 `grep -c '^### '` 一致。

**T1.2 原始问法解析**
- 内容：解析 topics-detail.md 和 project-questions.md 第一节，得到 `source_ref`。
- 验收：测试覆盖有篇数/无篇数、各公司前缀、EXP 未注明公司；集成测试打印 raw_id 总数并与文件里反引号 ID 行数对照。

**T1.3 来源频次与分级**
- 内容：§4.3、§4.4，阈值可配。
- 验收：纯函数测试；对真实仓库跑出导入报告：每层题数、找不到的来源 ID 列表、每层随机 5 道题的 freq 明细（可人工核对）。在 task.md 里和 §4.4 的参考数字对照。

**T1.4 增量同步**
- 内容：§4.5，含 `question_history` 和 `import_run`。
- 验收：测试：新增、修改（复习状态保留、阶段降一档）、删除（active=false）；重复同步无差异。

**T1.5 导入页**
- 内容：导入 API + 前端导入页（差异预览、警告、确认写入）。
- 验收：Kevin 在页面上完成一次真实同步，截图写进 task.md。

### V2 练习核心

**T2.1 调度器**
- 内容：§5.1–§5.4 的纯函数（阶段推进、作答方式门槛、suggested_mode、每日组题、逐步扩展判断、扫盲区）。
- 验收：测试覆盖间隔表、答错回退、阶段 ≥ 3 时选择题不推进、到期题超额顺延、同知识点新题上限、凌晨 4 点日期切换。

**T2.2 练习会话 + 自评 + 手打**
- 内容：会话 API、作答记录、练习页（范围选择、题卡、自评、手打），手打接入本地 Ollama，测试使用隔离的 MockTransport，失败可改自评。
- 验收：能完成一组 10 道题的练习，数据库里 attempt 和 review_state 正确；结果区按 §6.4 顺序显示。

**T2.3 选择题生成包**
- 内容：§4.6 导出、校验、导入；导入页对应 UI。
- 验收：用 2 道真实题手写一个合法 output.json 和一个含 5 种错误的 output.json，校验报告正确；Kevin 用 Codex 或 Claude Code 跑一个真实批次并导入成功（结果写进 task.md）。

**T2.4 选择题模式**
- 内容：`McqPanel`、轮换规则、选项解释展示、快捷键。
- 验收：有选择题的题默认用选择题，答完显示解释和参考答案；多选判对错正确。

**T2.5 今日页**
- 内容：今日任务卡、开始今日任务、扫盲区按钮、层级扩展提示（格子图和薄弱点在 V4）。
- 验收：首页数字与数据库一致。

### V3 判分与语音

**T0.2 本地模型实测（门槛任务）**
- 内容：写 `scripts/spike_asr.py` 和 `scripts/spike_grade.py`。Kevin 录 3 段中文回答（30 秒、60 秒、90 秒），用本机 whisper-cli 转写，另按条件对比 mlx-whisper 和 faster-whisper，记录耗时和明显错字；用 Ollama 当前模型对 5 道题判分，记录耗时和 JSON 是否合法。
- 验收：`docs/spike.md` 写出真实数字和结论（默认 ASR 引擎与模型、判分超时设置）。如果判分太慢或 JSON 经常不合法，在这里提出调整方案，等 Kevin 确认再继续。


**T3.1 Ollama 判分**
- 内容：§6.3 全部：Grader 接口、OllamaGrader、`<think>` 剥离、校验重试、超时、只用本地开关、提示词模板。
- 验收：用 `MockTransport` 测试正常、JSON 非法后重试成功、两次失败、超时、拒绝非本机 base_url；接真实 Ollama 跑 5 道题，记录耗时。

**T3.2 结果展示完善**
- 内容：得分点 ✅🟡❌、errors 红色、判分失败改用自评。
- 验收：手打作答走真实判分，界面顺序和内容符合 §6.4。

**T3.3 可选语音输入**
- 内容：`/api/asr`、ffmpeg 转换、ASR 引擎（T0.2 选定的默认 + 备用）、`VoiceRecorder` 组件、转写可编辑、录音自动清理。
- 验收：在 Kevin 的 Mac 上完成 5 道题的语音作答，记录转写耗时和判分耗时。

### V4 打卡与统计

**T4.1 打卡与格子图**
- 验收：手动造 60 天数据测试连续天数计算；首页格子图显示正确。

**T4.2 题库页**
- 验收：筛选、排序、搜索可用；抽屉显示来源原题和作答历史。

**T4.3 统计页与薄弱点**
- 验收：薄弱点只统计答过 ≥ 3 次的知识点；"练这个"能开对应题组。

### V5 模拟面试

**T5.1 组卷器**
- 内容：§7.1 纯函数。
- 验收：测试：时长与题量、项目比例、方向过滤与权重倍数、7 天内不重复、按公司权重（固定随机种子下结果可复现）。

**T5.2 面试循环与追问决策**
- 内容：§7.2，模型决策 + 校验器 + 规则兜底，每轮记录 `decision.by`。
- 验收：测试：模型返回池外 ID、重复 ID、深度超限、超时都落到规则；真实跑一场 30 分钟面试，task.md 记录模型决策和规则兜底各发生了几次。

**T5.3 面试页与报告**
- 内容：配置页、对话页、报告页、导出 Markdown（§7.3）。
- 验收：一场面试完整走完；导出文件只写中文且文件名符合约定。

### V6 选做（核心完成后再说）

- T6.1 从 myNotes `questions/knowledge.md` 迁移 OfferForge 的"状态""复习"记录（解析格式在 convert.py 的 `old_state` 里有参考）。
- T6.2 项目题生成包（§4.7）。
- T6.3 把错题导出成 Interview.md `mistakes/` 格式的文件（只生成，不写仓库）。
- T6.4 MJ2612 批次接入（等 Interview.md 把它并进 index 后再做）。

---

## 14. 已定决定与待确认

### 14.1 Kevin 已确认（2026-12-29）

- 只做 Mac，本地网页版。
- 题目范围可选高频或全范围；按来源频次分核心、常考、扩展三层，逐步扩展，另有扫盲区。
- 只要在面经里经常出现，就一定进核心（§4.4 的三条"或"规则）。
- 作答可混用选择题、语音、手打；语音识别和判分都用本地模型。
- 打卡机制和艾宾浩斯复习保留。
- 面试版要点和选择题由 Codex / Claude Code 生成后导入。

### 14.2 Claude 定的默认值（Kevin 可以改）

- 30 秒版和得分点直接用现有内容（速记里已有 30 秒版，`points_all.json` 已有 415 道题的得分点），生成包只生成选择题。
- 通过阈值 0.7；每日目标 20 题、新题上限 8；阶段 ≥ 3 必须语音或手打。
- 模拟面试每题平均 4 分钟、项目题占 40%、追问最多 2 层。
- 端口 8791，命令 `bagu`。
- 不导入算法题。

### 14.3 技术决定

- SQLite 使用标准库 sqlite3。
- 格子图用 SVG，其他图按需要引入 Chart.js。
- mlx-whisper 与 faster-whisper 的具体安装方式和默认模型（T0.2 实测后定）。

---

## 15. 风险

| 风险 | 影响 | 处理 |
|---|---|---|
| 本地 35B 模型判分慢 | 每题等十几秒以上，打断节奏 | T0.2 先实测；选择题模式不需要判分；判分时可以先看参考答案 |
| 模型 JSON 输出不稳定（思考模式） | 判分失败 | 剥离 `<think>`、校验重试、失败改自评 |
| 来源频次有重复计数 | 字节题层级偏高 | 题库页写明口径；阈值可调 |
| 速记内容过时（Polaris 已标待重写） | 项目题答案不准 | 按项目顶部过时警告自动停用，警告删除后同步恢复 |
| 生成的选择题有错 | 学到错的东西 | 只能依据 30 秒版和得分点出题；题详情页可以"标记有误"并停用该选择题（`retired`） |
