@AGENTS.md

# Claude Code Project Instructions

请严格遵守 [AGENTS.md](AGENTS.md) 中的所有仓库规范，核心要点速查：

1. **默认交付即部署**：完成功能修改、题库扩充或知识卡片新增且校验通过后，必须执行 `git add`、`git commit` 并 `git push origin main`，自动触发 GitHub Actions 构建并发布 GitHub Pages（`https://evangu-cn.github.io/interview-playbook/`）。
2. **提交前双校验**：必跑 `python -X utf8 -m unittest discover -s pipeline/tests -p "test_*.py" -v` 与 `cd web && npm run build`。
3. **Git 体积与安全红线**：绝不提交 `index/raw_parsed.json`、`index/clustered.json`、`index/cache/`、`web/public/data/` 或 `.env`；仅提交 `index/canonical_pool.json`、`index/study_roadmap.md`、源码与知识卡片。
4. **内容红线**：保持 `upstream/mianstack` 严格只读；所有卡片必须通过五段式格式校验且内容面向直接面试口述（**严禁保留 `[TODO: ...]` 占位符**，直接给出典型生产实战案例、排障命令与参考口径）。
5. **Windows 环境**：运行 Python 命令始终携带 `-X utf8`。
