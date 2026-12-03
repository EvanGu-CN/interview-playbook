---
id: RESUME-004
title: 大批量历史数据迁移（如 WMS 历史数据或半年前终态订单归档）如何基于 Batch Update 与 LastProcessedId 实现断点续跑、限速与版本兼容?
track: 05-coding-system-design
priority: P0
tags:
- 数据迁移
- 断点续跑
- SQL调优
- 幂等性
- 高可用
frequency: 5
source_ids:
- RESUME-004
variants:
- 千万级以上表做历史数据迁移和冷热分离归档时，如何避免大事务锁表、主从延迟和重复迁移？
- 数据迁移任务中途宕机或需要跨版本兼容结构变更时，如何设计幂等检查点与回滚预案？
updated_at: '2026-12-03'
---

## 背景铺垫与直觉

**这题在问什么**：几千万条历史数据要搬家，跑到一半断了怎么办？为什么不能一口气全搬完？

**先补齐 3 个概念**

- **游标分页**：记住上次搬到哪一条，下次从它的下一条开始。像看书夹个书签，不用每次从头翻。
- **深分页的代价**：按偏移量往后翻，数据库要把前面那些行都数一遍，越翻越慢，最后慢到跑不动。
- **幂等写入**：同一条数据重复搬一次不会变成两条。迁移被打断重跑是常态，不是意外。
- **检查点**：把“搬到哪了”单独存下来。没有它，任务一断就只能凭猜。
- **限速**：搬得太快会把线上库拖垮，得根据主从延迟和负载动态调节节奏。

**没有它之前怎么做**：一条大语句一口气搬完，事务巨大、锁表、日志暴涨，中途失败全部回滚，还得从头再来。

**本卡不展开**：SQL 具体怎么写、版本差异怎么适配、监控怎么配。

## 30 秒核心定论

**一句话人话版**：别一口气搬完，一批一批来，每搬完一批记一下位置，断了就从那儿接着走。

大批量历史数据迁移与冷热归档，绝对禁止 `INSERT INTO ... SELECT` 大事务或 `LIMIT offset, N` 深分页，标准工程范式是 **"Keyset 游标（`LastProcessedId`）+ 幂等小批量（Batch Update）+ 检查点持久化 + 动态限速熔断"**：

1. **告别深分页与大事务**：利用主键或单调递增键 `WHERE id > LastProcessedId ORDER BY id ASC LIMIT batchSize` 实现 $O(\log N)$ 恒定时间检索；每批控制在 500~2000 条内独立提交，彻底消除长事务、锁表与 Undo 日志暴涨。
2. **可靠断点续跑**：每批写入目标库/归档表成功后再更新持久化检查点（`MigrationCheckpoint.LastProcessedId`），配合目标端幂等写入（`MERGE` / `ON DUPLICATE KEY UPDATE` / 唯一键跳过），任务随时中断都能从上次精确位置无损续跑。
3. **版本兼容与线上稳态**：通过监控主从复制延迟（Replication Lag）和 DB CPU 动态调整批大小与 Sleep 间隔；针对跨版本 Schema/状态枚举变更，在 Transformation 层做显式 Version Adapter 转换与兜底默认值。

## 底层机制与核心流程

### 1. 基于 `LastProcessedId` 的断点续跑与稳态迁移流程

```mermaid
flowchart TD
    Start["调度/启动迁移作业"] --> Load["读取持久化 Checkpoint: LastProcessedId"]
    Load --> Check{"检查 DB 负载 / 主从延迟 < 阈值?"}
    Check -- "否: 触发限流" --> Sleep["退避休眠 / 缩小 BatchSize"] --> Check
    Check -- "是" --> Fetch["Keyset 查询: id > LastProcessedId TOP N (带过滤条件)"]
    Fetch --> Empty{"结果集为空?"}
    Empty -- "是" --> Done["更新任务状态为 COMPLETED 并触发校验"]
    Empty -- "否" --> Transform["Transformation 层: 版本兼容字段映射 + 校验"]
    Transform --> Batch["目标库幂等 Batch Update / Insert (单批独立事务)"]
    Batch --> SaveCkpt["更新 LastProcessedId = 本批最大 id + 累计统计"]
    SaveCkpt --> Check
```

### 2. SQL Server / MySQL Keyset 分页与幂等批处理骨架

```sql
-- 1. Keyset 游标分页（避免 OFFSET N 随深度线性退化）
SELECT TOP (@BatchSize)
    Id, OrderNo, Status, Payload, UpdatedAt
FROM dbo.WarehouseOrder WITH (NOLOCK) -- 或按隔离级别要求选用合适提示
WHERE Id > @LastProcessedId
  AND Status IN ('CLOSED', 'CANCELLED')
  AND UpdatedAt < @CutoffTime
ORDER BY Id ASC;

-- 2. 批处理进度表（支持多任务/多表独立断点续跑）
-- MigrationProgress(TaskName PK, LastProcessedId, BatchSize, ProcessedCount, Version, UpdatedAt)
```

