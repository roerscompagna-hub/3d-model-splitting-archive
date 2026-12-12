# Tripo 第一批候选预筛表（2026-11-11 浏览器实测）

> 范围：anime-characters 合集页 18 个链接。**9 个多角色/场景款已排除**（标题含 two/group/embracing/hugging），
> 下表是 9 个单体候选的详情页实测数据（Faces/Vertices/拓扑/生成版本均从详情页统计面板读取）。

## 一、预筛结果

| # | 模型 | 拓扑 | Faces | Vertices | 生成版本 | 手持物/特征 | 下载优先级 |
|---|---|---|---|---|---|---|---|
| 4 | swimsuit girl（白蓝泳装少女） | Quad | 28,877 | 26,778 | 8K·Tripo P2.0 | — | **P0** |
| 8 | blonde girl（金发少女） | Quad | 27,706 | 26,465 | 8K·Tripo P2.0 | — | **P0** |
| 6 | fairy（紫蝶翅膀精灵） | Quad | 28,368 | 27,690 | 8K·Tripo P2.0 | 蝶翅膀 | **P0** |
| 7 | frilly white dress + cat ears | Quad | 11,466 | 10,932 | 4K·Tripo P2.0 | **持剑** | **P0**（补带物分布） |
| 2 | demoness（Vaelira 恶魔） | Triangle | 49,236 | 68,828 | 4K·Tripo P2.0 | 锯齿法杖+骷髅底座 | P1 |
| 3 | sorceress（Nyxara 法师） | Quad | 30,021 | 28,048 | 4K·PBR | 月法杖 | P1 |
| 9 | elf（蓝白长袍精灵） | Triangle | 47,096 | 60,307 | 8K·PBR·Tripo | — | P1 |
| 1 | cat girl warrior（猫耳战士） | Triangle | **1,935,982** | 1,014,563 | 4K·Tripo H3.1 | 弯刀+全身铠甲 | P2（超重，194 万面） |
| 5 | gothic lolita（哥特猫耳） | Quad | 11,010 | 9,677 | 4K·PBR | — | P2（面数偏低） |

## 二、两条实测规律（以后选模型直接用）

1. **生成版本 → 拓扑/质量**：`8K·Tripo P2.0` 全是 Quad 且面数集中在 2.8~2.9 万（质量稳、成批相似）；`4K·Tripo H3.1` 是 Triangle 且面数爆炸（猫耳战士 194 万面）；`PBR` 后缀 Quad。**优先选 8K·Tripo P2.0 的 Quad 模型**。
2. **面数方差极大**：同一合集从 1.1 万到 194 万——详情页 Faces 数是第一道筛，不用下载就能排。

## 三、已排除的 9 个（多角色/场景，违反「单体」）

two-cartoon-characters-embracing / naruto-and-sakura-hugging / two-anime-characters-tactical-harness / stylized-anime-characters-horned-female-and-male / two-anime-characters-white-outfits-embracing / two-anime-characters-dark-forest / group-of-anime-characters-and-animals / two-anime-schoolgirls-jumping / two-anime-characters-vintage-school-uniforms

## 四、下载动作与积分账

- 建议先下 **P0 四个**（swimsuit / blonde / fairy / frilly-dress-sword），GLB 格式，命名 `cand-04.glb`~`cand-07.glb` 进 `incoming/`
- 积分：导出按钮显示「Export 5」，余额 200——**9 个全下约 45 点，够用**；若实际扣费规则不同，先下一个试水
- P1/P2 视第一批验收结果决定，不急着耗积分

## 五、下载后仍要过的验收关（站点合格 ≠ 模型合格）

1. 单壳体检修（cand-01 教训：23 壳的直接拒）
2. 单位归一化 → 缩放 mm 并记 scale_source
3. 面数/拓扑与详情页标称核对
4. 三视图渲染人工看形（render_preview.py）
5. 记录 URL + Prompt + 生成版本 + 创作者进 provenance
