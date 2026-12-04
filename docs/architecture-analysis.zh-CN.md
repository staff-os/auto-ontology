# Auto Ontology 源码架构分析

本文分析 Auto Ontology 1.4.0，源码基线为 `a397a691000819ffd86457d9a09d1ee8c3ee7291`。配套的[部署与使用指南](deployment-and-usage.zh-CN.md)记录 10.0.14.55 的具体配置和验收结果。分析中的“默认行为”指基线源码；本次部署的配置与源码差异单独说明。2026 年 12 月 4 日追加的列名校验及文本工具调用兼容修复，见 8.3、8.5 节；部署后的四项真实模型验收全部通过。

Auto Ontology 可以理解为放在数据库和 AI 之间的一本“业务词典”，再加上一张“该怎么找数据”的地图。例如，用户说“收入”，数据库里却只有订单、订单明细、价格、折扣和状态。系统先把这些字段组织成可复用的业务概念，再让问答代理沿着概念找到字段、拼出关联、执行 SQL。模型负责提出解释和查询，数据库、解析器与人工审核负责提供约束。

它的核心价值是把业务含义从每次问答的临时提示词中拿出来，成为可以保存、编辑、检索和导出的共享资产。它并不从数据库结构中自动证明业务口径，也不是一个通用 OWL 推理引擎。

## 1 整体架构与设计取舍

![整体架构](diagram/auto-ontology-architecture.svg)

系统有两条主要工作链路。

1. **准备语义**：连接业务数据库 → 抽取目录 → 采样与画像 → 生成术语、字段含义、关联和计算定义 → 保存并生成向量 → 人工校正。
2. **回答问题**：接收自然语言 → 检索相关语义 → 模型选择工具 → 检查并执行 SQL → 返回数据、SQL 和解释。

把耗时的语义生成提前做，可以避免每个问题都重新理解整个数据库；把最终计算留给源数据库，可以避免将所有业务记录复制到模型上下文。代价是多了一套需要维护、刷新和验证的语义资产。数据库变更、模型更换和人工口径调整，都可能使目录、语义、向量三者不同步。

| 组件 | 实现和入口 | 主要职责 |
| --- | --- | --- |
| Web 与公共 API | Next.js 16、React 19，`frontend/app` | 登录、权限、管理界面、会话持久化、SSE 代理 |
| Python 后端 | FastAPI，`server/__main__.py:create_app` | 目录和语义 API、连接管理、问答执行、模型导入导出 |
| 采集服务 | FastAPI，`ingestion_service/__main__.py` | 数据采集调度、语义编译调度、重置与取消 |
| 持久化 | PostgreSQL 17、SQLAlchemy Core、Prisma | 目录、业务语义、用户、设置和会话 |
| 向量检索 | pgvector、`langchain_postgres.PGVectorStore` | 物理目录、语义节点、对话节点和路径的相似度检索 |
| MCP | FastMCP，独立 `mcp/` 包 | 面向外部代理的精选只读工具 |
| 模型服务 | 四组可独立配置的端点 | 推理、辅助生成、嵌入、桥接表归属重排 |

默认 Compose 不包含 MCP 服务。项目也没有把 Redis、Kafka、Neo4j 作为运行这两条主链路的必需依赖。后台调度和问答进程管理都在 Python 服务内完成；“图”主要存储在 Postgres 的实体表和关联表中。

## 2 源码地图与阅读顺序

| 目录 | 阅读重点 |
| --- | --- |
| `frontend/auth` | `resolve-user.ts`、`with-auth.ts`、`proxy-backend.ts`，理解谁能调用什么 |
| `frontend/app/api` | 公共 API 中哪些由前端自己处理，哪些代理到 Python |
| `auto_ontology/server` | 路由、请求 DTO、服务编排；`chat/` 是运行时复杂度中心 |
| `auto_ontology/connectors` | 方言、元数据提取、执行 SQL、超时和连接生命周期 |
| `auto_ontology/catalog` | 物理数据目录建模、导入、SQL 解析、表过滤 |
| `auto_ontology/dal` | SQLAlchemy Core 查询，`schema.py` 是关系结构权威来源 |
| `auto_ontology/ingestion_service` | 两类调度器、执行互斥、采集与编译历史 |
| `auto_ontology/semantic` | 从物理结构生成业务含义；`compile.py` 是总入口 |
| `auto_ontology/retrieval/text_to_sql/react` | 问答代理的上下文、循环、工具和校验 |
| `auto_ontology/retrieval/entity_coverage` | 不生成 SQL 的问题覆盖率检查 |
| `auto_ontology/conversations` | 导入对话资料并提取对话语义图的扩展分支 |
| `auto_ontology/vdb` | 向量表、维度、HNSW 索引和持久化适配 |
| `mcp/auto_ontology_mcp` | 工具白名单、OAuth、就绪检查、SSE 转换 |
| `alembic`、`frontend/prisma` | 分别管理后端和前端的数据库结构 |
| `docs/openapi`、`skills` | API 合同与代理使用流程，不替代实现 |

