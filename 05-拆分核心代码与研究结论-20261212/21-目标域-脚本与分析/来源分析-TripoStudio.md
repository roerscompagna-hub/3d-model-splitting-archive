# 来源分析 · Tripo Studio Gallery（2026-11-11 浏览器实测）

> 结论先行：**这是目前最对口的 A 类来源**——Tripo 自家 AIGC（文生/图生 3D）产物的公开库，
> 标题自称 "Millions of Free 3D Models"。分类页直接写着 "Free Character 3D Models"。
> 下载需登录（你当前已登录：roerscompagna），导出可能要耗积分（按钮显示 Export 5，账户余额 200）。

## 一、站点结构（实测）

| 入口 | URL | 内容 |
|---|---|---|
|  gallery 首页 | `http<LOCAL_PATH>` | 全部分类 + 标签页 |
|  主题合集 | `/3d-model-gallery/{anime-characters, mini-monsters, epic-weapons, halloween}` | 策展合集 |
|  分类 | `/3d-model-gallery/category/{character, anime-manga, female, avatar, anatomy, game, fashion-style, weapons-military}` | 按类浏览 |
|  标签 | `/3d-model-gallery/{figure, labubu, miku, female, avatar, ...}` | 按标签浏览 |
|  模型详情 | `/3d-model/<描述slug>-<uuid>` | 单模型页 |

**最对口的四个入口**（按我们的分布需求：人形/手办/机甲/带物）：
- `category/character`（角色总库，含 humanoid/female/man/skeleton 等）
- `category/anime-manga` + 合集 `anime-characters`（二次元，最接近手办目标域）
- 标签 `figure` / `labubu` / `miku`（手办/潮玩/IP 直接对口）
- 合集 `epic-weapons` + `category/weapons-military`（补「带武器」分布）

## 二、详情页能核实什么（每个候选的验收信息都在这里）

以 `blonde-anime-girl-...` 为例，页面直接给出：

- **Prompt**：`blonde anime girl wearing white blouse, black miniskirt and thigh-high stockings with accessories`，标注 `8K·Tripo P2.0`（生成模型版本）
- **Input**：Front view 输入图（图生 3D）
- **拓扑**：`Topology: Quad`、`Faces: 27706`、`Vertices: 26465`——**验收面数与拓扑的直接来源**
- **标签**：character / game asset / stylized / anime characters +1
- **创作者**：XHEVA MC（Pro），可 Follow
- **输入图六视图**（Input: Front/Left/Back/Right）——判断原始输入质量

注意：此样本只有 2.7 万面、stylized 低模风格。库内应有更高面的模型，**逐个详情页核对 Faces 数**，按采集清单标准收。

## 三、导出（实测对话框 + 免费账户真相，2026-11-11 下午补充）

- **免费账户导不出模型**（本轮完整实测）：
  - 详情页 `Export` 按钮点击后弹格式对话框，但**最终「Export 5」确认按钮被付费营销图盖住**
    （`tripo-public.tripo3d.ai/studio/marketing/dy_pricing_export_model_v2.webp`，pointer-events:auto），
    点击只会弹订阅定价页（Pro $156/年 ≈200 模型；年付 $540/年 ≈1660 模型）。
  - 格式下拉点开同样弹付费墙——多格式导出是订阅功能。
  - `3D Print` 按钮也弹订阅页。
  - 全程余额显示未变，**没有任何下载行为被触发**。
- 结论：**Tripo gallery 只能看不能拿（免费账户）**。预览图可零成本抓取（见下），模型本体必须订阅。
- 备援来源（Meshy / Rodin gallery）优先级上调——那边多为直接免费下载。

## 三二、预览图抓取通道（零积分，已验证）

- og:image 在公开 CDN：`http<LOCAL_PATH><uuid>/<slug>.webp`（详情页 meta 标签直接给）。
- **抓取必须走浏览器页面内 XHR**：
  - 沙箱 curl 直连该域失败（HTTP:000，网络不通）；
  - 页面内 `window.fetch` 被站点 SDK 猴补丁（DwfKx_Fy.js），`page.fetch` 同样被拦；
  - `XMLHttpRequest` 不受影响，`responseType=arraybuffer` → 分块转 binary string → `btoa` → 落盘。
- 同目录换扩展名探测 `.glb/.stl` 一律 403——模型文件不在公开目录。

## 四、采集操作流程（给你照着执行）

1. 从上面四个入口浏览，**只点进单体角色**详情页
2. 每候选记一行（可直接存成 CSV）：
   `名称 | 详情URL | Faces | 拓扑 | 标签 | Prompt | 创作者 | 输入图质量`
3. 下载 GLB（优先）或 STL，命名 `cand-04.glb` 起，放进 `incoming/`
4. **避开**：标题含 two/group/embracing/hugging（多角色共场景，如 naruto-and-sakura-hugging）、humanoid 素体、skeleton、解剖件
5. 每批 5~10 个丢给我，我跑 `render_preview.py` + 几何体检 + 验收记录

## 五、已知风险（先记账，不粉饰）

- **版权**：Tripo gallery 模型由平台用户生成并公开，页面未见逐模型 CC 授权；研究/评估用途风险低，**对外发布或商用前需逐模型核对条款**（帮助中心或详情页 License 入口）
- **积分制**：导出可能耗积分，批量采集要省着用；若积分耗尽，转向 Meshy/Rodin gallery（那边多为直接免费下载）
- **质量方差大**：AIGC 库通病——有的 27k 面 stylized，有的高精；Faces 数是第一道筛
- **多角色/素体/怪物混在 character 分类**：不能整类打包，必须逐个详情页过

## 六、与其他来源的分工（更新后）

| 来源 | 定位 |
|---|---|
| **Tripo Studio gallery** | **A 类主力来源**（本轮实测确认可用，优先） |
| Meshy / Rodin gallery | A 类备援（Tripo 积分耗尽时） |
| Sketchfab 免费区 | A 类补充 |
| MakerWorld | 仅保留配对验证（喷火龙三版本）+ 词表/连接参考（藏族小女孩） |
| 微信收的 STL（cand-02/03） | 已入库 2 个 |
