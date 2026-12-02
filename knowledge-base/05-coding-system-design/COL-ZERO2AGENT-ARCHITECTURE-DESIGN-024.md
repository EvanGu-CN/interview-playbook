---
id: COL-ZERO2AGENT-ARCHITECTURE-DESIGN-024
title: 如果设计一个科研辅助 Agent,整体流程应该怎么设计?
track: 05-coding-system-design
priority: P1
tags:
- 选型
- 架构
- Agent
- ReAct
frequency: 2
source_ids:
- COL-ZERO2AGENT-ARCHITECTURE-DESIGN-024
- COL-ZERO2AGENT-COMPANY-PREFERENCES-007
variants:
- 如果设计一个科研辅助 Agent,整体流程怎么设计?
updated_at: '2026-12-02'
---

## 30 秒核心定论

设计一个工业级科研辅助 Agent，切忌使用“单层 ReAct 一杆到底”的粗糙循环，而应采用**“分层规划（Plan-and-Execute）+ 混合学术检索与版面感知解析 + ReAct 深度执行与代码沙箱验证 + 强引用溯源门禁（Citation Guardrail）+ 人机协同（HITL）”**的五层协同架构。科研场景与普通百科问答的最大差异在于容错率极低、文献长度大且公式图表密集、周期长达数十分钟；因此核心设计原则是**将“研究路径规划”与“单篇深读/实验验算”解耦，并用结构化证据池和后置核验器彻底封堵幻觉**。

1. **规划与执行解耦**：上层 Planner 负责把科研课题拆解为依赖明确的 DAG（文献普查 -> 研究空白识别 -> 假设建模 -> 实验验证 -> 综述输出），下层 Worker 使用 ReAct 按子目标调用学术检索、PDF 解析与 Python 沙箱工具，防止长链路上下文爆炸和死循环。
2. **学术多模态解析与多路召回**：PDF 文献不能只做纯文本滑窗切块，必须经过版面分析保留 LaTeX 公式、跨页表格与章节树，并结合向量检索、BM25 关键词与引文图谱（Citation Graph）做多路召回与精排。
3. **证据锚点与防幻觉闭环**：Agent 输出的每一条科学结论都必须绑定 `[doc_id, page, chunk_id]`，经由独立 Verifier 做断言-原文一致性（NLI）及 DOI/BibTeX 元数据反查，若存在学派矛盾必须并列正反文献，而非强行编造折中结论。

## 底层机制与核心流程

### 1. 端到端系统架构与状态流转

科研辅助 Agent 本质上是一个**状态驱动的有向图编排系统（如基于 LangGraph Checkpointer 实现断点续传）**，完整链路涵盖五大核心模块：

1. **意图澄清与规划层（Scoping & Planner）**：识别用户处于“开题调研 / 文献精读 / 方法对比 / 实验脚本复现 / 论文润色”哪个阶段；提取核心概念并进行中英文学术同义词扩展（Query Expansion），产出可被用户审阅修改的 Research Plan DAG。
2. **多源学术检索与版面解析层（Retrieval & Ingestion）**：并行接入外部学术 API（arXiv、Semantic Scholar、PubMed、CrossRef）与内部文献库。PDF 经版面识别引擎（如 MinerU / Docling）解析为带层级的 Markdown/JSON，保留公式、图表 Caption 与参考文献列表，并构建引文拓扑关系。
3. **Map-Reduce 深读与 ReAct 工具层（Deep Reader & Sandbox）**：避免把 30 篇全文塞进单次上下文。先并发（Map）按固定 Schema 抽取每篇论文的“问题定义、核心方法、数据集、关键指标、局限性”，再通过 ReAct Worker 针对疑点回查原文指定页码，或调用隔离的 Python/Jupyter 沙箱复现公式推导、运行统计检验（如 t-test、ANOVA）及生成对比图表。
4. **冲突消解与引用门禁层（Critic & Citation Verifier）**：汇总结果后，Verifier 逐条核验正文引用标记是否真实存在于当前会话的文献池中，并用小模型或交叉检索核对“论文 A 是否真的支持论点 X”，对存在相反实验结论的文献触发显式冲突标注。
5. **长短记忆与人机协同层（Memory & HITL）**：研究任务跨天跨周推进时，通过结构化研究笔记（Episodic & Semantic Memory）缓存已精读论文与中间实验结论，并在关键节点（如确定纳入精读的 15 篇核心文献池、确认假设方向）暂停等待研究者批注。