推荐先读服务入口和 schema，再读编译入口，最后沿一次 Chat 请求往下跟。只看 README 的流程图容易遗漏扩展表处理、对话语义、部分失败和未执行 SQL 的接受分支。

## 3 公共网关与信任边界

### 3.1 为什么 Next.js 不只是页面

[`resolve-user.ts`](../frontend/auth/resolve-user.ts)集中解析四种身份：Better Auth 会话 Cookie、Auto Ontology API Token、本站 OAuth Access Token、SSO 身份 Token。匹配到明确的 Token 类型后，验证失败不会再把它当成另一种凭据尝试。

[`with-auth.ts`](../frontend/auth/with-auth.ts)在路由入口检查权限。API Token 继承持有者权限，不是一个不受限制的后台超级凭据。创建 Token 又要求登录会话，Token 不能继续生成 Token。

[`proxy-backend.ts`](../frontend/auth/proxy-backend.ts)重新构建发给 Python 的请求头，只从已经确认的用户生成内部身份头，避免客户端直接夹带用户 ID。返回内容使用 `private, no-store`，减少共享缓存泄露用户数据的风险。Chat 路由另有流式代理和持久化逻辑，并非普通 JSON 转发。

### 3.2 后端端口为什么不能直接开放

Python 后端信任网关传入的 `x-auto-ontology-user-id`。采集服务的 ingest、delete、reset、compile 接口也没有独立的客户端认证层。因此部署边界必须是：客户端访问 Web，Web 访问私网 Python 服务。只在页面上隐藏按钮不能保护这些接口。

本次 Compose 覆盖配置取消 3001、3002 的宿主机映射，只公开 Web 的 18040，Postgres 仅绑定宿主机回环地址。当前测试入口使用 HTTP，适用于已授权内网验证；若作为持续多人服务使用，应在前面终止 TLS，并把 `APP_URL` 改成真实 HTTPS Origin。

Zone 是组织和筛选概念，不能直接当作租户或行级数据安全边界。源码 `proxy-backend.ts` 明确说明不再通过 Zone 成员关系实施授权。业务源数据库仍需自己的只读权限与数据访问规则。

### 3.3 管理员初始化

[`seed-admin.ts`](../frontend/auth/seed-admin.ts)在启动时创建或更新环境变量指定的管理员，已存在时会重新设置密码和管理员角色。因而 `.env` 中的管理员密码不是一次性安装参数；修改页面密码后还应考虑下一次启动的覆盖行为。自助注册默认关闭。

### 3.4 前端状态与可视化实现

普通数据访问集中在 [`frontend/api/requests.ts`](../frontend/api/requests.ts)，统一基础 URL、查询参数和错误信息。`contexts/QueryProvider.tsx`提供 TanStack Query 缓存，区分服务端预取与浏览器复用，减少页面加载后马上重复请求的开销。权限判断依然在服务端执行，缓存不承担授权。

Chat 使用独立的 [`lib/useChat.ts`](../frontend/lib/useChat.ts)状态管理：消息、当前步骤、正在执行的 SQL、请求编号和 AbortController 各有作用。步骤的 start/end 事件合并为同一条进度，避免重复展示；请求编号可以丢弃上一轮迟到的图表事件；新提问会等待前一个显式 cancel 完成，减少服务端仍占有会话槽位时的 409。前端卸载只解除本地订阅，消息最终保存由服务端负责。

回答拆成文字与 SQL、以及图表或数据表两个部分。`DynamicTable`等组件把数据库结果作为结构化数据展示，`MessageBubble`组合文本、SQL 和结果。这个拆分解释了为什么最终 SQL 已经到达，而图表仍可能稍晚出现。

语义探索图的 [`GraphCanvas.tsx`](../frontend/components/explorationPage/graph/GraphCanvas.tsx)使用 Graphology 构建展示图，Sigma 绘制节点和边，d3-force 计算布局。图形布局属于浏览器交互层，不是后端关系推断算法；图上两个点靠得近，也不是数据库连接正确性的证据。

`next.config.ts`当前有意不使用 `rewrites()`直接代理后端，所有相关 API 都经明确的路由处理器执行权限检查。Dockerfile 中关于旧 rewrite manifest 的注释不能推翻这个实际实现。运行时代理目标读取 `PYTHON_API_URL`，构建采用 Next standalone 输出。

## 4 数据模型 本体如何落到关系表

[`dal/schema.py`](../auto_ontology/dal/schema.py)使用 SQLAlchemy Core 定义结构，没有使用 ORM 实体来承载数据库状态。关系分成三层。

### 4.1 物理目录层

`catalog_database → catalog_schema → catalog_table → catalog_column` 通过父外键表达包含关系，并使用级联删除。这样删除数据库节点可以由数据库约束清理从属节点，而不依赖应用遍历整张图。

节点 ID 使用 Text 类型的 UUID 字符串。一个原因是 URL 中传来格式错误的 ID 时，查询可以返回空结果，而不因 PostgreSQL UUID 转换异常变成 500。名称唯一约束按父级限定，例如同一 schema 下的表名唯一。

