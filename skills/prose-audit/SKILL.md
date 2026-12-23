---
name: prose-audit
description: >
  Read-only manuscript prose audit uniting three pre-submission text checks
  under one router: (1) Chinese academic AI-tone audit (12 tell classes +
  cross-domain metaphors, density scan, isolated review, regression-gated
  rewrite); (2) batch noun-term & jargon audit (5-signal extraction, parallel
  jargon-check batches, variant/drift grouping, construct fidelity &
  anti-sunk-cost checks); (3) defensive-writing (over-hedging) & bidirectional
  claim-calibration audit (section-conditional R1-R5 verdicts, hedge-density
  gradient, relocation map, over-claiming & self-deprecation checks). Run one
  mode or all applicable modes together. Triggers: "prose audit", "文本体检",
  "投稿前语言审计", "去AI味", "AI味太重", "检查AI腔", "audit AI tone",
  "term audit", "check terminology", "audit the jargon", "术语一致性",
  "hedge audit", "defensive writing check", "over-hedging", "防御性写作".
license: MIT
---

# prose-audit：论文文本只读审计（三合一路由）

## 定位与边界

- **管**：全稿或章节级的**只读文本体检**，覆盖三类高频学术写作病灶：
  1. **`ai-tone` 模式**（中文手稿去 AI 味）：12 类中文 AI 腔（Z1–Z12）与跨界比喻/非学术借词（`Z3-14`）；脚本确定性扫描 → 独立上下文只读审稿 → 用户确认后回归门控改写；
  2. **`terms` 模式**（中英文名词术语黑话与一致性）：五信号确定性提取 → `jargon-check` 分批并行审计 → 表面变体分组与跨文件/跨元素漂移复查；
  3. **`hedge` 模式**（防御性写作与双向立论校准）：Results/Abstract/Intro 退路从句、hedge 堆叠、分章密度梯度、搬迁地图，附带过度声称与缺陷式自贬排查；
  4. **`all` 模式**（投稿前全套文本体检）：按手稿语种并行或顺序运行全部适用模式（中文稿跑 `ai-tone` + `terms` + `hedge`；英文稿跑 `terms` + `hedge`），合并摘要结论，分节呈现各维度清单。
- **不管**：
  - 逐句语法/措辞/排版润色 → `paper-polishing`
  - 章节骨架起草或结构性重写 → `top-journal-writing`
  - 科学内容与实验设计同行评审 → `paper-review`
  - 参考文献真实性机核 → `reference-verifying`
  - 审稿意见逐条改稿与回复信 → `rebuttal`

## 共享硬红线（所有模式必须遵守）

1. **默认只读，不擅自改稿**：审计终点是结构化判定表 / 逐条改写清单，改与不改由作者裁决；仅当用户明确点选条目要求落地时，才执行外科式修改（`ai-tone` 改写受回归扫描门控）。
2. **事实只取自全稿，严禁编造**：不得虚构数字、文献或倍率；全稿查无实据的断言只能删除或降格为条件式表述，不向作者留 `⟨待补⟩` 索要槽位。
3. **反沉没成本裁决**：术语是否保留**只按领域公认度与构念忠实度判断**，绝不因「全文已出现多次、改动麻烦」而迁就；一旦废弃须提示全稿、图表与多格式导出件（如 `.docx`）彻底清零防回流。
4. **防过度审计与禁同义替换**：合法统计精度（R5）、标准学科术语枚举、真实算法步骤必须判 `KEEP`；严禁把显眼套话同义替换为次级套话。

## 路由表（按需读取对应参考手册，勿全量加载）

根据用户意图命中模式后，**只读取该模式对应的参考文档**再执行：

| 模式 | 典型触发意图 | 必读手册（渐进加载） | 配套脚本 / 词表 |
|---|---|---|---|
| **`ai-tone`** | 去 AI 味、检查 AI 腔、排查中文跨界比喻/公文腔、起草前查中文正向规范 | `references/ai-tone.md`<br>按需再读 `references/ai-tone-tells.md`、`references/ai-tone-reviewer-ticket.md`、`references/positive-style.md` | `scripts/scan_tells.py`<br>`scripts/build_baseline.py`<br>`data/rules_zh.jsonl` |
| **`terms`** | 审全篇名词术语、检查学术黑话、术语一致性、构念匹配、查代码/内部代号泄漏 | `references/term-audit.md`<br>派审独立子代理 `jargon-check` | `scripts/extract_terms.py`<br>`scripts/group_variants.py`<br>`data/excess_words.csv`<br>`data/common_words_10k.txt` |
| **`hedge`** | 防御性写作、检查 however/对冲词过多、Results 退路从句、过度声称或自贬标注 | `references/hedge-audit.md`<br>按需再读 `references/hedge-patterns.md` | Grep 主/副扫正则（见 `references/hedge-patterns.md`） |
| **`all`** | 投稿前文本体检、全维度语言/术语/风格审计 | 按手稿语种读取上述适用模式手册并统一汇总 | 合并执行各模式确定性扫描 |

## 多模式联跑协议（`all` 模式）

1. **语种判定**：检查手稿中文占比（CJK ≥ 30% 视为中文稿，运行 `ai-tone` + `terms` + `hedge`；英文稿运行 `terms` + `hedge`）。
2. **先跑确定性扫描**：一次性执行适用的脚本/Grep 扫描（零模型成本），汇总密度与候选统计。
3. **隔离审稿与汇总**：按各模式子手册完成独立判定（支持子代理环境可并行派发）；最终报告开头用 5 行以内总结各维度严重度与最优先处理的前 3 件事，后附各模式结构化清单，并停下等待用户裁决。
4. **跨模式冲突裁决与落地顺序**：当同一句同时命中多个模式时，统一按维度优先级裁决——**数字与立论按 `hedge` 定，术语与符号按 `terms`（及项目术语红线）定，句式与语域按 `ai-tone` 定**。尤其当 `ai-tone` 拟删中英文摘要/结论末尾的单句应用范围定位（`Z3-02`）而 `hedge` 判为对称 `KEEP` 时，以 `KEEP` 为准。用户确认改稿后的推荐落地顺序：`hedge → terms → ai-tone → scan_tells.py --compare`。
