# Interview Playbook · 高级 Java 后端与 AI 工程化面试知识库

以只读上游题库 [`didilili/mianstack`](https://github.com/didilili/mianstack) 为数据源，构建 **"自动化清洗去重与岗位打标流水线（Python） + 五段式面试知识卡片（Markdown） + 静态交互式自测工作台（Vite + React + Tailwind）"** 的个人面试准备仓库。

- **职业定位**：高级 Java 后端与分布式架构（基本盘） + AI 工程化落地（核心增量）
- **核心原则**：
  - `upstream/mianstack` 保持严格只读，不照搬第三方面经原文，仅保留固定题号、归一化母题、常见变体问法与来源引用。
  - 知识卡片严禁虚构个人公司、QPS 或故障经历；缺乏真实上下文时强制保留 `[TODO: 补充个人真实项目案例与指标]` 占位符。
  - 全链路兼容 OpenAI API 协议，内置 `--limit N`、`--dry-run` 与基于 `jsonl` 的断点续传缓存，并支持**无 API Key 本地降级跑通**。

---

## 一、整体架构

```mermaid
flowchart LR
    U["upstream/mianstack (只读 Submodule)"] --> P1["1. parse_mianstack.py (解析 + 字面精确去重)"]
    P1 --> R["index/raw_parsed.json"]
    R --> P2["2. dedup_cluster.py (Embedding / 本地 TF-IDF 语义聚类)"]
    P2 --> C["index/clustered.json"]
    C --> P3["3. role_filter.py (职业画像打标与 P0/P1/P2 筛选)"]
    P3 --> Pool["index/canonical_pool.json & study_roadmap.md"]
    Pool --> P4["4. generate_cards.py (批量生成五段式初稿)"]
    P4 --> KB["knowledge-base/**/*.md"]
    Pool --> Sync["web/scripts/sync-data.mjs"]
    KB --> Sync
    Sync --> Web["web/ 静态自测工作台 (Vite + React) -> GitHub Pages"]
```

---

## 二、仓库目录结构

```text
interview-playbook/
├── upstream/mianstack/          # git submodule 引入，严格只读
├── pipeline/
│   ├── requirements.txt         # Python 依赖（PyYAML, dotenv, requests, numpy, scikit-learn）
│   ├── config/profile.yaml      # 职业画像、P0/P1/P2/SKIP 维度权重与相似度阈值
│   ├── common.py                # 配置加载、文本归一化、JSONL 缓存、OpenAI 兼容客户端
│   ├── parse_mianstack.py       # 阶段 1：解析上游题库 + 字面去重 -> index/raw_parsed.json
│   ├── dedup_cluster.py         # 阶段 2：语义聚类去重 -> index/clustered.json
│   ├── role_filter.py           # 阶段 3：岗位筛选打标 -> canonical_pool.json & study_roadmap.md
│   ├── generate_cards.py        # 阶段 4：批量生成五段式卡片初稿 -> knowledge-base/
│   └── tests/                   # 单元测试（unittest）
├── index/                       # 流水线产物与断点缓存（index/cache/ 已加入 .gitignore）
│   ├── canonical_pool.json      # 筛选后的标准母题池
│   └── study_roadmap.md         # Markdown 进度清单
├── knowledge-base/              # 五段式面试知识卡片（YAML Frontmatter + 5 个标准章节）
│   ├── 01-java-jvm-concurrency/
│   ├── 02-distributed-middleware/
│   ├── 03-ai-gateway-governance/
│   ├── 04-agent-rag-architecture/
│   └── 05-coding-system-design/
├── projects-star/               # 个人项目 STAR 与架构深挖模板（TEMPLATE.md）
├── mock-and-retro/              # 真实面试复盘记录模板（TEMPLATE.md）
├── web/                         # 静态刷题与自测网页（Vite + React + TS + Tailwind）
├── .github/workflows/deploy.yml # 推送 main 分支自动构建并部署到 GitHub Pages
├── .env.example                 # OpenAI 兼容 API 环境变量模板
└── Makefile                     # 常用流水线与前端命令封装
```

---

## 三、环境初始化

### 1. 克隆仓库并拉取只读上游子模块

```bash
git clone <your-repo-url>
cd interview-playbook
git submodule update --init --depth 1 upstream/mianstack
```

### 2. 安装 Python 依赖并配置 `.env`

```bash
python -m pip install -r pipeline/requirements.txt
cp .env.example .env
```

`.env` 支持任意兼容标准 OpenAI 协议的服务（如 OpenAI、DeepSeek、硅基流动、OneAPI 等）：

- `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL`：用于 `role_filter.py` 与 `generate_cards.py`
- `EMBEDDING_BASE_URL` / `EMBEDDING_API_KEY` / `EMBEDDING_MODEL`：用于 `dedup_cluster.py`

> **零成本降级说明**：若不配置 `EMBEDDING_API_KEY` 或 `LLM_API_KEY`，`dedup_cluster.py` 会自动降级为本地 `char+word n-gram TF-IDF` 余弦相似度聚类，`role_filter.py` 会降级为基于 `profile.yaml` 的确定性规则分类（且降级结果不会污染 `index/cache/*.jsonl`，随时填入 Key 即可切回大模型模式并断点续传）。

---

## 四、核心操作指南

> 注：若本地未安装 GNU `make`（如默认 Windows PowerShell），可直接运行对应的原生 `python` / `npm` 命令。

### 1. 增量同步上游题库

```bash
# Makefile
make sync

# 等价原生命令（绝不修改 upstream/mianstack 内部文件）
git submodule update --init --recursive --remote upstream/mianstack
```

### 2. 跑通数据流水线（试跑 / 小样本 / 全量）

```powershell
# 0) 单元测试
python -X utf8 -m unittest discover -s pipeline/tests -p "test_*.py" -v

# 1) 零扣费 Dry-Run 试跑（不调用外部 API、不写入结果文件）
python -X utf8 pipeline/parse_mianstack.py --limit 50 --dry-run
python -X utf8 pipeline/dedup_cluster.py --limit 50 --dry-run
python -X utf8 pipeline/role_filter.py --limit 50 --dry-run
python -X utf8 pipeline/generate_cards.py --limit 5 --dry-run

# 2) 小样本端到端验证（Makefile: make pipeline-sample）
python -X utf8 pipeline/parse_mianstack.py --limit 50
python -X utf8 pipeline/dedup_cluster.py --limit 50
python -X utf8 pipeline/role_filter.py --limit 50

# 3) 全量跑批生成完整标准母题池（Makefile: make pipeline-full）
python -X utf8 pipeline/parse_mianstack.py
python -X utf8 pipeline/dedup_cluster.py
python -X utf8 pipeline/role_filter.py
```

### 3. 批量生成与补充五段式知识卡片

```powershell
# 为 P0 核心母题批量生成卡片初稿（默认跳过已有卡片，不覆盖手写精修内容）
python -X utf8 pipeline/generate_cards.py --priority P0 --limit 20

# 按赛道或指定题号定向生成
python -X utf8 pipeline/generate_cards.py --track 03-ai-gateway-governance --limit 10
python -X utf8 pipeline/generate_cards.py --ids Q-0801 Q-18336
```

每篇知识卡片严格包含 YAML Frontmatter（`id`、`title`、`track`、`priority`、`tags`、`frequency`、`source_ids`、`variants`、`updated_at`）及固定五段式正文：

1. `## 30 秒核心定论`
2. `## 底层机制与核心流程`
3. `## 生产实战与诊断锚点`（请将 `[TODO: 补充个人真实项目案例与指标]` 替换为自己真实项目指标与排障经历）
4. `## 连环追问清单`
5. `## 方案选型 Trade-off`

同时可配合 [projects-star/TEMPLATE.md](projects-star/TEMPLATE.md) 梳理个人项目 STAR 深挖，配合 [mock-and-retro/TEMPLATE.md](mock-and-retro/TEMPLATE.md) 记录真实面试复盘。

---

## 五、本地复习与 GitHub Pages 自动部署

### 1. 本地启动交互式复习工作台

```bash
cd web
npm install
npm run dev       # 启动前自动执行 sync-data.mjs 同步 index/canonical_pool.json 与 knowledge-base/
```

生产静态打包与本地预览：

```bash
cd web
npm run build
npm run preview
```

### 2. 工作台核心交互与快捷键

- **全局复习仪表盘**：实时统计各赛道与 `P0 / P1 / P2` 掌握比例、待复习题数、已备卡片覆盖率，支持点击联动筛选。
- **多维筛选与全文检索**：按赛道、优先级、掌握状态（`未开始` / `复习中` / `已掌握`）、是否已有卡片、星标收藏及出现频次排序；检索范围覆盖题干、标签、变体问法与卡片正文。
- **自测模式（核心体验）**：开启后默认折叠 5 个答案章节，仅展示题干、合并变体问法与 `mianstack` 原始题号溯源，供口述自测后逐段展开核对。
- **快捷键速查**：`/` 聚焦搜索、`M` 切换阅读/自测模式、`1`~`5` 展开或收起对应答案章节、`Space` 顺序展开下一段、`R` 重置折叠、`J` / `K` 切换下一题/上一题。
- **跨设备进度备份**：掌握状态、星标与个人速记备注自动持久化至浏览器 `localStorage`，顶部提供 **导出进度 / 导入进度 JSON** 按钮。

### 3. 一键部署到 GitHub Pages

仓库已内置 [.github/workflows/deploy.yml](.github/workflows/deploy.yml)：

1. 将代码推送至 GitHub 仓库 `main` 分支（构建产物直接读取已提交的 `index/canonical_pool.json` 与 `knowledge-base/**/*.md`，CI 无需克隆上游大体积子模块）。
2. 在 GitHub 仓库页面打开 **Settings -> Pages -> Build and deployment -> Source**，选择 **GitHub Actions**。
3. 之后每次向 `main` 分支推送更新（新增知识卡片或刷新母题池），GitHub Actions 会自动同步数据、构建静态站点并发布至 GitHub Pages。

---

## 六、致谢与合规声明

- 上游题库数据来源：[`didilili/mianstack`](https://github.com/didilili/mianstack)（遵循其开源协议与来源署名要求；本仓库不直接转载第三方面经原文，仅作为学习索引、去重结构化与个人复习工具使用）。