`column__foreign_key` 保存物理外键，`table__join` 等结构表达表级关联。查询历史通过 `sql_query` 及其到表、列的关系保存。目录记录“实际有什么”，语义记录“这些东西表示什么”。

### 4.2 业务语义层

| 语义对象 | 具体存储 | 销售示例 |
| --- | --- | --- |
| 术语 | `term` | Customer、Order、Order Item |
| 表与术语映射 | `table__term` | `sales.orders` 表示 Order |
| 字段业务属性 | `column_attribute`、`column_attribute__term` | Order Date、Customer Region |
| 字段承载属性 | `column__has_attribute` | `orders.order_date` 承载 Order Date |
| 字段引用另一对象 | `column__semantic_fk` | `orders.customer_id` 引用 Customer 标识 |
| SQL 属性 | `sql_attribute`、`sql_attribute__term` | 明细净额 `quantity * unit_price - discount_amount` |
| 表副本家族 | `term_family`、`term__term_family` | OLD / NEW 两套同构表中的概念隔离 |

双下划线用于区分关联表和实体表。`HAS_ATTRIBUTE` 与 `SEMANTIC_FK` 分开存储，前者表示“这个字段就是该属性”，后者表示“这个字段指向另一属性”。这两种关系的语义和约束不同，不能简单合成一条无类型的边。

`column_attribute__term` 除复合主键外还有 `UNIQUE(attribute_id)`，保证一个属性属于一个术语。SQL 属性也有相似约束。`column_attribute.table_id` 则有意不是外键，兼容导入中缺少物理上下文的情况；不能看到字符串 ID 就假设数据库保证了引用完整性。

术语有 `generation_status=generated/fallback`。`fallback` 是模型失败后生成的占位项，不能因为它已经出现在图中就认为业务语义已正确构建。

### 4.3 三套 schema 与一致性

| PostgreSQL schema | 所有者 | 内容 |
| --- | --- | --- |
| `public` | Alembic、Python DAL | 目录、语义、关系、编译历史等 |
| `frontend` | Prisma | 用户、会话、OAuth、API Token、配置、界面聊天数据 |
| `vdb` | 向量存储适配层 | 数据目录和语义等向量集合 |

[`dal/session.py`](../auto_ontology/dal/session.py)为连接固定 `search_path=public`，防止数据库中出现同名用户 schema 后，未限定表名意外指向另一套对象。`write_transaction()`支持复用外层事务，但业务实体提交、向量写入、异步编译并不整体构成一笔跨阶段事务。

部署必须完成 Alembic 和 Prisma 两个迁移任务。服务启动还通过 `require_current_schema()`检查版本，避免“进程启动成功、每个业务接口却因缺表而失败”。

## 5 连接器与数据采集

[`connectors/registry.py`](../auto_ontology/connectors/registry.py)注册 PostgreSQL、MySQL、Databricks、DuckDB、Snowflake、ClickHouse、HeavyDB、Kyuubi、SQLite、Trino、BigQuery 共 11 种连接器；`postgres` 和 `postgresql` 是同一种连接器的两个 URL scheme。

连接 URL scheme 不一定等于 SQL 方言名。比如 HeavyDB 采用 SQLGlot 能识别的相近方言，避免把不可识别的名称直接传给 SQL 解析器。各连接器承担元数据访问、查询执行、超时、错误转换、连接释放等差异。

UI 管理的连接优先于 `CONNECTION_STRINGS`；只要存在前者，环境变量连接就不再作为额外数据源合并。连接创建接口返回 201 仅表示连接信息保存成功，后续采集属于异步、尽力触发的工作。

连接与目录数据库共用 `catalog_database` 记录，数据库名称也是连接身份，避免另外维护一张容易失配的连接表。[连接服务](../auto_ontology/server/connections/service.py)在配置完整 Vault 时把凭据存入 Vault，否则把连接 JSON 存在数据库记录中；这个回退分支没有额外的应用层加密。公共接口序列化时剔除密码、私钥等字段，编辑时留空表示沿用旧凭据。因此“页面读不到密码”和“数据库备份不含密码”是两件事。本次没有启用 Vault，备份应按含凭据资产管理。

修改连接后会尽力刷新连接器缓存、预热聊天 worker 和 SSO 联邦缓存。schema 白名单或表过滤规则变化还会重新采集。删除连接先清除连接信息，再异步删除目录和语义；HTTP 成功也不保证所有下游数据已经清理。连接配置、缓存、采集之间是一组有顺序的操作，不是统一提交的分布式事务。

[`ingest.py:run_ingest`](../auto_ontology/ingestion_service/ingest.py)按顺序执行：

1. `ingest_catalog()`提取并持久化表、列、键、视图、查询历史等目录信息。
2. 若启用 PII 检测，识别并传播敏感数据标签。
3. `CatalogEmbeddingRowsOp`把目录转成可嵌入文本。
4. `batch_embed_chunks()`分批调用嵌入服务。
5. 第一批有效向量到达后才删除该数据库旧目录向量，再持续写入各批结果。

