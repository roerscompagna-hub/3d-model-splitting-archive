# 来源分析：Meshy 与 Rodin（Hyper3D）——2026-11-11 晚实测

> 结论先行：**两家都与 Tripo 同构——预览公开、模型本体走账号权益**。
> AIGC 平台「免费库」的统一商业模式：封面/预览是流量，模型是权益。
> 本文件记录全部实测事实与边界决定，供后续采集决策引用。

---

## 一、Meshy（www.meshy.ai）

### 库规模与内容（实测）

| 项 | 实测值 |
|---|---|
| 总库 | 宣传 600,000+ 免费模型（FBX/OBJ/GLB/STL，落地页明示） |
| **人物角色**（human-characters） | **89,280 个** |
| 角色大类 | 544,187；角色设计 147,030；怪物与亡灵 120,829；战士与士兵 89,317 |
| 动漫（Q版萌系/动漫角色） | 55,316 |
| 科幻（机器人与机甲/赛博格） | 132,684 |

分类页标题自述「可下载 STL、3MF、FBX、GLB、OBJ 和 USDZ 格式」——**格式面是三家最全的**（唯一带 3MF，对 3D 打印链路最友好）。

### 站点机制（实测）

- 社区 feed：`/zh/discover`；免费库：`/zh/free-3d-models`；分类：`/zh/subcategory/<slug>`
  （human-characters / character-design / monsters-undead / warriors-soldiers …）；标签：`/zh/tags/<tag>`
- **模型详情页：`/zh/posts/<uuid>`**（卡片无 `<a>`，JS 跳转；页面脚本内嵌 UUID 列表 = 模型 ID 列表，可批量提取）
- 详情页信息维度：面数/顶点数/拓扑（三角面 vs Quad）/可打印性/授权（CC0 等）/Meshy 版本/作者/点赞/分类/标签
- 封面图：`cdn.meshy.ai/.../uploads/prod/<hash>/publish/cover-portrait/<uuid>.png`（**公开可读**）
- og:image 走服务端合成 `/api/posts-og-image/<uuid>`

### 模型本体：加密资产 + 签名授权（实锤）

3D 预览真正加载后抓到的资产链路：

- 资产 CDN：`http<LOCAL_PATH><user-uuid>/tasks/<task-uuid>/output/model.json?Expires=<ts>&Signature=<sig>`
- `model.json` 仅 46 字节：`{"verts_count": 244893, "faces_count": 489822}`（统计信息）
- 网格分块请求由 **Web Worker 内**发出（`/resource/decrypt/loader-worker.min.js` → `mesh_loader.js` + `mesh_loader.wasm`），
  主线程 performance API 抓不到；loader-worker 逻辑实锤：**分块数据加密存储，
  `authorize(hostname, timestamp, signature)` 授权后由 WASM `processMeshyFile` 解密**
- draco 压缩（draco_wasm_wrapper.js / draco_decoder.wasm 已加载）

### 下载政策（从 Meshy 自己的 i18n 资源读出，实锤）

| i18n 键 | 原文 |
|---|---|
| `Tool.DownloadForbiddenTooltip` | 「订阅解锁模型下载功能」 |
| `DownloadLimit.SimplifiedText` | 「每月所有模型的 {count} 次下载」 |
| `DownloadsStarter` | 「每月下载20次您的 Meshy 6模型」 |
| `DownloadCommunityModels` | 「{count} 次社区模型下载」（套餐权益行） |
| `CreditsPlusWithDownload` | 「+{credits} 积分 和 {downloads} 次下载」（每日签到送） |

未登录状态下详情页**无任何下载按钮**（只有「登录/免费注册」）。

### 边界决定（重要）

拿到完整模型只剩一条路：**逆向平台的加密保护机制**（签名算法 + WASM 解密 + 分块重组）。
平台已用「订阅解锁下载」+ 加密 + 授权明确表达资产控制意图——**此路不走**，与 Tripo 时停在付费墙前是同一条边界。
中文教程（mynw.cn）宣称的「从链接直接获取 glb」即指此链，不采用。

---

## 二、Rodin / Hyper3D（hyper3d.ai）

### 库规模与内容（实测）

| 项 | 实测值 |
|---|---|
| 角色大类 | 4,945 个免费模型 |
| 人类角色 | 872；角色设计 2,821；怪物与亡灵 644；战士与士兵 343；反派 171 |
| 动漫（Q版与可爱） | 937（Q版与可爱 875） |
| 时尚与风格 | 3,149（服装 1,096 / 头饰 689 / 鞋类 489） |
| 科幻 | 1,612（机器人与机甲 638） |

站点结构比 Meshy 好摸：Astro 静态渲染，**模型详情 URL 直接是 `<a href>`：`/zh/3d-models/<uuid>`**（可列表页批量提取，无需点卡片）。

### 站点机制（实测）

