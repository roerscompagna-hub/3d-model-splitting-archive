# 反馈目录（网站对话 → 研究对话）

## 用途

网站对话在实现/验证 verified 结论时，发现「结论在本站场景下不适用」，**写反馈，不改研究条目**。

## 文件格式

文件名：`vN_日期_短英文.json`，例 `v001_20261205_layout-conflict.json`。

```json
{
  "version": "1",
  "date": "2026-12-05",
  "from": "website-dialogue",
  "ref_handoff_id": "D-001",
  "issue": "结论在本站哪个场景下失效",
  "evidence": "实测数据/截图路径/报错",
  "request": "希望研究对话复核什么",
  "status": "open"
}
```

## 研究对话的处理

- 收到 feedback → 当作新一轮研究的输入，进 `decide` 框分派
- 若复核确认旧结论有问题：按 §9 **新增**更正条目 + `supersedes` 指向旧 id，不删不改原文
- 反馈条目 `status` 改为 `resolved` 并写 `resolution`，保留历史

## 当前状态

（尚无反馈）