延迟重置可以避免模型端点完全不可用时立刻清空旧索引，但第一批成功、后续失败仍可能留下不完整的新索引。采集不是完全原子的“构建新版本后切换指针”。因此验收应核对数量、错误和查询结果，而不只搜索日志里的 started/finished 字样。

采集服务在启动时运行一次，之后按 `INGEST_INTERVAL_HOURS` 调度，默认 24 小时。每轮重新载入连接。语义调度器首次等待采集首轮完成，减少空目录上的编译竞争。它们是服务进程内的调度器，不能直接等同于带分布式租约和持久任务队列的调度平台。

## 6 语义编译 从结构到业务含义

总入口是 [`semantic/compile.py`](../auto_ontology/semantic/compile.py)，单表主过程是 [`visit_enter.py:process_table`](../auto_ontology/semantic/visit_enter.py)。这部分是系统最重要的离线计算。

### 6.1 单表阶段

`pipeline.py`查询“还没有术语的表”，按稳定的数据库、schema、表名顺序排序。LLM 提取可以并行，提交通过 `_OrderedCommitQueue`按确定顺序进行，避免同名术语究竟归属哪张表由网络响应快慢决定。

单表过程依次结合：

- SQL 采样、字段唯一性和低基数值探测，给模型提供真实取值；采样不等于全量约束证明。
- 主键、已有外键和模型建议，区分实体、引用字段及连接表。
- 字段说明生成，补足业务可读描述。
- 通过 Pydantic 结构化输出生成术语和属性分配，并清洗不合法的字段引用。
- 保存术语及其字段关系，随后生成语义向量。
- 可选的表级 SQL 属性生成，默认关闭。

源码会采样最多约 1000 行，并以样本 distinct ratio 辅助判断唯一性。像 95% 的阈值只能说明样本表现，不能取代源数据库 UNIQUE 约束。

### 6.2 跨表阶段及执行顺序

| 顺序 | 过程 | 原因 |
| --- | --- | --- |
| 1 | 术语家族识别 | 区分 OLD/NEW 等表副本，降低跨版本错误关联 |
| 2 | 扩展表识别 | 找出同一实体的附加表，把其独立键属性转为引用父实体 |
| 3 | 语义外键解析 | 先用声明外键，否则搜索候选并让模型选择，默认结合真实取值和 JOIN 验证 |
| 4 | 未匹配外键处理 | 把无匹配字段归回本表术语，或为连接表建立合适术语 |
| 5 | 从查询历史提取 SQL 属性 | 复用历史计算表达式；每术语最多约 10 个候选，不代表按实际使用频次排序 |
| 6 | 桥接表 SQL 属性 | 推断跨对象计算，并使用 reranker 选择归属术语 |
| 7 | 字段属性说明 | 综合术语、字段、样本、格式、外键和家族补足说明 |

扩展表处理必须先于语义外键解析，否则后者可能重新建立刚刚应该消除的独立实体解释。这个步骤已在源码中实现，是阅读当前实现时应补在旧概述之外的细节。

外键验证默认开启，推断关系需要能在源数据库中得到匹配证据。但存在一条 JOIN 结果不等于证明整表引用完整、方向合理或业务关联唯一。`use_in_join_paths`控制候选边是否进入默认路径；后续编译可能重新选择默认关联，不能将一次手动关闭理解为永久冻结。

### 6.3 增量、失败与人工修改

只编译没有术语的表，使人工已编辑的术语通常得以保留，也节约模型调用。但它不是完整的差异检测系统：已有术语的表即使结构或含义发生变化，也不能假设下一轮一定自动重建。

`TableCompilationError`会在各表处理完后汇总失败；其他成功表仍可能进入后处理。若某表已写入术语、随后写属性或嵌入失败，下一轮“没有术语”的筛选可能跳过它。模型失败形成的 fallback 术语同样可能不再自动重试。应看 `last_failure_at`、错误日志、术语生成状态和实际映射，而不是仅看 `calculated=true`。

重置语义层会异步删除并重建，不能作为日常探测手段。已有人工修改时，先导出备份，再决定最小修复范围。

## 7 向量检索与图路径如何合作

物理目录集合是 `vdb.data_objects_layer`，业务语义集合是 `vdb.semantic_layer`。概念、字段业务属性、SQL 定义各有自己的文本和元数据，检索结果仍通过 ID 回到关系数据库获取可靠的结构上下文。

[`react/catalog.py`](../auto_ontology/retrieval/text_to_sql/react/catalog.py)的 `retrieve` 做三类工作：

1. **按含义搜索**：对术语、属性和定义做向量检索；无语义覆盖的外键或连接表可回退到目录集合。
2. **按名称搜索**：补足精确字段名、缩写和编码等向量检索不擅长的内容。
3. **扩展图关系**：从属性找到列、从术语找到表，补充字段、样本值、关联路径和相似表副本。