```mermaid
flowchart TD
    U["科研问题与约束条件"] --> Scope["意图澄清与中英术语扩展"]
    Scope --> Plan["Planner 规划器 (生成研究计划 DAG)"]
    Plan --> HITL1["人工确认大纲与检索范围 (可选)"]
    HITL1 --> Search["多源学术检索 (arXiv / Semantic Scholar / 本地库)"]
    Search --> Parse["版面感知解析 (保留 LaTeX 公式 / 表格 / 章节树)"]
    Parse --> Index["混合证据池 (向量 + BM25 + 引文图谱 + Rerank)"]
    Index --> Map["并发 Map 精读 (抽取方法 / 数据 / 指标 / 局限性)"]
    Map --> ReAct["ReAct 综合推理与对比分析"]
    ReAct <--> Sandbox["隔离 Python 沙箱 (公式验算 / 统计检验 / 绘图)"]
    ReAct --> Verify["引用与忠实度校验器 (DOI 核验 + Claim-to-Evidence)"]
    Verify -- "证据不足或论点未锚定" --> Plan
    Verify -- "校验通过" --> Out["输出带页码锚点的研究报告与 BibTeX"]
```

### 2. 核心状态与证据契约骨架

为保证科研结论可审计、可回溯，Agent 内部状态必须通过强类型 JSON 契约流转，严禁直接传递无结构的自由文本：

```json
{
  "task_id": "research-2026-0412",
  "stage": "VERIFICATION",
  "research_plan": [
    {"step_id": "S1", "goal": "检索 2023-2026 长上下文注意力稀疏化主线工作", "status": "DONE"},
    {"step_id": "S2", "goal": "对比硬件感知稀疏注意力吞吐与精度损失", "status": "IN_PROGRESS"}
  ],
  "evidence_pool": {
    "arXiv:2402.17764": {
      "title": "...",
      "verified_doi": "10.48550/arXiv.2402.17764",
      "chunks": [
        {
          "chunk_id": "c_14",
          "page": 6,
          "section": "4.2 Ablation Study",
          "content": "表 3 显示在 128K 长度下...",
          "has_formula": true
        }
      ]
    }
  },
  "draft_claims": [
    {
      "claim_id": "CLM-03",
      "statement": "该方法在 128K 长度下将解码延迟降低了 2.4 倍，但在极高密度检索基准上下降约 1.2 个百分点。",
      "citations": [{"doc_id": "arXiv:2402.17764", "chunk_id": "c_14", "page": 6}],
      "verification_status": "PASSED"
    }
  ]
}
```

## 生产实战与诊断锚点

- **典型生产实战案例（面试口述参考）**：
  - **场景与现象**：在搭建面向 AI 算法团队的“自动文献综述与基线复现 Agent”初期版本时，采用了经典单层 ReAct + 通用 PyPDF2 滑窗切片 RAG；上线试用两周后，科研人员反馈三大致命问题：（1）超过 8 轮工具调用后 Agent 经常陷入反复检索同一关键词的死循环，单次综述消耗 15 万+ Token 却烂尾；（2）论文里的希腊字母、矩阵公式和跨页消融实验表格在纯文本切片后完全错位，导致模型把 Baseline 的指标当成 Proposed Method；（3）报告末尾列出的 BibTeX 参考文献有近 18% 存在“作者年份拼接张冠李戴”甚至虚构标题。
  - **排查与根因**：通过 LangSmith / OpenTelemetry 全链路 Trace 剖析，定位出三个根因：（1）单层 ReAct 缺乏全局预算与子任务边界，历史搜索列表不断追加挤占了工作记忆，诱发“目标漂移”；（2）`PyPDF2` 无法识别双栏学术排版和表格结构，且切片破坏了表格表头与数值行的对应关系；（3）模型依赖参数记忆生成文献引用而非强制读取外部元数据库。
  - **改造与收益**：（1）重构为基于 LangGraph 的 Plan-and-Execute + Map-Reduce 架构，限制单 Worker 最大 ReAct 步数（`max_steps=6`）并用结构化摘要替代原始长文本回传；（2）将解析器替换为版面感知流水线（双栏阅读顺序重排 + 表格转 HTML/Markdown + 公式转标准 LaTeX）；（3）强制所有引用必须先通过 Semantic Scholar/CrossRef API 入库获得唯一 `doc_id`，最终生成阶段执行正则表达式 + NLI 忠实度双重门禁，未对齐原文锚点的句子一律打回重检或剔除。改造后单次深度综述平均 Token 消耗下降 52%，复杂表格指标提取准确率由 61% 提升至 93%，虚构文献率降为 0%。

- **高频线上踩坑与排查 Checklist**：
  1. **沙箱安全逃逸与资源耗尽**：科研 Agent 常需执行文献中的复现脚本或复杂数据处理，若直接 `exec()` 存在严重 RCE 风险；务必使用容器/MicroVM（如 gVisor、Firecracker、E2B）隔离网络与文件系统，并严格限制 CPU、内存、磁盘写入及单次执行超时（如 30 秒）。
  2. **引文偏见与“幸存者偏差”**：单纯按相关性向量召回极易只捞出支持某一假设的论文，忽略后续证伪/批判工作；检索阶段必须引入时间加权、高引反向追踪（Who Cited This）以及显式“Negative / Limitation”反向检索 Query。
  3. **长耗时任务的断线重连**：科研深度检索常耗时 3~8 分钟，HTTP 同步等待必然触发网关 504；生产架构必须采用异步任务队列 + Checkpoint 持久化 + SSE/WebSocket 增量推送中间研究进度。

