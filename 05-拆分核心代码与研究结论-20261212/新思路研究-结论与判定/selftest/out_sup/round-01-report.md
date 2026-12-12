# 判定报告 R1

- 时间：2026-12-02T17:53:56+08:00
- 断言总数：8
- 失败项：1
- 状态：**continue** — 失败项有变化且预算未耗尽

## 失败项（原文回传）

| check | expected | actual | delta | severity | evidence |
|---|---|---|---|---|---|
| §9 覆盖式改写防护：标 superseded 时必须指向更正条目 | supersedes 非空且非自引用 | {"trigger": "superseded", "ref": null, "applied": true} | null | blocker | selftest/superseded_bad.json#supersedes |

> 缺口报告：以上断言未通过，禁止把本轮产物当成功答案。