另一个容易忽略的实现细节是字段说明的来源：`catalog.py:_with_own_descriptions()`默认只给 SQL 代理展示物理目录列自己的描述。只有开启 `TEXT_TO_SQL_REACT_ATTRIBUTE_DESCRIPTIONS`，才允许按认证情况选用 ColumnAttribute 描述。因此只修改术语侧属性描述，并不保证默认 SQL 提示中的字段说明同步改变。本次折扣口径校正同时更新目录列和业务属性，并新增 SQL 属性保存计算定义。

这里的图路径由 [`dal/attributes.py:find_join_path`](../auto_ontology/dal/attributes.py)等函数实现，底层是关系表查询。图用于补全连接上下文，向量用于找候选，两者不是互相替代的检索算法。

向量实现使用 HNSW 和余弦距离。基线模型为 2048 维，而 pgvector 的普通 vector HNSW 维度限制使实现选择把列转换为 halfvec 并使用 `halfvec_cosine_ops`，代价是浮点精度降低。建索引是 best-effort，失败后仍可能顺序扫描，因此“检索可用”不代表索引性能已正确。

基线默认把向量维度设为 2048。本次增加 `EMBED_DIMENSIONS`以支持实测的 1024 维嵌入服务，原默认值保持不变。修改变量不会转换已有数据；更换模型或维度必须安排索引重建。即使两个模型维度相同，其向量空间也不能混用。

嵌入客户端还有两套时间预算：批量采集默认每次请求可等 600 秒，目录或语义的小批量更新默认只等 60 秒并重试一次。编译过程也会调用后者，因此“批量采集通过”不能保证“编译中的重新嵌入通过”。本次实测发现慢速端点的排队请求超过后者预算，增加了 `EMBED_INTERACTIVE_TIMEOUT_S`配置，保留 60 秒默认值，本环境设为 300 秒。另外，`utils/retriever.py`的查询向量化仍使用独立的 60 秒超时、最多三次尝试，未受该变量影响；不能把写入侧超时配置误认为全局模型超时。

## 8 一次问答的完整实现

### 8.1 从请求到子进程

公共入口是 `POST /api/chat/completions`。前端检查权限和会话归属，Python 路由再取得已认证身份。没有 `conversation_id`时是无状态请求；有 ID 时参与会话持久化和图表生成。

[`server/chat/worker.py`](../auto_ontology/server/chat/worker.py)使用预热子进程池。子进程提前初始化检索器、连接器和模型客户端，以降低第一次查询的冷启动成本。选择进程隔离的实际原因是：同步数据库驱动或 C 扩展阻塞时，普通协程取消未必能终止工作；进程可以被终止并补充。

同一用户的同一会话只允许一个在途任务，重复提交返回 409；不同会话可独立运行。池没有一个足以作为系统限流器的固定并发上限，负载上升时会拉起新的进程，所以容量规划必须考虑进程数、连接池和模型配额的乘积。

浏览器离开页面不等于取消查询。服务会继续消费结果并保存，可以通过 watch 重新订阅；显式 cancel 才会真正终止 worker。前端 tee 上游 SSE 的行为也会影响“客户端断开”的定义。

### 8.2 主流程并非固定的多智能体流水线

[`text_to_sql/pipeline.py`](../auto_ontology/retrieval/text_to_sql/pipeline.py)目前的主路径相当精简：`ReactSQLAgent` → 成功后的 `ResponseAgent`，或不能回答时的解释分支。目录中保留其他 agent 类，并不意味着每个问题都会依次调用它们。

[`react/loop.py:run_episode`](../auto_ontology/retrieval/text_to_sql/react/loop.py)让推理模型反复选择工具。模型初始不获得完整 schema，而是通过检索逐步建立已知上下文。

| 工具 | 行为 | 是否再次调用 LLM |
| --- | --- | --- |
| `retrieve` | 搜索含义和名称，返回字段、定义、值、JOIN 路径 | 工具自身不调用生成 LLM，但使用嵌入模型 |
| `run_sql` | 校验 SQL、执行试探查询、返回结果 | 否 |
| `submit` | 最终校验并执行，或提交信息类回答 | 否 |
| `grep` | 检索超出展示上限的已保存查询结果 | 否，默认关闭 |
| `ask_user` | 调用宿主提供的澄清回调 | 受环境开关、回调和模式限制，默认不可用 |
| `predict` | 调用预测分支生成 PQL 并请求 KumoRFM | 是，且预测默认关闭 |

默认最多 24 次工具调用、10 次 SQL 运行，观察文本上限 8000 字符，展示结果上限 100 行。重复的同参数工具调用被去重，但仍消耗预算。最后一次机会只提供回答工具。无工具调用、模型持续失败或预算用尽，都有不能回答的退出分支。

### 8.3 SQL 接受之前有哪些检查