- **复合主键或非连续单调键处理**：若主键为 UUID 无序键，优先使用单调递增的复合游标 `(CreatedAt, Id)`（`(CreatedAt > @lastTime) OR (CreatedAt = @lastTime AND Id > @lastId)`）并建立对应联合索引，防止遗漏同时间戳边界记录。
- **跨版本兼容（Schema & 语义演化）**：当目标代码已迭代至新版本，但历史数据仍留存旧枚举或缺失必填关联字段时，Transformation 框架按源记录版本号/特征字段分支补齐默认值（Backfill）并记录不可自动修复的脏数据死信清单（DLQ），不让单条异常记录卡死整批迁移。

## 生产实战与诊断锚点

- **面试口述切入点（CargoWise WMS 迁移 & 荣耀商城历史订单归档）**：
  - 在 **CargoWise WMS** 基于内部 Transformation 框架开发大批量历史数据迁移逻辑，采用 **Batch Update + `LastProcessedId` 进度检查点** 实现稳定断点续跑、主从低压力限速及跨版本数据结构兼容；在 **荣耀商城订单中心** 设计并落地历史订单迁移子系统，定期归档半年前的终态订单，持续控制在线核心订单表体积并保持索引查询高效平稳。
- **线上高频踩坑与诊断锚点**：
  1. **批量删除引发索引空洞与 Binlog 风暴**：归档迁移若伴随清理源表历史行，每次 `DELETE` 同样必须按主键范围小批执行；在 MySQL InnoDB 下大量删除不会立刻缩减 `.ibd` 物理文件，需配合低峰期可控表重组或按时间分区表直接 `DROP PARTITION`。
  2. **非终态误迁移风险**：迁移条件必须二次校验终态与时间窗口（如 `UpdatedAt < NOW() - 180d AND Status IN (终态集)`），防止在途订单被误归档。
  3. **多表外键/关联一致性**：订单主表与明细表、扩展表需按主表 `OrderId` 批次驱动关联迁移，先写目标主子表（或先校验完整性）再清理源端，确保任意时刻读取完整。

## 连环追问清单

1. **为什么不用 `LIMIT offset, size`（或 `OFFSET ... FETCH NEXT`）而一定要用 `LastProcessedId`？**
   - `OFFSET 1000000` 时数据库仍需扫描并抛弃前 100 万行再取 N 行，越往后耗时呈 $O(N)$ 线性恶化且极易受期间插入删除影响导致**漏数据或重复读**；`id > LastProcessedId` 直接走聚簇索引 Seek，无论迁移到第几千万行，每批耗时始终稳定在几毫秒。
2. **如果某批数据有 1000 条，写到第 500 条失败或超时了，断点怎么恢复才不丢不错？**
   - 整批目标端写入包裹在**单个短事务**中（全成或全败），只有事务提交成功后才更新 `LastProcessedId`；且目标端写入必须具备**幂等性**（例如先查/唯一索引防重/`MERGE`）。即便在"目标提交成功、更新 `LastProcessedId` 前进程崩溃"的极窄窗口重跑，幂等写入也能保证结果完全一致。
3. **历史订单迁入归档库后，用户或客服偶尔还要查半年前的订单，怎么无缝兼容？**
   - 采用"**热冷路由 + 联合兜底查询**"：C 端订单列表默认查最近半年在线热库，当明确勾选"半年以前订单"或按单号在热库查不到时，路由或异步聚合至历史归档库（或 ES 索引）；对归档库采取只读索引优化（覆盖查询场景即可，无需支撑高并发写）。
4. **如何验证几千万条迁移数据一条不漏、字段转换完全准确？**
   - 分三层校验：① **数量与边界对账**（源表符合条件总行数 vs 归档表行数 + 脏数据 DLQ 行数）；② **分层抽样/分段 Hash 校验**（按 ID 区间计算关键字段拼接的 CRC32/MD5 聚合值比对）；③ **灰度双读对比**（迁移后短时间内部分请求同时查新旧口径做 Shadow 比对，确认 0 差异后再推进源表清理）。

## 方案选型 Trade-off

| 历史数据迁移方案 | 线上主库影响与锁风险 | 断点续跑与版本兼容能力 | 开发与运维成本 | 适用场景 |
| :--- | :--- | :--- | :--- | :--- |
| **单条 SQL `INSERT SELECT` / 全表脚本** | 极高（长事务锁表、主从严重延迟、易中断重来） | 无 | 极低 | 仅限几万行以内离线维护表 |
| **`LastProcessedId` + 幂等 Batch Update（应用层作业）** | **极低（可控批大小、限速退避、短事务）** | **极强（支持复杂 Transformation 与版本兼容逻辑）** | 中 | **业务语义迁移、跨版本数据结构转换、定期历史订单归档（推荐）** |
| **Binlog/CDC 增量同步（Canal/Debezium）+ 全量快照** | 低（异步解析日志） | 强 | 较高（需维护 CDC 链路与异构组件） | 异构实时双写、不停机整库/分库分表在线迁移 |
