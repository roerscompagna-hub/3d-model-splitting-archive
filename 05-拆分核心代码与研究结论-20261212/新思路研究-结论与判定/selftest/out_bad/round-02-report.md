# 判定报告 R2 — 反例自测

- 时间：2026-12-02T17:53:35+08:00
- 断言总数：8
- 失败项：5
- 状态：**stalled** — 连续两轮失败项集合无变化，提前停止

## 失败项（原文回传）

| check | expected | actual | delta | severity | evidence |
|---|---|---|---|---|---|
| 结论有可溯源 source_id | true |  | null | blocker | selftest/bad.json#evidence.source_id |
| 证据有页码或实测定位 | true |  | null | blocker | selftest/bad.json#evidence.locator |
| 拆合判据含装配工时/后处理成本/失败率 | ["economics.assembly_time", "economics.postprocess_cost", "economics.failure_rate"] | {"missing": ["economics.assembly_time", "economics.postprocess_cost", "economics.failure_rate"]} | null | blocker | selftest/bad.json#economics |
| 置信度不低于 0.6 | 0.6 | 0.0 | 0.6 | blocker | selftest/bad.json#confidence |
| 列出了反例或失效条件 | true | [] | null | blocker | selftest/bad.json#counterexamples |

> 缺口报告：以上断言未通过，禁止把本轮产物当成功答案。