[`react/run_sql.py`](../auto_ontology/retrieval/text_to_sql/react/run_sql.py)使用 SQLGlot 检查单条查询、语句类型、子树中的写操作及有副作用函数；随后校验实际目录中的表列名，并拒绝未在检索结果中出现的表。连接器执行层还在支持的数据库上使用只读事务和查询超时。

`submit`还可做聚合关联重复计数检查、问题条件检查、空结果过滤条件探测；错误作为观察返回模型，使同一个推理循环自行修改。它没有一个无条件证明业务正确性的独立 SQL 裁判模型。

本次在上述流程中增加了明确输出列名的检查，实现在 [`react/output_contract.py`](../auto_ontology/retrieval/text_to_sql/react/output_contract.py)，调用位置为 `submit`完成只读与目录检查之后、实际执行之前。问题明确要求 `Return region and revenue` 时，SQL 返回 `region, net_revenue` 即被拒绝，观察消息会给出预期列名和实际列名，要求模型使用 `AS` 修正。程序不会在返回后偷偷改名，也不会因同一 SQL 重试或到达最后一次提交而跳过此检查。

检查读取 SQLGlot 最外层投影的名称和顺序，支持 CTE 与 UNION 的结果列语义，并处理 PostgreSQL 等方言的未加引号大小写折叠。SQLite 的标识符匹配不区分大小写，但结果别名会保留大小写，不能把两者混为一谈。输入识别刻意限制为明确的英文 `Return [columns/fields] ...` 或中文 `返回 ...` 标识符列表；当前标识符限定为 ASCII 名称，可用反引号或双引号包裹。含业务描述、表达式、重复或冲突列表等情况不据此推断列名；它不是覆盖任意自然语言的输出模式推理器。最终列契约也不证明计算公式正确，业务验收仍独立核对 SQL 和数值。

需要特别区分“接受查询”和“实际执行”：当连接器报告查询费用预算已耗尽时，存在通过 schema 检查后接受未运行 SQL 的分支。外部调用者必须看是否真实返回执行数据，不能只看代理正常退出。

默认的聚合 fanout 检查依赖可证明的采样和单列关联证据，不能覆盖一切多对多或复合键错误。源数据库只读权限仍是必要的最后约束，不应只依赖 SQL 字符串过滤。

### 8.4 为什么 SQL 正确仍需核对文字

基线默认直接采用模型在 `submit`时写出的 response，而这段文字可能在最终 SQL 执行之前形成。`TEXT_TO_SQL_REACT_ANSWER_SYNTHESIS=true`可以在执行后，利用实际行和语义来源重新生成回答；本次测试开启此选项。

该分支有有限的数字一致性检查和重试，失败时可回退到直接展示行值，但并不证明每个自然语言推断都正确。数据被截断、结果过大或没有实际执行等情况也会影响这一机制。因此验收分别检查 SQL、行、单位、粒度、范围和文字，而不只判断 HTTP 200。

### 8.5 模型写出了说明，为什么用户仍看到通用失败

修复前的广告支出负例暴露了工具协议兼容问题。真实模型已执行 `retrieve(purpose="information")`，随后写出目录不包含广告支出、无法计算的解释。但其最终提交是普通 `content` 中的完整 `{"name":"submit","arguments":{...}}` JSON，`tool_calls` 仍为空。循环两次提醒后退出为 `no_submission`，上层用通用的“无法构造查询”替换了这段具体解释。[独立诊断摘录](evidence/sales-demo-followup-diagnosis.json)保留这一过程；它与公共 API 验收报告分开记录。

本次增加 [`react/text_submission.py`](../auto_ontology/retrieval/text_to_sql/react/text_submission.py)，在循环处理回复前将这种明确、完整的 JSON 规范化为一个 `submit` 工具调用。只接受单个完整对象或完整 JSON 代码块，工具必须在当前可用列表内，参数名与类型必须合法；已有原生调用、解析失败的原生调用、混有解释的零散 JSON、普通自然语言回答和其他工具名称均不恢复。原始文字与模型元数据保留，轨迹额外标记 `tool_call_source="text_json"`，恢复的调用和 `ToolMessage` 使用相同 ID。

恢复后继续经过原来的调度、次数预算、只读与目录检查，以及无 SQL 回答的检索门槛。目录查询抛出异常不会设置 `information_retrieved`，因此不能靠一段“数据缺失”文字把检索故障伪装成有依据的答案。该修复解决提交格式被丢弃的问题，并不自动证明所有缺失判断真实：检索完成不等于搜索召回完整，也不等于目录外部不存在数据。本次广告结论同时经过实际四表样例的人工核对。

相应测试覆盖列别名纠错、顺序、重复与最后一次提交、大小写、JSON 规范化、检索失败和非法 SQL 拒绝。相关 ReAct 回归与样例验收门槛测试共 **699 项通过**；新验收逻辑要求广告负例同时明确提到广告支出、数据缺失和无法计算，通用失败文案会失败。完整记录见[回归日志](evidence/sales-demo-followup-pytest.log)和[四项人工复核](evidence/sales-demo-followup-manual-review.json)。

## 9 可回答性与 MCP 的位置