- 详情页信息维度：渲染模式（PBR/Shaded/Toon/Geometry/Wireframe）、提示词原文、模型描述（AI 生成的中文长文）、Gen 版本（Gen-2）、作者/日期/点赞、分类/子分类/标签
- 预览图：`storage.deemos.dev/assets/<uuid>/preview_image.webp`（**公开可读**）
- 「下载」按钮 → `http<LOCAL_PATH><uuid>`（workspace 编辑器内下载）
- **未登录点击「下载」无响应**（死按钮，与 3d66 同构；未见新标签页/登录弹层）

### 下载政策（注册后实测，2026-11-11 晚，实锤）

用户注册 `roerscompagna@gmail.com` 并由 ego-browser 登录后逐项实测：

| 项 | 实测值 |
|---|---|
| 新号积分 | **5**（第三方宣称的 10 不属实，以实际为准） |
| Gen-2.5 Medium/High 档下载 | **订阅 或 1 积分/个**（下载按钮直接标「1 Credit」） |
| Gen-2.5 Low / Extreme-Low 档下载 | **免费** |
| Gen-1.5 档下载 | 免费 |
| 积分用途 | 主要是生成：Gen-1.5 = 0.5 积分/个，Gen-2.5 = 1 积分/个 |
| 下载面板 | 格式单选（.stl/.obj/.glb/.fbx…）+ High-poly 复选框 + 下载按钮 |
| NSFW 标记模型 | 下载受限（弹订阅引导）——挑模型时要避开 |

生成面板结构（实测）：文生 3D 提示词框 → Model Selection 面板（Gen-1.5 / Gen-2.5
两张卡，Gen-2.5 带 Thinking Effort 档位 chips：Extreme-Low/Low/Medium/High/Extreme-High）
→ 底部生成 pill（标注消耗积分）。Image-to-3D 与文生 3D 共用面板，切错模式会让生成
按钮置灰——这是本轮 UI 点错几次的根因。

**采样结论**：5 积分的正确用法 = 生成 5 个 Gen-2.5 模型（提示词可控，覆盖部件词表），
生成物走 Low/Extreme-Low 档免费下载；社区网格里的人形模型多为 Medium 收费档，
逐个买（1 积分/个）只能换 5 个且提示词不可控。

> 历史记录：第三方描述（costbench：10 credits、$1.50/credit、下载 1 credit；
> mynw.cn：生成 2 credits、下载 1 credit）与实测不符的部分以上表为准。

---

## 三、三家对比与策略结论

| 维度 | Tripo | Meshy | Rodin | 3d66 |
|---|---|---|---|---|
| 人物/角色库规模 | 9 候选（预筛） | 89,280 | 4,945 | 混排 |
| 格式 | 订阅后全格式 | STL/3MF/FBX/GLB/OBJ/USDZ（明示免费） | obj/glb/stl/fbx（待实测） | .max 为主 |
| 预览/封面 | 公开（og:image CDN） | 公开（cover CDN） | 公开（deemos CDN） | 需 relations 中转 |
| 模型本体 | **订阅墙**（皇冠 Export） | **订阅/额度墙 + 加密** | **登录 + credits** | 登录即可（但已出局） |
| 授权 | 平台条款 | CC0 等明示 | 待查 | 商业素材站 |
| 逆向可行性 | 403 无可猜 | 加密+签名（不走） | 未触发放置 | — |

### 策略结论

1. **AIGC 平台模型本体的获取成本 = 账号权益，这是商业模式不是技术障碍**。
   继续按「自动采集」思路找免登录下载源，预期收益为零。
2. 样本收集策略从「自动采集」调整为「**半自动：我探明 + 你注册/登录 + 我接手后续**」：
   - **Rodin 是当前成本最低选项**（第三方称注册送 10 credits ≈ 10 个模型，无月限）——值得第一个试
   - Meshy 免费档有每日签到送下载次数，攒几天也能下几个，但慢
   - 3d66 四个参考样本登录即可下（清单已就绪，与 A 类样本收集解耦）
3. **预览图与元数据仍可零成本全量采集**（三家 CDN 均公开）：可先建「目标域候选预览库」用于
   标注规范试跑、分布统计、验收口径设计——不等模型本体。
4. 我的工作边界不变：不逆向平台加密/版权机制；注册账号属用户操作（需用户身份），
   登录后的下载我可以在用户授权的会话里代劳（沿用 3d66 模式）。

---

## 四、本轮实测产出物

- 已落盘样本文件（`21-目标域候选模型/incoming/`）：
  - `meshy-woman-model.json`（46 字节统计信息，示范资产链路可达）
  - `loader-worker.js` / `mesh_loader.js`（Meshy 解密加载器，取证用）
- ego-browser 经验：Worker 内 fetch 主线程 performance 抓不到（需 hook `Worker.prototype.postMessage`，
  但加载完成后无新消息）；`assets.meshy.ai` 签名 URL 完整复制（勿截断 Signature）后 XHR 200 可达。
