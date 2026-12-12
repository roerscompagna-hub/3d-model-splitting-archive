# 交接目录（研究对话 → 网站对话）

## 铁律

1. **只有研究对话能写 `handoff/`，且只有它有权把 `status` 从 `draft` 升到 `verified`。**
2. **网站对话只读 `status=verified` 的条目；draft 一律不实现。**
3. 网站对话发现问题 → 写 `feedback/vN.json`，**不改研究结论**。
4. 更正旧条目：新增一条 draft 条目，`supersedes` 指向旧条目 id；**并在旧条目本体加 `warnings` 就地标记**（日期 + mark + evidence + current + rule），同时更新 `corrections.jsonl` 与第二大脑错误台账。**绝不覆盖原文件**（§9）：旁挂台账不能替代就地标记。
5. 文件名：`D-序号_日期_短英文.json`，例 `D-001_20261202_decision-triplet.json`；一旦发布不改名、不删。

## 一条结论的完整字段

见 `<LOCAL_PATH>\.workbuddy\skills\fdm-print-decision-research\assets\handoff.template.json`。

必填：`version / id / status / claim / process / confidence / evidence{source_id, locator, data} / boundaries / counterexamples / supersedes / economics{assembly_time, postprocess_cost, failure_rate}`。

## 判定门禁

网站对话实现前，必须对每个 verified 条目重跑：

```bash
python <LOCAL_PATH>/.workbuddy/skills/fdm-print-decision-research/scripts/verdict.py \
  --manifest handoff/D-xxx.json \
  --checks <LOCAL_PATH>/.workbuddy/skills/fdm-print-decision-research/assets/checks.template.json \
  --out <报告目录> --round 1 --label "交接验收"
```

退出码 0 = pass 才可实现；2 = 有缺口，退回研究对话。

## 当前状态

（尚无条目——等第一轮真实研究产出）

## 2026-12-02 复查后更正

- D-002 已被 D-003 supersede（见 `corrections.jsonl` C-001）：D-002 用文字说明凑过三件套断言、source_id 分号拼接且含臆造 DOI，判定 pass 是假绿灯。
- D-002 原文保留不改；**网站对话禁止实现 D-002**。
- 断言模板已加严：`numeric` / `all_numeric` op，`claim_source` 改为 DOI 格式正则。

## 2026-12-02 R004 新增

- D-004（draft）：失败风险按件数复合 `P=1−(1−p)^n`，p 取实测值（开放 0.411 / 受控 0.194）；supersede D-003（见 corrections.jsonl C-003）。
- D-003 原文保留不改；**网站对话禁止实现 D-003**，D-004 也仍是 draft，需 ingest 确认后才可升 verified。
- 断言模板新增 `all_doi`（辅助来源逐条校验）与失败率上下界；`all_doi` 对「未声明辅助来源」放行，避免误杀单源结论。

## 2026-12-02 R005 新增

- D-005（draft）：净收益门槛 `s > n·a·k/T0 + R(n,p)`，含 s_min 与临界 p 敏感性表；不 supersede D-004，是在其上扩展。
- 开放工作室 p=0.411 下任意 n≥2 均不满足门槛（风险项本身超过 30% 节省上界）；受控 p=0.194 仅模型 B + n=2 + k≤1 + T0>4.72h 可行。
- 模型 A（整批报废）与 B（单件重打）互斥，必须先判定流程属于哪种；a/T0/k 均为示例参数，非实测费率。

## 2026-12-02 修复轮：§9 就地标记补齐

- D-002 原文加 `warnings`（⚠️ 已证伪：文字凑数值 + 臆造 DOI）；D-003 原文加 `warnings`（⚠️ 已过时：failure_rate=0.1 无出处）。
- 两个 `warnings` 都带日期、判错依据、现结论位置与禁止实现规则；claim/economics 等原字段一字未改。
- 第二大脑 `ErrorAsExperience` 台账新增 L 节 5 条，覆盖假绿灯、臆造 DOI、失败率常数、工艺限定、空转断言。

## 2026-12-02 复查补修：verified 入库门禁

- 判定器新增 `ingest_gate` 断言（第 14 条）：`status=verified` 时必须有 `verification.ingest_confirmed=true` 与非空 `verification.page`；draft/superseded 不适用。反例「无入库证据却标 verified」被拦，带证据的 verified 通过，D-004/D-005 不误杀。
- `handoff.template.json` 增加 `verification` 字段；SKILL.md 同步写明 verified 不是模型可自封的标签。
- D-000 加 `warnings`：合成自测夹具，economics 故意填文字，网站禁止实现。
- `decide_state` 改为按轮号排序比较，防补跑/乱序执行误判 stalled；checks 增加未知 op 预检。

## 2026-12-02 R006 新增

- D-006（draft）：双账 + 失败归属混合模型 `s_time + μ·m_save > n·a·k/T0 + f_A·[1−(1−p)^n] + (1−f_A)·p`。不 supersede D-005，是在其上扩展；D-005 原文加 `warnings` 标记「只算时间账」边界。
- 支撑侧节省（支撑材料 ≤−87%、总机时 ≤−33%）来自可重构平台/树状支撑/multi-cell 床等**硬件与切片策略**，只能当上界类比，禁止冒充拆件实测收益。
- `f_A`（整批报废失败占比）文献给不出，必须实测 `failure_log.recovery_scope ∈ {batch, part, repair, none}`；逐层 vs 逐件打印会改变判据，不能先验固定 A 或 B。
- μ（材料/机时成本比）未标定；D-006 只给翻转门槛，不给真实值。

## 2026-12-02 R007 新增

- 第②条（失败按件数复合）已 ingest 第二大脑，提交 `1fa4585`；源为本库推导构件，非新论文。
- 最小实测方案在 `runs/R007/measurement-plan.md|json`：f_A 靠 `failure_log.recovery_scope` 按 `slicing_mode` 分层统计（e=0.20 需 25 次失败事件）；μ 按 `M0·c/(rate·T0)` 采集且双口径报告。
- **口径硬约束**：μ / k / s_time 三处必须共用同一 `rate_machine` 定义；看护人工不得塞进 rate_machine（归 k 分子）。
- D-006 原文加 `warnings`：μ 是成本口径的函数，翻转门槛 0.185/0.463 只在示例口径下演示，未标定不得给单点结论。

## 2026-12-02 第③条入库 + 实测数据缺口

- 第②条（复合失败）、第③条（FDM 成本项结构，Seregi & Ficzere 2025）已 ingest 第二大脑，提交 `1fa4585` / `3d2e1a4`；第④条仍待确认。
- 只读核查 R007 实测输入：`.3mf` 只含几何无切片结果；多色手办 79.59g/153min 是估算、材料列是 100% 实心 PLA 上界；「一损俱损/只重打一件」是设计意图非失败记录；P4 未执行 ⇒ **f_A / μ 无实测值**，维持 null，禁止拿计划值填空。
- 第③条支持「看护人工不进 rate_machine」口径；但论文机时费也不含场地与购置，R007 的扩展口径不可冒称论文定义。论文金额为 HUF。