[`entity_coverage/pipeline.py`](../auto_ontology/retrieval/entity_coverage/pipeline.py)先抽取问题中的实体，再检索候选，最终根据距离和样本值匹配评价覆盖。它回答“有没有描述这些概念”，不回答“最终 SQL 一定正确”。Chat 主链路不会自动先执行这个完整覆盖检查。

本次实际测试提供了一个反例：销售库不包含广告费用表或字段，对“2026 年 11 月广告支出”的覆盖检查仍返回 `coverage=1.0`，候选是 Discount Amount 和 Quantity。向量相近只说明文本相似，不能建立广告费用与折扣的业务等价关系。使用者必须核对候选来源和最终执行结果，不能把覆盖率当作自动放行条件。

MCP 的 [`tools.py`](../mcp/auto_ontology_mcp/tools.py)从公共 API 选择明确的只读白名单，突出术语、属性和定义，不把全部管理接口直接暴露给代理。`check_readiness`合并目录、连接和语义状态；`ask_question`适配 Chat SSE，并限制返回行数。

MCP 工具与 ReAct 内部工具属于不同层：外部代理调用 `ask_question`，才会进入后端的 `retrieve/run_sql/submit`循环。不能把两份工具清单混在一起理解。

MCP 使用用户 OAuth 身份访问同一个 Next.js 网关。握手公布的工具是运行时权威来源。就绪返回也有能力边界：某些检查对当前用户无权限时会记录为 unverified；`calculated`只表明存在术语，不是所有表、向量、连接和业务定义都已逐项验收。

## 10 人工治理与模型交换

术语的名称和描述、字段属性、SQL 属性可以被编辑或认证。认证字段表达“有人审核过”，并不会自动把检索切换为“只使用认证元素”，也没有由此获得数学意义上的正确性证明。

SQL 属性是可复用的受审计算表达式，适合固化收入、毛利、活跃用户等口径。创建前应走 `/api/sql-attributes/validate`，保存后重新读取，并通过真实问题验证绑定表列、过滤条件、单位和粒度。

[`model_interchange/service.py`](../auto_ontology/server/model_interchange/service.py)使用安全 YAML 解析和 Pydantic 校验，支持原生格式及 Apache Ossie 转换。目录和语义实体的身份冲突会被显式检测，不能因为名称相同就自动合并。

DAL 导入的关系数据有事务边界；之后 flush embedding 的过程是另一个阶段。因此“模型导入支持事务”不能推导为“目录、语义、向量和对外发布均原子切换”。如果嵌入失败，必须检查保存结果和向量状态，而不是直接重试带覆盖的导入。正式迁移应先做范围明确的导出，再导入隔离环境，再比较重新导出的内容。

当前没有通用的分析结果行写回接口，也没有完整的版本发布、审批、原子切换产品流程。治理文档不能把技能中建议的人工流程当作产品已实现的功能。

## 11 对话语义图与预测扩展

当前代码已经超出纯数据库词典。`auto_ontology/conversations/`能把对话问答对和时间锚点导入目录，以图节点表示对象、事实、偏好、事件、状态、目标、提议和请求，并区分知识关系与语义关系。

它使用独立的对话轮次、概念节点和单跳路径向量集合，避免长对话向量淹没普通数据库表的检索。`react/conversation.py`是相应读取分支。它与前端用于展示聊天记录的 Prisma 会话不是同一概念：一个是被分析的知识资料，一个是产品使用过程中的聊天记录。是否调用对话检索受配置控制，不能看到源码存在就认为常规部署已自动建立企业对话知识库。

`retrieval/kumo/`是预测分支：根据已检索表构建关系图，产生 PQL，再调用 KumoRFM。配置 URL 不等于启用功能；功能开关默认关闭。这条路径会向预测服务传递数据，容量、授权和数据流向应单独审查。本次销售验收不启用预测。

## 12 配置、运行状态与性能

功能开关统一来自 `infra/feature_flags.json`，前端生成相应定义。解析优先级为数据库 `frontend.configurations` → 环境变量 → 注册表默认值。因此改 `.env`后没生效时，要先检查是否有数据库设置覆盖。

模型有 REASONING、NON_REASONING、EMBED、RERANK 四组 endpoint/key/model 配置，每个字段可以分别回退到 DEFAULT_MODELS。复制示例时遗留的角色级占位密钥会覆盖默认密钥；只设置 DEFAULT 并不足以消除所有错误配置。

[`utils/llm_invoke.py`](../auto_ontology/utils/llm_invoke.py)并不是对任意“OpenAI 兼容”提供商都采取同一种客户端。模型名以 `openai/`、`azure/`、`aws/`开头时使用 ChatOpenAI，其他情况使用 ChatNVIDIA。结构化输出、工具调用、思考参数和错误重试的兼容性，应以实际服务调用验证。

主要资源成本来自：编译阶段的多轮 LLM、采样 SQL 和嵌入；问答阶段的循环模型调用及源数据库查询；并发 worker 各自持有的数据库连接和缓存。`SEMANTIC_LLM_MAX_INFLIGHT`约束编译调用，但不能替代整个系统的全局容量控制。

