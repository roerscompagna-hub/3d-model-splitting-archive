# 阶段18：pipeline-evolver 自迭代 skill 建造与端到端自测

日期：2026-12-03
触发：用户要求"把整个流程做成自动迭代 skill，自动整理问题、反思、优化接下来的问题"

---

## 一、交付物

新 skill：`<LOCAL_PATH>/.workbuddy/skills/pipeline-evolver/`（8 个文件）

| 文件 | 作用 |
|---|---|
| `SKILL.md` | 六步闭环：跑→验→记→思→优→查；判定权在脚本不在模型 |
| `references/geometry-gate.md` | 几何保真四门禁原理 + STEP 带色转换链 |
| `references/iteration-protocol.md` | 问题 schema / 路由表 / 三态判定 |
| `references/lessons.md` | 经验台账（L-001 BOLT01 假绿灯等 5 条） |
| `scripts/geometry_gate.py` | 可运行几何门禁（体数/体积/体采样/型面签名） |
| `scripts/iterate.py` | capture / reflect / verdict 三个子命令 |
| `assets/problems.template.jsonl`、`verdict.template.json` | 模板 |

独立 skill：**不混入** `fdm-print-decision-research`（研究对话）或网站报价对话。

## 二、为什么先建几何门禁

BOLT01 事故证明流水线可以在形式断言全绿时几何全错：
- 输入 11 个独立水密实体（euler=22）的 CAD 装配体
- `solidify()` 直通条件 `euler==2` 不满足 → `binary_fill_holes` 填实零件间隙
- 体素 39,216→198,039（5.05×），11 件熔成 1 块，体积 +12%
- 而报告只验了"7 色 / 全水密 / 质量守恒 / 支撑降幅"——**没有一条验形状**

所以新 skill 把几何一致性设为 blocker：体数守恒、体积守恒、体采样重合率 ≥0.9999、型面分组面积 L1≤0.15。明确不用面数比、不只看体积。

## 三、端到端自测（用 BOLT01 真实产物）

| 步骤 | 命令 | 结果 |
|---|---|---|
| ① 几何门禁（原错误流程 A） | `geometry_gate.py --input BOLT01_colored.glb --output A/assembly.glb` | **FAIL**，3 blocker：volume 0.391 / overlap 0.627 / signature 0.524 |
| ② 原文入库 | `iterate.py capture --gate gate_A.json --round 1` | 3 条问题，完整原文 `raw` 保留，kind 全为 `geometry_drift` |
| ③ 反思路由 | `iterate.py reflect` | 根因=多实体被重铸填孔；自动产出 4 条动作，首条"判定输入模型类型"，第 2 条"已分件装配体跳过 solidify 与按色拆件" |
| ④ 三态（未修复时） | `iterate.py verdict` | `in_progress`（有确定动作，不是耗尽） |
| ⑤ 执行修正 | 保留 11 原始实体直接摆盘，不调 solidify | assembly 保位 + packed 摆盘 |
| ⑥ 重跑门禁（E_fixed） | `geometry_gate.py --output E_fixed/assembly.glb` | **PASS**，0 failures |
| ⑦ 标记 resolved + 终判 | 写 resolution（原文 raw 不删）→ `verdict` | **PASS**，无 open 失败项 |

**这是完整闭环的实证**：假绿灯被抓 → 原文记账 → 自动反思出正确动作 → 执行 → 验证通过 → 三态收敛。

## 四、过程中抓到并修正的真问题

1. **门禁 API 错**：`Trimesh.contains_points` 不存在；`contains()` 依赖未装的 rtree。→ 改用 VoxelGrid 体素矩阵 + `binary_fill_holes`，不依赖 rtree。
2. **VoxelGrid 无 origin**：用 `bounds[0]` 对齐不同 mesh。
3. **JSON 序列化 numpy**：`json.dump(default=str)`。
4. **比对文件用错**：`packed.glb` 带摆盘位移旋转，不能用于几何比对；必须用 `assembly.glb`（原坐标系）。E_fixed 初版把 assembly 也摆盘导致误判 FAIL，修正为 assembly 保位后 PASS。
5. **verdict 逻辑缺陷**：有可执行动作时误判 `exhausted`。→ 增加 `in_progress` 过渡态，避免把可修复问题当耗尽。
6. **`--align` 选项**：整体平移对齐，但只消除整体位移不消除逐件重排——已在 docstring 标明边界。

## 五、状态

- skill 8 文件全部就位，两个脚本均可运行并经 BOLT01 真实数据验证。
- 自测产物：`pipeline-evolver/BOLT01/` 下 `problems.jsonl`（3 条，原文保留、状态 resolved）、`next-actions.json`、`verdict.json`（PASS）。
- 报告：`reports/BOLT01装配体_全流程实跑_20261203.md` 为被更正的旧报告（需按 §9 加 warning，本轮未改其原文）。
- 下一轮若要真正修 pipeline 本体：把路由动作写进 `pipeline.py`（入口识别已分件装配体 → 跳过 solidify/按色拆件），而非只在 E_fixed 里手工绕过。

## 六、一句话结论

按用户要求建成了 `pipeline-evolver` 自迭代 skill，并用 BOLT01 假绿灯做了端到端自测：**原错误流程被门禁判 FAIL（3 blocker）→ 自动反思路由出"跳过 solidify"→ 执行后门禁 PASS → 三态 PASS**，闭环成立。过程中修正了 6 个真问题（API/依赖/序列化/比对文件/判定逻辑/对齐边界），经验已入台账。