## 连环追问清单

### 1. 面对几十篇甚至上百篇高度相关的论文，上下文窗口装不下怎么办？
**回答要点**：核心遵循**“漏斗式筛选 + 分层 Map-Reduce + 按需按页回溯”**三步法。第一层用标题与摘要做快速语义粗筛（如 100 篇筛到 25 篇）；第二层并发调用轻量模型（Map）按统一 JSON Schema 抽取结构化研究卡片（研究问题、核心创新、实验设置、主要结论、局限性），将单篇 1.5 万字压缩至 500 字高密度摘要；第三层在综合撰写（Reduce）时，仅把结构化卡片放进主上下文，遇到需要核对精确数值、超参数或公式细节时，再由 Worker 根据 `doc_id + section` 局部按需读取原文对应 Chunk。

### 2. 为什么科研 Agent 不建议纯用单层 ReAct，而更推荐 Plan-and-Execute + ReAct 混合？
**回答要点**：纯 ReAct 的本质是“看一步走一步”的贪心决策，在科研这种长周期任务中有两大硬伤：一是随着工具返回结果越积越多，Context 迅速膨胀，注意力被大量原始检索文本稀释，极易遗忘最初的研究目标；二是用户无法提前干预研究方向。混合架构中，Planner 在全局视角拆解静态/半静态研究阶段并维护状态机，每个子阶段内部再交给局部隔离的 ReAct Worker 去灵活试错（如换检索词、修 Python 绘图报错），完成后只把精炼结构化结果交还主图，兼顾了全局可控性与局部灵活性。

### 3. 如何从工程机制上彻底杜绝“假参考文献”和“引用张冠李戴”？
**回答要点**：仅靠 Prompt 喊话“不要编造文献”绝对无效，必须靠**结构化约束 + 后置确定性校验**：
1. **白名单编号映射**：进入生成上下文的每篇文献由系统分配唯一短 ID（如 `[REF_1]`），禁止模型自己拼写作者和年份。
2. **元数据外部反查**：任何新引入的引用必须经过 CrossRef / Semantic Scholar / arXiv API 校验真实性与 BibTeX 字段，未查到实体的直接拦截。
3. **声明-证据校验（Claim-to-Evidence Check）**：输出前由独立评审节点抽查带 `[REF_k]` 的断言句与对应原文 Chunk 是否存在语义蕴含（Entailment），若原文讲的是相反结论或根本未提及该指标，则标记待修正或移除引用。

### 4. 如何评估一个科研辅助 Agent 的效果好坏（Evaluation 体系）？
**回答要点**：科研 Agent 不能只靠主观打分，需构建四维离线与在线评测集：（1）**检索召回质量**：人工标注核心基准综述，测算金标准文献（Must-cite Papers）的 Recall@K 与 NDCG；（2）**事实与引用忠实度**：Citation Precision（引用是否真的支撑该句断言）与 Citation Recall（关键论断是否都有出处）；（3）**实验/代码可执行率**：沙箱脚本一次性运行通过率及统计结论正确率；（4）**系统效率指标**：单次研究成功完成率、工具无效重试比及平均 Token/延迟成本。

## 方案选型 Trade-off

| 科研 Agent 架构方案 | 编排复杂度 | 幻觉控制与深度 | 延迟与 Token 成本 | 核心适用场景 |
| :--- | :--- | :--- | :--- | :--- |
| **单轮混合 RAG（向量 + BM25 + Rerank）** | 低（线性流水线，易维护） | 弱到中（难以跨多篇对比归纳，易受切片碎片化影响） | 极低（秒级返回，Token 可控） | 单篇论文问答、术语概念查询、快速事实检索 |
| **单层 ReAct Agent** | 中（循环调用工具，代码简单） | 中（能自主改写检索词，但超 6~8 步易上下文污染与死循环） | 波动大（易出现无效重试导致成本飙升） | 中等复杂度的即时调查（2~5 篇文献对比、简单公式验算） |
| **Plan-and-Execute + Map-Reduce 混合** | 中高（需状态机、Checkpoint 与结构化摘要） | 强（全局目标不漂移，支持沙箱验算与后置引用核验） | 可控中高（并发 Map 压缩，成本线性可预测） | 生产级科研辅助主力架构、专题文献综述、基线方法对比 |
| **多 Agent 协作流（Planner / Reader / Critic）** | 高（角色间通信、状态同步与仲裁开销大） | 极强（引入对抗审稿 Critic，大幅降低逻辑漏洞与偏见） | 高（多角色多次调用，分钟级耗时） | 高价值深度研究报告（Deep Research）、开题立项评估、自动实验闭环 |
