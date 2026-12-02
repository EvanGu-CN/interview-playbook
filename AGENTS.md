# Repository Agent Guidelines (`interview-playbook`)

本仓库用于个人面试知识库建设与静态自测工作台维护，包含 Python 数据流水线（`pipeline/`）、五段式面试知识卡片（`knowledge-base/`）以及 Vite + React 静态站点（`web/`）。

## 1. 默认交付与 GitHub Pages 部署规则

- **每次完成功能开发、题库更新或知识卡片新增并验证通过后**，必须执行：
  1. `git add`（注意检查变更范围，遵循下方 Git 体积保护规则）
  2. `git commit`（使用清晰、规范的 Conventional Commit 提交信息）
  3. `git push origin main`
- 推送到 `main` 分支后，会自动触发 [.github/workflows/deploy.yml](.github/workflows/deploy.yml) 构建并部署静态站点至 GitHub Pages：
  - 线上访问地址：`https://evangu-cn.github.io/interview-playbook/`
  - 构建流水线状态：`https://github.com/EvanGu-CN/interview-playbook/actions`

## 2. 提交前必检（Pre-Commit Verification）

在执行 `git commit` 与 `git push` 前，以下两项校验必须全部通过（0 错误）：

1. **Python 单元测试与全量卡片结构校验**：
   ```powershell
   python -X utf8 -m unittest discover -s pipeline/tests -p "test_*.py" -v
   ```
2. **前端数据同步与生产构建**：
   ```powershell
   cd web && npm run build
   ```
   （`npm run build` 会自动运行 `sync-data.mjs` 将 `index/canonical_pool.json`、`pipeline/config/profile.yaml` 与 `knowledge-base/**/*.md` 同步为 `web/public/data/study-data.json` 并执行 `tsc -b && vite build`。）

## 3. Git 体积保护规则

- **严禁提交** 大体积流水线中间产物或本地构建/缓存文件：
  - `index/raw_parsed.json`
  - `index/clustered.json`
  - `index/cache/`
  - `web/public/data/`
  - `.env` 及任何本地密钥文件
- **仅提交** 精炼后的索引产物与源码/卡片：
  - `index/canonical_pool.json`
  - `index/study_roadmap.md`
  - `pipeline/`、`knowledge-base/`、`web/`、`projects-star/`、`mock-and-retro/` 等核心源码与文档

## 4. 数据、内容与环境红线

- **只读上游**：`upstream/mianstack` 为只读 Git Submodule，严禁修改其内部任何文件；禁止直接搬运第三方面经原文。
- **卡片面向面试口述开箱即用**：撰写或补充 `knowledge-base/**/*.md` 知识卡片时，**不得保留 `[TODO: 补充个人真实项目案例与指标]` 等未完成占位符**；`## 生产实战与诊断锚点` 必须直接写明可用于面试口述的典型生产实战案例（优先结合候选人真实项目场景或业界典型高并发/排障案例，给出合理指标口径、排查工具与止血手段），并严格遵守五段式二级标题结构（通过 `validate_card_markdown()` 校验）。
- **Windows 编码约定**：在 Windows PowerShell 下运行 Python 脚本或命令时，统一使用 `python -X utf8`，所有文件读写显式使用 UTF-8 编码。