后端和采集服务区分 liveness 与依赖就绪检查。数据库短暂不可用时，不应只因依赖故障而无休止重启应用。运维还需要结合迁移任务、采集日志、编译历史、向量数量和真实问题检查。

## 13 架构优势和当前边界

| 设计 | 带来的好处 | 必须理解的边界 |
| --- | --- | --- |
| 语义与问答分离 | 含义可复用，减少重复解释 | 语义资产会过期，需要重新验证 |
| Postgres 同时承载关系与向量 | 部署组件较少，方便关联查询 | 多 schema、多连接池、多阶段写入仍有复杂性 |
| 模型选择工具，确定性规则约束执行 | 具备探索能力，错误可反馈修复 | 不保证业务口径，也不能覆盖所有聚合错误 |
| 增量只处理无术语表 | 保留人工修正、减少调用 | 部分失败、结构变化可能需要显式修复 |
| Next.js 统一鉴权 | UI、脚本、MCP 共用权限 | 私网后端必须与公共入口严格隔离 |
| 可导出语义模型 | 能迁移和版本化审阅 | 不等同于产品内已有原子版本发布 |
| 人工认证 | 审核责任可见 | 默认不是检索硬门槛 |

## 14 如何判断是否适合接入

如果企业有多套数据库、同名异义指标、频繁变化的问题，以及需要多代理共同使用的业务定义，这种“目录加语义加验证”的架构有实际价值。接入工作的重心应是选定代表性问题、定义正确结果、整理核心口径，并用反例验证。

若只有一张结构简单的表和固定报表，直接编写 SQL 或建立成熟的语义视图可能更经济。Auto Ontology 的额外成本应通过准确率、错误类型、响应时间、模型调用量和人工维护成本来评估，不能只通过生成了多少术语或图谱是否漂亮来评价。

本次销售用例刻意包含取消、退款、月份边界、整行折扣和一对多明细，用来检验语义是否真的帮助系统回答业务问题。实际经历了检索用途选错、把折扣金额当比例、输出列别名不遵守要求和缺失数据解释不足等问题。先保存通用检索说明、校正目录与属性描述并新增净额 SQL 定义，再修复明确列名校验和文本工具调用兼容后，四项真实模型验收全部通过：总收入、地区、中文商品及缺失广告支出。问题、业务数据和数值基准未改变，负例门槛反而加强。部署文档同时保留失败历史和本轮通过证据；这一结果只证明本组数据与问题下的行为，不将其推广为生产准确率。


## 15 新库界面复现补充：数据库范围必须贯穿整条链路

2026-12-04 的新库实测在同一实例中同时接入两个同构 PostgreSQL 数据库，暴露出单库演示无法发现的边界。SQL 属性服务原先在多个连接下读取混合 schema，再按 schema/表名解析列，可能把新库公式绑定到旧库列。本地修复在 `server/sql_attributes/service.py` 中先解析 SQL 的数据库限定名，再读取该库目录并保存列引用；未指定库的多连接 SQL 明确拒绝。模型导出验证比页面“保存成功”更强，因为可以直接核对引用 ID 所属数据库。

另一个边界位于问答执行层：`retrieval/text_to_sql/connector_routing.py` 原先比较 schema、表名时丢弃 PostgreSQL 数据库限定名。本地修复为 PostgreSQL 连接保留这层限定，避免歧义或错误回退。不过，执行阶段能选择数据库，不等于检索阶段已经缩小范围。Chat UI 原先没有把已有 `target_db` 能力开放给用户，本轮在 `ChatView.tsx` 增加查询数据库选择，通过 `useChat.ts` 交给现有请求结构。后端 `_build_state()` 验证目标数据库，`ToolContext.database_name` 进一步约束目录/向量检索和执行连接。

这三层职责应分别验证：**界面选择决定检索范围，SQL 路由决定执行连接，SQL 属性保存决定语义引用归属。** 自然语言中的库名不能代替明确范围参数；范围参数也不是新增的权限隔离机制，鉴权仍由已有网关和数据库账号负责。新库的完整操作、失败历史、部署镜像、界面截图与最终验收见[部署文档第 14 节](deployment-and-usage.zh-CN.md#14-新测试库的完整界面复现2026-12-04)。

本轮还验证了“提示词”与“提交约定”的区别：通用提示要求缺失指标时说明无法计算，真实模型仍可能只列缺失字段。`output_contract.missing_data_contract_rejection()` 因此针对问题中明确的中英文缺失说明要求，检查无 SQL 回答是否说明计算后果；`loop.submit()` 在已有检索门槛之后退回不完整回答，让模型纠正。该检查不写入业务答案，也不证明模型关于数据缺失的判断真实；不覆盖所有自然语言同义表达。它与列名校验一样属于确定性输出约束，模型仍可能未提交工具调用而失败，不能把通过一次验收解释成消除了模型波动。
