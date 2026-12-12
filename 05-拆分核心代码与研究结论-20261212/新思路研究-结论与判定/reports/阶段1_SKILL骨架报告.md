# 阶段 1 报告：研究 skill 骨架与 SKILL.md

- 日期：2026-12-02 17:50
- 状态：✅ 完成
- 产物：`<LOCAL_PATH>\.workbuddy\skills\fdm-print-decision-research\SKILL.md`

## 本阶段做了什么

1. 创建用户级 skill 目录 `fdm-print-decision-research`（跨项目可用）。
2. 写好 `SKILL.md`，把之前讨论的边界、铁律、迭代引擎、交接协议全部固化成 skill 指令：
   - **定位**：研究对象是新思路本身，不为网站裁剪学习范围；不改网站代码、不碰接口（用户明确置后）。
   - **开工前置**：先读 `AGENTS.md` → 先查第二大脑 → 一次一源 → 阶段性进展及时 ingest → §9 不删只标。
   - **五环**：体检 → 拆/合 → 方向 → 排版 → 报价，核心是「算总账」。
   - **迭代循环**：四框（decide / act-lit / act-criteria / verify），模型不自评，判定只认文件，失败项原文回传，三态终止。
   - **交接协议**：研究对话才有权标 verified，网站对话只读 verified；每条结论 10 个必填字段。
   - **每阶段出报告**：写入本目录并展示。
   - **证据纪律**：source_id + 页码/实测、process=FDM、经济量三件套、confidence 必填。

## 核查结论（支撑设计决定）

- 本地工作台 `http://127.0.0.1:8765/` 在线，`/taskbox` 返回 200，可直接复用其 HTTP API 做迭代引擎。
- `taskbox-workbench` 的 `loop.py` 纯脚本内核也可用，支持 `eq/ne/gte/lte/contains/tolerance` 六种断言——**弱于研究需求**，所以扩展断言（evidence 存在、process=FDM、supersedes 非空、经济量三件套）另写 `verdict.py`，不改造原内核。

## 下一步

写 `references/` 四份知识底座文件 + `scripts/verdict.py`，并用样例 manifest 自测。
