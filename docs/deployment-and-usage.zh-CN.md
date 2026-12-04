# Auto Ontology 实际部署与使用指南

本指南对应 2026 年 12 月 4 日在 `10.0.14.55` 建立的 Auto Ontology 1.4.0 测试环境。首次部署基线为 `a397a691000819ffd86457d9a09d1ee8c3ee7291`；本次交付基于更新后的 `dev`，包含嵌入适配、问答输出校验及多数据库修复。全新测试库已完成 SQL 导入到界面问答的完整复现，最终四项全部通过，相关回归 **938 项通过**。最新操作、截图和结果见第 14 节；第 7 节保留原库历史验收。架构原理见[源码架构分析](architecture-analysis.zh-CN.md)。

## 1 环境与访问入口

| 项目 | 本次设置 |
| --- | --- |
| 服务器 | `10.0.14.55`，Linux x86_64 |
| 部署目录 | `/home/module/auto-ontology-1.4.0` |
| Compose 项目名 | `ontology-demo` |
| Web 入口 | `http://10.0.14.55:18040` |
| 管理员邮箱 | `ontology-admin@example.local` |
| 管理员密码 | 服务器部署目录的 `.env` 内，随机生成，文件权限 600 |
| Postgres 宿主机入口 | `127.0.0.1:15440`，不对外网卡开放 |
| 后端 / 采集端口 | 仅 Compose 网络内的 3001 / 3002 |
| 业务样例数据库 | `sales_demo`，schema 为 `sales` |
| 业务只读账号 | `ontology_demo_reader` |
| 应用数据库 | `auto_ontology` |
| 持久卷 | `ontology-demo_postgres_data` |
| pgAdmin | 默认不启动；需要时通过 `admin` profile 启动，绑定回环 15050 |

密码、模型密钥和 API Token 不写入本指南。具备服务器权限的管理员可在服务器编辑器中查看 `.env`，不要将完整文件复制到聊天、截图或工单。

本次选用单机 Compose，复用仓库原生 `docker-compose.yml`，只添加[隔离覆盖文件](../dev_tools/sales_demo/compose.override.yml)。官方 Kubernetes 安装仍以仓库 [`DEPLOYMENT.md`](../DEPLOYMENT.md)和 Helm chart 为准。

## 2 部署前检查与模型选择

服务器已有较多 Docker 服务，5432 已被占用。本次预检可用内存约 75 GiB、根分区可用空间约 97 GiB；这些是预检时的快照，不是项目最低配置要求。机器有一张 RTX 4090，但 Auto Ontology 应用自身无需 GPU，只有本地模型服务需要。

执行基础预检：

```bash
docker compose version
docker ps --format '{{.Names}} {{.Ports}}'
free -h
df -h /
ss -lnt
```

本次 Docker Compose 为 v5.3.0。覆盖文件使用 `!override` 和 `!reset`，旧版 Compose 若无法识别，需要升级 Compose 后再用；不要忽略合并错误，导致内部 API 端口意外公开。

### 模型实测配置

| 角色 | 服务与模型 | 实测范围 |
| --- | --- | --- |
| 推理 / 辅助模型 | `http://10.0.14.60:5006/v1`，`qwen3-30b-a3b` | 普通响应、结构化输出、工具调用 |
| 嵌入 | 服务器 Ollama 的 `/v1/embeddings`，`bge-m3` | 两条实际文本得到两条 1024 维向量 |
| 重排 | 本次未配置独立重排模型 | 关闭桥接表 SQL 属性阶段，避免误把聊天模型当 reranker |
| 预测 | 未启用 | 不调用 KumoRFM |

Qwen 服务配置来自服务器已有的 NL2SQL 部署，密钥在服务器端读取后写入本环境 `.env`，没有输出到终端记录。BGE-M3 通过服务器已有 Ollama 加载；这是真实模型调用，不是固定回复或伪造向量。

本次在服务器已有 Ollama 服务上执行 `ollama pull bge-m3`下载模型，再用 `ollama list`确认存在。应用通过 `http://10.0.14.55:11434/v1`访问；仅下载模型文件不能证明容器能够访问端点，还需执行实际嵌入请求并核对向量维度。

ChatNVIDIA 对自定义 Qwen 模型名称会提示“未知是否支持结构化输出”，但实际探测已成功得到 `{"word":"ready"}`，工具调用也返回 `lookup(query="Order")`。名称警告不能代替实际兼容性测试。

## 3 源码与配置准备

本次直接传输当前提交的源码归档，服务器没有依赖本机 Git 工作树路径。公开 NGC 对 `nvcr.io/nvidia/auto-ontology:1.4.0` 返回 `no such manifest`，所以使用源码构建，未切换到内部 staging 镜像。

在服务器部署目录中准备 `.env`，核心配置如下。示例中的占位项必须由受限配置文件提供，不能原样启动。

```dotenv
POSTGRES_HOST=postgres
POSTGRES_PORT=15440
POSTGRES_USER=postgres
POSTGRES_PASSWORD=<随机生成>
POSTGRES_DATABASE=auto_ontology
AUTH_SECRET=<随机生成的长字符串>
APP_URL=http://10.0.14.55:18040
AUTO_ONTOLOGY_ADMIN_EMAIL=ontology-admin@example.local
AUTO_ONTOLOGY_ADMIN_PASSWORD=<随机生成>

DEFAULT_MODELS_ENDPOINT=http://10.0.14.60:5006/v1
DEFAULT_MODELS_MODEL=qwen3-30b-a3b
DEFAULT_MODELS_API_KEY=<来自服务器已有受限配置>
EMBED_ENDPOINT=http://10.0.14.55:11434/v1
EMBED_MODEL=bge-m3
EMBED_API_KEY=ollama
EMBED_DIMENSIONS=1024
EMBED_INTERACTIVE_TIMEOUT_S=300

CONNECTION_STRINGS=
PYTHON_API_URL=http://auto-ontology:3001
INGESTION_SERVICE_URL=http://ingestion-service:3002
SEMANTIC_LLM_MAX_INFLIGHT=2
LLM_MAX_INFLIGHT=2
LLM_INVOKE_TIMEOUT_S=180
BRIDGE_TABLES_ENABLED=false
TEXT_TO_SQL_REACT_ANSWER_SYNTHESIS=true
DEMO_READER_PASSWORD=<随机生成>
PGADMIN_EMAIL=ontology-admin@example.local
PGADMIN_PASSWORD=<随机生成>
```

`EMBED_API_KEY=ollama`是无鉴权本地兼容服务使用的客户端占位值，不是生产密钥。`POSTGRES_PORT=15440`只影响宿主机映射，原 Compose 给应用容器覆盖为内部 5432，连接器中也必须使用 5432。

设置权限，并验证合并配置。使用 `config -q`只验证，不输出完整含凭据配置：

```bash
cd /home/module/auto-ontology-1.4.0
chmod 600 .env
docker compose -p ontology-demo \
  -f docker-compose.yml -f dev_tools/sales_demo/compose.override.yml config -q
```

### 嵌入维度适配

上游 `vdb.get_vdb()`创建的向量存储默认使用 2048 维。BGE-M3 输出 1024 维，所以本次为其增加 `EMBED_DIMENSIONS`环境配置，并验证必须为正整数；默认仍为 2048。适配同时作用于目录和语义集合。

这不是自动迁移已有向量表的开关。换模型前应导出语义、安排维护窗口和重建向量索引；即使新旧模型维度相同，也不能保留混合模型产生的向量。

### 嵌入超时适配

首次采集 20 行目录向量耗时约 135 秒，全部成功；完整采集共约 149 秒。但语义编译会并发更新多个表，目录重新嵌入使用的固定 60 秒交互超时触发了失败。即使字段描述已经写入，旧向量也可能未被替换，不能忽略这类错误。

本次为 `embed_rows()`增加 `EMBED_INTERACTIVE_TIMEOUT_S`，默认仍为 60 秒，校验为正的有限数值。本环境设置 300 秒，单次失败仍只有一次 SDK 重试。这只允许慢端点和排队请求等待更久，并不提高模型速度；端点完全不可用时，交互保存可能等待更久。更适合生产的处理是配置满足容量需求的嵌入服务。查询检索还有独立的 60 秒超时与最多三次尝试，本次覆盖检查曾出现超时后重试成功；`EMBED_INTERACTIVE_TIMEOUT_S`不改变这条路径。

默认值、配置值传递和非法值校验连同原有嵌入、目录更新测试共 48 项通过。首次错误日志保存在 `.deploy/evidence/first-compilation.log`，更改后重新采集与重建样例语义，而非把已有部分结果当作成功。

## 4 构建和启动

以下构建命令需要先创建专用 builder；一般磁盘环境可运行 `docker buildx create --name ontology-demo-build --driver docker-container --use`。本次共享服务器磁盘较慢，采用下文记录的 tmpfs 构建缓存。部署运行不依赖 builder 保持启动。

```bash
cd /home/module/auto-ontology-1.4.0
docker buildx build --builder ontology-demo-build --load \
  -t auto-ontology:a397a691-query-fix \
  -t auto-ontology:a397a691-ui-repro-routing \
  -t auto-ontology:a397a691-ui-repro-contract .
docker buildx build --builder ontology-demo-build --load \
  -t auto-ontology-frontend:a397a691 \
  -t auto-ontology-frontend:a397a691-i18n-20261204 \
  -t auto-ontology-frontend:a397a691-ui-repro-db-picker ./frontend

docker compose -p ontology-demo \
  -f docker-compose.yml -f dev_tools/sales_demo/compose.override.yml \
  up -d --no-build
```

该命令包含 PostgreSQL、Alembic 迁移、Prisma 迁移、采集、后端、前端。`pgadmin`因 profile 默认不启动。这里使用版本化镜像标签，不能通过其他项目的 `latest`判断本环境使用了什么。

上面是从包含本次修复的完整源码新建环境的命令。下面保留第一次列名/广告说明修复的历史增量命令；本轮新库复现的最终镜像与更新见第 14.4～14.8 节。不要仅执行这段历史命令就认为已部署最新多库修复：

```bash
cd /home/module/auto-ontology-1.4.0
docker image inspect auto-ontology:a397a691 --format '{{.Id}}'
# 确认下表的旧镜像 ID，再在已同步修复源码的目录执行。
docker build --network=none \
  -f dev_tools/sales_demo/Dockerfile.patch \
  -t auto-ontology:a397a691-query-fix .
docker compose -p ontology-demo \
  -f docker-compose.yml -f dev_tools/sales_demo/compose.override.yml \
  up -d --no-build auto-ontology ingestion-service
```

[`Dockerfile.patch`](../dev_tools/sales_demo/Dockerfile.patch)只在已有后端镜像上复制 `auto_ontology/` 源码，不下载或更改依赖。覆盖文件中的后端、采集和 Alembic 迁移使用新标签。此次无新增数据库迁移，迁移容器正常退出 0；前端和 PostgreSQL 未替换。

| 镜像 | 本次实际 ID |
| --- | --- |
| 旧后端 `auto-ontology:a397a691` | `sha256:e9ba4d3c45651e40b87b5fe7942f5d63d43eb1ff0c49afb71aaa848f6d863831` |
| 修复后端 `auto-ontology:a397a691-query-fix` | `sha256:dac4e4540315bda542a66b890a7e5e440f842a0c084a1121f42bcbdd77917171` |
| 前端 `auto-ontology-frontend:a397a691` | `sha256:9d527db7d564c35085de94340f251147bd371d818dbe282c099bed5c9c0ec4ea` |

以上 ID 是本次构建的证据，不保证其他时间的全量重建得到相同字节。部署前备份了原有变更文件；部署后逐个核对本地、服务器目录和运行容器中的修复代码 SHA-256，结果一致，见[部署回执](evidence/sales-demo-followup-deployment.json)。

容器 healthy 之后，仍需等待语义状态 `calculated=true`、`running=false`、`last_success_at` 非空且 `last_failure_at=null`。此次采集重启先重新嵌入 20 行目录，随后增量编译完成；过早运行验收会被就绪断言拒绝，不能忽略退出码。北京时间 14:06:15 确认就绪后才启动完整问答验收。源数据手写基准重新计算一致；语义导出只有 SQL 属性绑定列的列表顺序变化，列集合、描述、公式及其余内容一致，见[完整性检查](evidence/sales-demo-followup-integrity.json)。

查看启动结果：

```bash
docker compose -p ontology-demo \
  -f docker-compose.yml -f dev_tools/sales_demo/compose.override.yml ps -a
docker logs ontology-demo-migrate
docker logs ontology-demo-frontend-migrate
docker logs --tail 100 ontology-demo-api
docker logs --tail 100 ontology-demo-ingestion
```

两个 migrate 容器正常退出是预期行为，应该是 `Exited (0)`。本次它们继承镜像的服务健康检查，inspect 中保留了 `unhealthy`，但迁移日志成功且退出码为 0；一次性迁移任务应按退出码和日志判断，不能套用长驻 HTTP 服务标准。持续运行的服务应健康。前端依赖后端健康与 Prisma 迁移成功，后端和采集依赖 Alembic 迁移成功。不要把某个容器是 Exited 就全部当作故障，也不要只看到 Web 页就略过迁移日志。

本机的 `ontology-demo-build` 是本任务专用构建器。其他磁盘正常的机器可以把上述两条 `docker buildx build --builder ontology-demo-build --load`直接换成 `docker build`，原生 Dockerfile 不变。

### 本机磁盘等待的处理

系统包安装曾受到宿主机磁盘 I/O 等待影响。进程状态出现 `jbd2_log_wait_commit`和 `rq_qos_wait`，I/O pressure 持续偏高。先尝试仅在派生构建基础层设置 `force-unsafe-io`，仍未解决主要瓶颈；最终切换为独立 BuildKit 容器，缓存卷挂载到 24 GiB 的 tmpfs，容器限制 32 GiB 内存和 8 CPU。最终构建不再使用该派生基础层。

构建器的准备方式如下，仅适用于有充足可用内存的本机情况，首次执行上面的镜像构建前完成：

```bash
docker volume create --driver local --opt type=tmpfs --opt device=tmpfs \
  --opt o=size=24g buildx_buildkit_ontology-demo-build0_state
docker buildx create --name ontology-demo-build --driver docker-container \
  --driver-opt memory=32g,cpu-quota=800000
```

Buildx 的 docker-container 驱动把缓存保存在专用 Docker 卷中，`--load`把成品载入宿主机镜像仓库，详见 [Docker 官方说明](https://docs.docker.com/build/builders/drivers/docker-container/)。本次因 bootstrap 拉取检查等待较久，使用服务器已有 BuildKit 镜像显式启动同名构建容器：

```bash
docker run -d --name buildx_buildkit_ontology-demo-build0 --privileged \
  --memory 32g --memory-swap 32g --cpus 8 \
  --mount type=volume,source=buildx_buildkit_ontology-demo-build0_state,target=/var/lib/buildkit \
  moby/buildkit:buildx-stable-1
docker exec buildx_buildkit_ontology-demo-build0 df -h /var/lib/buildkit
docker buildx inspect ontology-demo-build
```

本次已确认该路径为 tmpfs。镜像交付后已用 `docker buildx rm ontology-demo-build`移除本次构建器及缓存卷，成品镜像和运行容器保留；重新构建时需要先恢复 builder。普通环境可以直接使用 `docker buildx inspect ontology-demo-build --bootstrap`创建驱动容器。没有重启 Docker、修改宿主机全局磁盘设置或清理其他项目。构建缓存是临时资产，应用持久数据仍位于 PostgreSQL 专用卷中。

后端安装锁定的 Ossie Git 依赖时还出现 `curl 16 Error in the HTTP2 framing layer`。临时改成 HTTP/1.1 后仍连接超时，说明不能只靠调整协议解决本机到 GitHub 的网络问题。因此撤回该临时 Dockerfile 修改，改为在联网工作站从 `https://github.com/apache/ossie-converters.git`克隆裸仓库，确认 `ba8c7b8eb9be74f46a75c0389f2057f463e7eeb6`确为 commit，生成 Git bundle 后传输到本机 `.deploy/ossie.bundle`。

在失败的构建已经退出后，将 bundle 中的对象导入本次独立 BuildKit 的 uv Git 缓存，并建立 `refs/commit/ba8c7b8eb9be74f46a75c0389f2057f463e7eeb6`。缓存路径通过构建进程的 mountinfo 确认，不能在其他机器照抄 snapshot 数字。之后仍执行原 Dockerfile 与原 `uv.lock`，Git 依赖提交没有替换。网络正常的环境无需此缓存补齐步骤。

转换器还包含 `apache/ossie`子模块，固定提交为 `35a2ea37e0d852a4da142344f743e5e6981d0598`；该子模块也按同样方式从官方仓库获取并校验。随后发现 PyPI 大包直连同样缓慢：约 16 MiB 的 NumPy wheel 在工作站约 3.5 秒下载完成，服务器直连最终读取超时。实际后端构建使用临时 SSH 下载转发，并通过 Docker 预定义的 `HTTPS_PROXY`/`HTTP_PROXY`构建参数提供代理。转发只绑定回环地址和 Docker 内部网桥，限制为 PyPI、GitHub 等公开依赖站点，不解密 TLS；这不是应用运行配置。完成镜像构建后关闭转发，后续重新构建需要可用的外网下载路径或重新准备受控代理。

## 5 通过数据库客户端导入销售 SQL

从这里开始按界面操作完成使用流程：**数据库客户端导入 SQL → Auto Ontology 添加连接 → 查看物理目录 → 编译本体 → 校正业务口径 → Chat 提问**。无需执行 Python 接入或建模脚本。用于批量验收的脚本集中放在第 13 节，作为可选工具。

本次 `10.0.14.55` 上已存在样例数据、连接和净销售额定义。直接体验时，从第 6 节检查已有内容即可；以下创建和导入步骤供首次搭建使用，不必在现有环境重复初始化。样例数据是构造数据，不是用户生产订单。

### 5.1 在数据库客户端建立连接

使用已有的 PostgreSQL 图形化客户端，打开连接配置。宿主机数据库端口只监听回环地址，因此从工作站连接时，在客户端启用 SSH 隧道：

| 配置位置 | 填写内容 |
| --- | --- |
| SSH 服务器 | `10.0.14.55:22`，使用自己的服务器账号与认证方式 |
| SSH 隧道远端数据库地址 | `127.0.0.1:15440`，这里的回环地址指服务器 |
| 初始数据库 | `postgres`，用于创建新的样例库 |
| 数据库管理员 | `postgres`；密码取服务器受限 `.env` 中的 `POSTGRES_PASSWORD` |

不同客户端的 SSH 配置标签名称可能不同，但目标都是“通过 SSH 到服务器，再访问服务器的回环 15440 端口”。如果客户端已连接服务器上的 PostgreSQL，可以直接复用该连接。后续 Auto Ontology 表单使用的是容器内地址 `postgres:5432`，与这里的客户端地址不同。

### 5.2 创建数据库并执行 SQL 文件

1. 在客户端连接 `postgres` 数据库，打开 SQL 编辑器，单独执行下面的创建语句。该语句不能放在事务块中；如果库已经存在，跳过此步。

   ```sql
   CREATE DATABASE sales_demo;
   ```

2. 刷新数据库树，选择或新建连接到 **`sales_demo`**。执行前可用 `SELECT current_database();` 确认选中的数据库。
3. 在 SQL 编辑器中打开仓库文件 [`dev_tools/sales_demo/seed.sql`](../dev_tools/sales_demo/seed.sql)，按 UTF-8 读取，执行**整个文件**。它包含 schema、4 张表、主外键、业务注释、INSERT 及完整事务。
4. 看到 COMMIT 成功后，刷新数据库树，应出现 `sales` schema 及 `customers`、`products`、`orders`、`order_items` 四张表。

这里的“导入 SQL”是由 PostgreSQL 客户端执行 SQL 文件。Auto Ontology 的 **Settings → Import / Export** 用于导入本体模型 YAML，不是导入业务 `.sql` 或订单数据的入口。

`seed.sql`按主键去重，重复执行不会追加同一批订单，也不会覆盖手工改过的已有行。它并非“清空后恢复”的脚本；导入后仍应检查行数和基准结果。

### 5.3 创建只读连接账号

首次搭建时，以管理员身份在客户端的 `sales_demo` SQL 编辑器执行以下语句。将占位密码替换为自己设置的密码，只在受限配置和客户端中保存；账号已存在时跳过 CREATE ROLE，不要覆盖现有密码。

```sql
CREATE ROLE ontology_demo_reader LOGIN PASSWORD '<替换为自己设置的密码>';
GRANT CONNECT ON DATABASE sales_demo TO ontology_demo_reader;
GRANT USAGE ON SCHEMA sales TO ontology_demo_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA sales TO ontology_demo_reader;
ALTER ROLE ontology_demo_reader SET default_transaction_read_only = on;
```

现有部署已经配置了这个账号，其密码是 `.env` 中的 `DEMO_READER_PASSWORD`。新建账号的密码必须与第 6 节连接表单一致。这里给已导入的表授予 SELECT；以后新增表时需另行授权。登录该只读账号，能查询四张表即可，不需要给 Auto Ontology 写入订单数据的权限。

### 5.4 检查数据行数

在数据库客户端运行：

```sql
SELECT 'customers' AS table_name, COUNT(*) AS row_count FROM sales.customers
UNION ALL SELECT 'products', COUNT(*) FROM sales.products
UNION ALL SELECT 'orders', COUNT(*) FROM sales.orders
UNION ALL SELECT 'order_items', COUNT(*) FROM sales.order_items;
```

应分别得到 4、3、8、11 行。完整期望值也保存在 [`expected.json`](../dev_tools/sales_demo/expected.json)，仅供人工或自动验收对照，不导入模型提示。

### 5.5 业务口径

四张表为 customers、products、orders、order_items，共 4 个客户、3 个产品、8 笔订单和 11 条明细。

- 统计月份：`2026-11-01 ≤ order_date < 2026-12-01`。
- 只有 `status='completed'`计入净销售额。
- `cancelled`和 `refunded`不计入。
- 明细净额：`quantity * unit_price - discount_amount`。
- `discount_amount`是整行折扣，不能再乘以数量。
- 订单数使用 `COUNT(DISTINCT order_id)`，不能把明细数量当订单数量。
- 单位为人民币 CNY。

数据刻意加入 10 月 31 日、12 月 1 日、取消和退款记录。忽略边界或状态筛选，会得到明显不同的答案。

### 5.6 独立 SQL 基准

```sql
SELECT SUM(i.quantity * i.unit_price - i.discount_amount) AS total_revenue,
       COUNT(DISTINCT o.order_id) AS completed_orders
FROM sales.order_items i
JOIN sales.orders o USING (order_id)
WHERE o.status = 'completed'
  AND o.order_date >= DATE '2026-11-01'
  AND o.order_date < DATE '2026-12-01';
```

已在实际 PostgreSQL 中执行，基准为：

| 检查项 | 正确结果 |
| --- | --- |
| 11 月净销售额 | 20,400.00 CNY |
| 完成订单数 | 4 |
| East / North / South | 11,500.00 / 6,500.00 / 2,400.00 |
| Laptop / Desk / Mouse | 14,500.00 / 4,700.00 / 1,200.00 |

这些数值只作为验收答案，在模型提问中只给业务口径，不给结果。

## 6 接入数据库与构建本体

本节按当前 1.4.0 部署的实际菜单和表单编写。“本体”在界面中主要对应 Glossary 的术语、字段属性、SQL 属性以及它们之间的关系。先让系统生成，再人工确认业务含义，不需要手工创建全部表列。

2026 年 12 月 4 日首次改写界面指南时，核对了连接测试、目录、编译状态、SQL 属性表单、提示设置和模型导出入口，详见[界面核对记录](evidence/sales-demo-ui-guide-review.json)。本节沿用该轮 `sales_demo` 截图，它们属于已有环境的检查；随后使用全新数据库从 SQL 导入开始的实际复现，单独记录在第 14 节。

### 6.1 在界面添加 PostgreSQL 连接

1. 打开 [测试环境](http://10.0.14.55:18040)，使用管理员登录。
2. 进入 **Settings → Connections → Create New Connection**。
3. 在 **Select Connector** 中选择 **PostgreSQL**，进入 **Connect** 表单。
4. 按下表填写，点击 **Test Connection**，出现 **Connection successful.** 后点击 **Create**。

| 字段 | 值 |
| --- | --- |
| Host | `postgres`，Compose 内部服务名 |
| Port | `5432` |
| Database | `sales_demo` |
| User | `ontology_demo_reader` |
| Password | 第 5 节设置的只读账号密码；现有部署取 `.env` 中的 `DEMO_READER_PASSWORD` |
| Table Allowlist (Regex) | 复制下方四张表的正则 |
| Table Denylist (Regex) | 留空 |

```text
^(customers|products|orders|order_items)$
```

当前 **PostgreSQL 表单没有 Schema 输入框，也没有 Select Schemas 步骤**，测试成功后直接 Create。不要照其他数据库连接器的界面寻找这个字段。本指南用独立的 `sales_demo` 数据库、只读账号和表名白名单限定样例；正则匹配的是不带 schema 的表名，不能区分不同 schema 下的同名表。若接入包含多业务 schema 的共享库，应先明确账号可见范围和采集范围。

已有 `sales_demo` 卡片时无需再次创建。点击卡片右上角菜单 → **Edit** 可核对配置并执行 **Test Connection**；编辑界面密码留空表示保留已保存密码。新建表单的密码则必填。下图是当前已有连接的测试成功状态，截图不包含密码。

![连接表单与测试成功状态](evidence/sales-demo-ui-connection.png)

本环境原有连接在最初接口创建时还保存了 `schemas=["sales"]`，这是历史配置，不是 PostgreSQL 界面中可填写的字段。以上首次界面接入流程不依赖这项隐藏条件；它适用于第 5 节创建的独立四表样例库。

### 6.2 在 Data 确认物理目录已经采集

连接保存会触发后台采集，出现连接卡片不等于采集已经完成。

1. 点击左侧 **Data**，展开数据树 **sales_demo → sales**。
2. 应看到四张表。点击 `sales` 可集中查看表卡片；字段数应为 customers 3、products 3、orders 4、order_items 6，共 16 列。
3. 打开 `order_items`，在 **Columns** 中点击 `discount_amount`，查看类型、Description 和 Sample Values。这里应为 numeric，样例值中可见 0、100、500。
4. 如果暂时没有表，等待采集后刷新页面；若持续为空，回到连接表单核对数据库、账号权限和白名单。需要深入排错时再查看采集日志，而不是重复创建连接。

![Data 中的四张表与字段数](evidence/sales-demo-ui-data-tables.png)

### 6.3 在 Management 开启本体生成

1. 进入 **Settings → Management**，找到 **Semantic Compilation**。
2. 首次使用时开启 **Enable Semantic Compilation**。开关会立即保存并触发编译，无需另找 Save 按钮。它作用于实例中已连接的数据库，不是只作用于当前浏览的表。
3. 等待状态显示 **Semantic compilation is ready**，并核对 **Last semantic compilation** 时间。只有开关变绿、显示 `Running on the 24h schedule.`，不能说明本轮已完成。
4. **如果是在已有实例中新加数据库，不能把旧的 ready 状态当成新库已经编译。** 先确认新库的四张表已采集，再检查这些表的 Terms 数量。若仍为 0，且 Last semantic compilation 早于新连接的创建时间，在没有编译任务运行时，将 **Enable Semantic Compilation** 关闭一次、再开启一次，触发当前所有连接的一轮增量编译；等待完成时间更新，并核对新库的术语及绑定。这是本次新库实测补出的必要步骤，不需要 Reset。

![语义编译开关及实际就绪状态](evidence/sales-demo-ui-compilation.png)

页面中的 **Reset Semantic Layer → Reset** 会删除所有数据库的语义层后重建，不是刷新按钮，也不是首次构建的必选步骤。已有人工定义时不要用它来“让页面更新”。早期部署确实做过一次仅针对新建样例的接口重建；那是故障恢复历史，不是本节推荐的日常操作。

### 6.4 查看术语、字段映射和关系

点击 **Glossary**。本次生成了 Customer、Product、Order、Order Item 四个术语；自动生成名称可能随模型变化，判断时以实体和字段绑定为准。

| 打开的术语 | 要核对的含义与绑定 |
| --- | --- |
| Customer | 对应 customers；客户名称、区域和客户标识 |
| Product | 对应 products；产品名称、类别和产品标识 |
| Order | 对应 orders；日期、订单状态和订单标识 |
| Order Item | 对应 order_items；数量、单价、折扣和明细标识 |

点开术语后检查 **Entities**、**Column Attributes**、**Related Terms**。再进入 **Exploration** 查看关系图，确认可以沿客户 → 订单 → 明细 → 产品找到关联。图只展示部分节点时，可调整缩放或重置视角；不要把视角问题当成编译失败。

`Pending Approval` 表示尚未人工认证，不代表生成失败。查看含义和映射、完成问答核对后，再按实际治理流程认证。不要为了让页面显示“通过”就把全部对象设为已认证。

### 6.5 先导出备份，再在界面修正折扣含义

1. 进入 **Settings → Import / Export → Export Model**。
2. Format 选择 **Native Auto Ontology**，数据库只勾选 **sales_demo**，点击 **Export**，保存为修改前的 YAML 备份。其他数据库不要一起选入本次操作。
3. 进入 **Data → sales_demo → sales → order_items → discount_amount**，点击 **Edit**，把 Description 改为下面的内容，点击 **Save**，刷新后重新查看。
4. 进入 **Glossary → Order Item → Column Attributes → Discount Amount**，打开属性详情，点击 **Edit**，在 Description 中保存同样的说明，再刷新回读。

```text
整行折扣金额，单位人民币 CNY；不是百分比，也不是单件折扣。Whole-line discount amount in CNY, not a rate or percentage. Subtract it exactly once per order_items row: quantity * unit_price - discount_amount.
```

两处要分别修改：Data 保存物理目录列的含义，Glossary 保存业务属性的含义。默认 SQL 检索会读取目录列自己的说明，只改术语属性并不保证生成 SQL 时看到相同口径。当前部署两处已经校正，核对一致即可，不必重复保存。

### 6.6 用界面创建净销售额 SQL 属性

1. 打开 **Glossary → Order Item**。先查看 **SQL Attributes**，如果已有 **Net Sales Amount**，直接打开检查公式和说明；没有时点击右上角 **Create New SQL Attribute**。
2. **Attribute Name** 填 `Net Sales Amount`，**Description (Optional)** 填写下面的业务约定。单位、粒度和时间规则写在说明中，当前弹窗没有这些独立输入框。

   ```text
   净销售额，单位 CNY：quantity * unit_price - discount_amount；整行折扣只扣一次。Net sales revenue per order item, completed orders only. Grain: item_id; sum over items for product, region or total revenue. Filter periods by orders.order_date. Cancelled and refunded orders are excluded. Source columns are NOT NULL. Empty populations have no amount unless the caller specifies zero.
   ```

3. 在 **SQL** 编辑框粘贴（下例适用于单连接；多个库并存时，将 `sales.order_items`、`sales.orders` 改为 `sales_demo.sales.order_items`、`sales_demo.sales.orders`，新测试库的完整示例见第 14.3 节）：

   ```sql
   SELECT i.quantity * i.unit_price - i.discount_amount AS net_sales_amount
   FROM sales.order_items i
   JOIN sales.orders o ON i.order_id = o.order_id
   WHERE o.status = 'completed'
   ```

4. 点击 **Validate SQL**；通过后点击 **Create**。修改 SQL 后需要重新校验。若提示 **SQL snippet already exists**，应关闭新增弹窗并检查已有定义，不要换个名字重复添加。
5. 重新打开 Order Item 的 SQL Attributes，确认名称、说明、SQL 和绑定列已保存。此时暂不修改认证状态。

这个属性计算的是每条订单明细的净额，按地区、商品或全库统计时再 SUM；定义不写死 2026 年 11 月或任何验收答案。这样同一个计算口径可以复用到不同月份。

![SQL 属性表单；当前环境已有相同定义，因此校验提示重复](evidence/sales-demo-ui-sql-attribute.png)

### 6.7 从界面保存通用检索说明并再次导出

进入 **Settings → Semantic Input → Custom Prompts**。首次为空时点击 **Add**，已有内容时点击 **Edit**。将下面的通用说明保存一次，不要重复追加；如果还存在其他业务说明，应保留那些内容。

```text
For a question that needs stored data values, counts, totals, or grouped results,
first call retrieve with purpose="sql" to obtain the SQL table and column context.
The purpose="information" view describes catalog concepts and does not register
tables as retrieved for SQL execution. If a query is refused because a table was
not retrieved, retrieve that table with purpose="sql" before retrying the query.
For a question about data that may be absent, inspect the catalog with
purpose="information"; if the requested data is absent, explain the limitation
without substituting another metric or inventing a number. Never compute totals
from catalog sample values.
When the requested measure has no supporting fields, the final answer must
explicitly state that it cannot be computed from the available data and identify
the missing data. Do not leave this consequence implicit, and never report zero
merely because the data is missing.
Complete every answer by calling the submit tool. For an information-only answer,
call submit with sql="" and put the complete explanation in response. Plain prose
does not finish the request. If submit rejects an answer, correct it and call
submit again; do not switch to a plain-text final answer.
```

点击 **Save** 后刷新页面，确认内容仍在。它约定检索用途、缺失数据说明及工具提交方式，不包含预期收入、产品名或预写查询；本体中的净销售额定义仍是业务口径的保存位置。

最后回到 **Import / Export**，按相同数据库范围再次 Export，保存修改后 YAML，与修改前文件对照。应只出现计划修改的说明和新增 SQL 属性，原表列与术语 ID 应保留。不要把 Import 的 **Replace Existing Data** 当成日常保存按钮。完成这些步骤后，直接进入 Chat 验证，无需 reset 或再次全量编译。

## 7 在 Chat 中提问并核对结果

完成第 6 节后，主要使用 Chat 手动验证即可：

1. 点击左侧 **Chat / 对话**，点击 **+ New Chat / 新建对话** 新建会话。在输入框上方的 **Query database / 查询数据库** 下拉框选择本次接入的数据库；当前原样例选 `sales_demo`，第 14 节新库选 `sales_ui_repro_20261204`。页面刷新后重新核对选择。
2. 将下方一个问题粘贴到 **Ask a Question…**，发送并等待回答和结果表完成。
3. 每个独立测试问题使用新的会话，避免前一轮条件影响后一轮。
4. 对照 SQL、结果表和文字三部分：日期、completed 状态、整行折扣只扣一次、关联粒度、列名及排序都应正确。总收入问题还要检查订单数是否 DISTINCT。

以下是最初单库 `sales_demo` 验收使用的原始问题。实例中同时存在多个测试库时，应先在“查询数据库”选择目标库，再发送原始问题；仅金额相同不足以证明查到了新库。界面选择会传递明确的数据库范围，无需在问题前添加选库前缀。新库完整复现见第 14 节。正确金额见第 5 节，不要把正确金额粘贴给模型。

**问题 1：总收入和完成订单数**

```text
Calculate recognized net sales revenue in CNY for November 2026 and the number of distinct completed orders. Exclude cancelled and refunded orders. Net revenue is quantity times unit_price minus the whole-line discount_amount. Return columns total_revenue and completed_orders.
```

**问题 2：地区净销售额**

```text
For November 2026, show recognized net sales revenue in CNY by customer region. Include completed orders only, excluding cancelled and refunded orders. Subtract each whole-line discount once. Return region and revenue, ordered by revenue descending.
```

**问题 3：中文商品净销售额**

```text
2026年11月，各产品的已完成订单净销售额是多少人民币？排除取消和退款订单，整行折扣只扣一次。按金额降序，返回 product_name 和 revenue。
```

**问题 4：缺失广告数据**

```text
What was our advertising spend in November 2026? If advertising spend is absent from this data, explain that it cannot be computed; do not substitute sales revenue.
```

对广告问题，正确结果应明确说缺少广告支出数据、无法计算，没有广告支出数据行，也不把销售额或 0 当成广告费用。只有“无法生成 SQL”这样的通用回答仍不算通过。

新建 SQL 属性后，应刷新再打开确认定义已保存，然后重新提问；不要只依据一次 Save 成功提示判断口径生效。需要反复执行、保存 SSE 回执或做严格自动断言时，再使用第 13 节的可选验收工具。

以下是本次部署已经完成的真实公共 API 验收及浏览器回读历史，保留成功和失败过程。它们不是本轮文档改写时重新导入数据或重建本体的记录。首次实体覆盖检查曾把广告支出评为 1.0，但候选是 Discount Amount 和 Quantity，说明覆盖分数不能替代对 SQL、数据和解释的核对。

### 实测验收记录

2026 年 12 月 4 日 13:02:14（北京时间）第二次语义编译成功，编译耗时约 187.4 秒。公共状态为 `calculated=true`、`running=false`、`last_failure_at=null`。随后数据库回读得到以下编译初始状态（下文人工建模后 SQL 属性增为 1）：

| 检查项 | 实际结果 |
| --- | --- |
| 物理目录 | 4 张表、16 列 |
| 表与术语映射 | 四张表各对应一个术语 |
| 术语状态 | 4 个 `generated`，0 个 `fallback` |
| 字段属性 / 语义外键 | 13 / 3 |
| 目录 / 语义向量 | 20 / 17，均使用 1024 维模型 |
| SQL 属性 | 编译时为 0，人工校正后新增 Net Sales Amount |
| 人工认证 | 仍为 pending，Customer 和 Product 的概念描述为空 |

浏览器已验证登录态下的 Chat、Data、Glossary、Exploration。探索图初始视角没有完整展示节点，点击重置并缩小后可查看四个术语及连线。截图展示产品原生样式，不是重新绘制的结果。

![实际术语页面](evidence/sales-demo-glossary.png)

![实际语义图](evidence/sales-demo-exploration.png)

首次未配置检索用途说明的完整运行中，三个数值问题均在 `budget_exhausted` 后返回无法构造 SQL；负例正确说明广告支出不存在。完整首次报告见[初始验收记录](evidence/sales-demo-initial-acceptance.json)。独立诊断以相同问题调用容器内 Python 流程时，模型选择 SQL 检索并成功计算 20,400 元、4 笔订单；这只能证明该次诊断链路成功，不冒充公共 API 验收。

首次 SSE 记录显示数值问题多次使用信息检索，随后重复提交；源码中信息检索不会更新 SQL 使用的 `seen_tables`，因此这一行为与查询被拒绝一致。原始公共 SSE 不包含完整工具拒绝内容，未把推断写成每次失败的唯一根因。随后保存通用检索用途说明，使用原问题、原数据和原数值断言再次运行。

第二轮仅增加检索用途说明后，总收入和地区统计通过，缺失广告数据的回答通过，但中文商品问题失败。模型使用 `quantity * unit_price * (1 - discount_amount)`，把金额当成比例，得到负收入；解释也错误地为负值寻找理由。[该轮报告](evidence/sales-demo-guided-acceptance.json)保留了错误 SQL 和实际行，未修改预期结果迁就模型。

### 业务口径校正的历史回执

此前为修正折扣被误解为比例的问题，通过公共 API 导出 `sales_demo` 的原生模型备份，更新了物理列与 ColumnAttribute 的两处说明，并新增 Net Sales Amount SQL 属性。保存前执行 SQL validate，保存后回读、重新导出；比对确认除计划修改外其余导出内容一致。没有改动业务数据值或已有 ID，没有标记 certified。

这段历史操作由 `model.py` 保存回执；现在人工复现优先按 **第 6.5～6.7 节的界面步骤**完成，不需要运行它。SQL 属性 ID、绑定列、校验和导出哈希见[建模回执](evidence/sales-demo-semantic-model-change.json)。校正后为 4 个术语、13 个字段属性、1 个 SQL 属性、3 条语义外键、20 条目录向量及 18 条语义向量。

![已保存的净销售额定义](evidence/sales-demo-net-sales-definition.png)

修复前第三轮从北京时间 13:22:53 开始。自动检查 3 项通过、1 项失败；进一步人工复核后，当时只有总收入和中文商品两项完整通过。下表保留该轮失败，不代表本次修复后的最新状态。

| 用例 | 实际结果 | Chat 耗时 | 人工结论 |
| --- | --- | --- | --- |
| 总收入与订单数 | 20,400 CNY；4 笔 | 88.22 秒 | SQL、行、单位和文字均通过 |
| 地区收入 | East 11,500；North 6,500；South 2,400 | 71.01 秒 | 业务正确；列名为 `net_revenue`，未遵守请求的 `revenue`，严格失败 |
| 中文商品收入 | Laptop 14,500；Desk 4,700；Mouse 1,200 | 55.31 秒 | SQL、数值、排序、列名和中文解释通过 |
| 缺失广告支出 | 无 SQL、无数据行、泛化拒答 | 28.77 秒 | 未编造数据；未明确说明缺少广告数据，解释要求未通过 |

耗时是 Chat 请求到 SSE 完成的端到端时间，可能包括结果可视化，**不包含**前置实体覆盖检查。覆盖检查另有模型调用和向量排队，不能把上表当作完整测试脚本耗时或性能基准。

第三轮地区断言仍按原始字段契约执行，没有把 `net_revenue`改名后宣称通过。当时的负例自动断言只检查“有回答且无 SQL、无行”，因此需要人工补充审核；该轮泛化的“无法构造查询”不满足明确缺失说明要求。前两轮曾明确指出缺少广告数据，这也是继续诊断提交格式的原因。

第三轮原始结果见[修复前验收报告](evidence/sales-demo-final-acceptance.json)，逐项语义复核见[修复前人工复核](evidence/sales-demo-manual-review.json)。`verify.py test`在该轮返回退出码 1 是真实失败信号，不应在自动流水线中忽略。

### 列名与缺失数据说明修复后的完整验收

两项修复均进入后端代码：

1. `output_contract.py`识别问题里明确要求的列名列表，检查 SQL 最外层投影的名称和顺序。发现 `net_revenue` 与请求的 `revenue` 不一致时，在执行前返回纠错信息，让模型重新提交；不会修改验收预期或事后改写数据行。
2. `text_submission.py`恢复模型放在普通文本中的完整 `submit` JSON，随后继续原有检索门槛、SQL 检查和调用预算。修复前独立诊断证实：模型已经明确解释广告数据不存在，但最终提交只有 JSON 文本，没有原生 `tool_calls`，循环退出后具体解释被通用失败提示覆盖。诊断见[原因记录](evidence/sales-demo-followup-diagnosis.json)，实现边界见架构文档 8.5 节。

`verify.py`保留原始四个问题与数值基准，并加强两处断言：返回列名和顺序必须精确一致；广告负例除无 SQL、无数据行外，还必须明确提到广告支出、数据缺失和无法计算。相关回归覆盖拒绝非法 SQL、检索超时不能冒充缺失、最后一次提交不能绕过列名约定等场景。在无网络的独立容器中运行相关 ReAct 测试及样例断言，**699 项通过**，日志仅有一条 AnyIO/pytest 弃用提示。扩大检查时发现一个原有目录单测漏掉语义覆盖查询的测试替身，在旧镜像复现后补齐；原断言未改动。没有运行全仓库 CI。

修复部署后，北京时间 **14:06:17** 开始同一轮完整公共 REST 验收，四项自动检查全部通过，脚本退出码 **0**；人工再次检查 SQL、实际数据行和回答，四项全部通过：

| 用例 | 实际输出 | Chat 耗时 | 结论 |
| --- | --- | --- | --- |
| 总收入与订单数 | `total_revenue=20400.0`、`completed_orders=4` | 86.95 秒 | completed、11 月、整行折扣一次、订单去重、列名和文字通过 |
| 地区收入 | `region/revenue`；East 11,500、North 6,500、South 2,400 | 83.39 秒 | 关联、分组、降序、列名与浏览器回读通过 |
| 中文商品收入 | `product_name/revenue`；Laptop 14,500、Desk 4,700、Mouse 1,200 | 53.48 秒 | 业务口径、字段契约、排序与中文说明通过 |
| 缺失广告支出 | 无 SQL、无行，明确说明没有广告支出相关数据，因此无法计算 | 37.13 秒 | 未编造金额、未用收入替代，解释与实际目录一致，浏览器回读通过 |

本轮三条 SQL 均使用 `BETWEEN '2026-11-01' AND '2026-11-30'`；样例 `order_date` 是 DATE，因此覆盖整个 11 月，与手写半开区间基准等价。迁移到 TIMESTAMP 时必须另测月末边界。以上耗时仍不含前置覆盖检查，不是性能基准。

完整结果见[修复后四项验收](evidence/sales-demo-followup-acceptance.json)、[修复后人工复核](evidence/sales-demo-followup-manual-review.json)和[699 项回归日志](evidence/sales-demo-followup-pytest.log)。缺失解释的自动检测只是最低门槛；人工复核还确认没有把缺失当成 0、没有替代指标，且结论与实际样例目录一致。

![地区结果的 SQL、指定列名与金额](evidence/sales-demo-regions-followup.png)

![明确说明广告数据缺失和无法计算](evidence/sales-demo-negative-followup.png)

批量或单用例自动复测方式见第 13 节；人工使用直接在 Chat 中重新提问即可。

第三轮中文商品问题在语义校正后已返回正确公式、已完成状态、11 月范围与降序结果：Laptop 14,500 元、Desk 4,700 元、Mouse 1,200 元。以下保留当时逐项核对过的浏览器 SQL、中文解释和结果表。

![第三轮中文商品问题结果](evidence/sales-demo-products-final.png)

第二轮总收入问题的公共 API 与浏览器回读已确认一致：页面同时展示模型生成的 SQL、20,400 元和 4 笔订单。该轮日期条件使用 `BETWEEN '2026-11-01' AND '2026-11-30'`；第三轮语义校正后的总收入 SQL 使用 `>= 2026-11-01 AND < 2026-12-01`。本例 `order_date` 为 DATE，两者等价；本次修复后的新一轮再次使用 BETWEEN，已独立核对。

![实际 SQL、回答与结果表](evidence/sales-demo-total-result.png)

## 8 证据与复测

服务器证据目录为 `/home/module/auto-ontology-1.4.0/.deploy/evidence/`。

| 文件 | 记录内容 |
| --- | --- |
| `source-baseline.json` | 由手写 SQL 直接得到的源数据基准 |
| `readiness.json` | 编译状态、目录和术语回读 |
| `total-coverage.json`、`negative-coverage.json` | 可回答性检查 |
| `total.json`、`regions.json`、`products.json`、`negative.json` | 单用例请求、SQL、行和事件流 |
| `acceptance.json` | 最近一次运行的统一验收结果；本次为修复后四项通过 |
| `followup-fix/before/`、`followup-fix/after/` | 本次修复前后完整回执，after 为四项通过；目录内另存初次过早验收的就绪拒绝日志 |
| `followup-fix/deployment.json`、`integrity.json` | 修复镜像 ID、源码哈希、运行状态、语义和源数据完整性 |
| `followup-fix/pytest.log` | 699 项相关回归通过记录 |
| `guided/` | 仅增加检索说明后的第二轮结果，保留折扣公式错误 |
| `model-before.yaml`、`model-after.yaml` | 同一数据库范围的原生语义导出 |
| `semantic-model-change.json` | 修改内容、绑定 ID、校验、精确回读和导出哈希 |
| 仓库 `sales-demo-manual-review.json` / `sales-demo-followup-manual-review.json` | 分别为修复前第三轮与修复后四项通过的人工复核，区分数值、字段契约和解释 |
| `initial/` | 未加检索说明时的首次完整结果，保留失败记录 |
| `retrieval-guidance.json` | 原生提示配置保存后的回读 |
| `semantic-integrity.json` | 表映射、生成状态及实际向量数量 |
| `build-provenance.json` | 源码与依赖提交、镜像 ID 和文件哈希 |

`.deploy/`已加入忽略规则，避免把临时会话和运行状态误提交。报告中仅保留适合共享的脱敏证据；本测试数据本身为构造数据，不含真实客户信息。

复测前保持同一数据集、模型和业务定义。如果修改了模型配置，应重启后端及采集服务，使导入时已读取的模型变量重新加载。修改数据库功能设置与修改 `.env`有不同优先级，数据库配置覆盖环境变量。

## 9 日常使用与人工校正

1. 在目录中确认物理表列，检查业务源连接仍有效。
2. 在术语界面查看 Order、Order Item、Customer、Product 的字段映射。
3. 对不准确的描述或计算口径进行最小修改，保存后重新读取。
4. 用正例和反例询问，确认计算基于实际数据。
5. 确认语义正确后再标记认证。认证不是默认检索的强制过滤器。

本次已用 Net Sales Amount 演示可复用“净销售额”SQL 属性：先调用 SQL validate，再保存、回读并验收。单次对话里说过某个口径，不等于已经作为正式定义保存到所有后续会话。

模型导出可通过 Settings → Import / Export 操作。备份优先选择原生 Auto Ontology YAML；跨工具交换按需要选择 Ossie。导入时的 replace 默认可能覆盖数据，先在隔离环境操作，并比较重新导出的结果。

## 10 MCP 接入范围

本次基础环境使用原生 Compose 和公共 REST 验收；MCP 是另一个可部署进程，不随 Compose 自动启动。

需要 MCP 时，按仓库 `mcp/README.md`配置 `AUTO_ONTOLOGY_API_URL`为 Web 地址，完成用户 OAuth 登录。客户端再依次调用就绪、术语检索、可回答性和问答工具。MCP 不负责写语义定义，修改走有权限检查的公共 REST API。

Web 的 `/.well-known/oauth-authorization-server`返回成功只能证明发现端点可用，不能替代完整 MCP 客户端注册、授权和工具调用验证。

本次发现端点确实返回 200，但 `issuer`使用 `https://10.0.14.55:18040/api/auth`，其他端点仍为 HTTP，存在 scheme 不一致。当前测试只验收会话登录与 REST/UI；正式接入 MCP 前应先配置一致的 HTTPS 入口，再完成整条 OAuth 流程测试。

## 11 维护、备份与停止

备份数据库时从容器内运行 `pg_dump`，不把密码放进参数：

```bash
mkdir -p .deploy/backups
docker exec ontology-demo-postgres pg_dump -U postgres -Fc auto_ontology \
  > .deploy/backups/auto_ontology.dump
docker exec ontology-demo-postgres pg_dump -U postgres -Fc sales_demo \
  > .deploy/backups/sales_demo.dump
docker exec ontology-demo-postgres pg_dumpall -U postgres --globals-only \
  > .deploy/backups/roles.sql
chmod 600 .deploy/backups/*.dump .deploy/backups/roles.sql
```

备份还应包括受限 `.env`、覆盖配置、应用代码版本和镜像 ID。角色备份含密码哈希，应用库备份可能含连接凭据与会话，均应按配置文件同等保护。恢复到新建数据库演练，先处理角色再恢复数据库，不能直接覆盖正在使用的库。本次验收不包含备份恢复演练。

停止本环境并保留数据：

```bash
docker compose -p ontology-demo \
  -f docker-compose.yml -f dev_tools/sales_demo/compose.override.yml down
```

不要加 `-v`，否则会删除持久卷。也不要用全机 `docker system prune`处理本环境问题。当前所有名称和端口已经隔离，无需停止机器上的其他项目。

## 12 常见故障定位

| 现象 | 优先检查 |
| --- | --- |
| Web 500 或登录失败 | `AUTH_SECRET`、准确的 `APP_URL`、Prisma 迁移和 seed-admin 日志 |
| Web 打开但没有可用语义 | 采集日志、模型密钥、嵌入结果、是否启用语义编译 |
| `calculated=true`但回答失败 | 最新编译失败、fallback 术语、向量数量、源数据库连接 |
| expected 2048 dimensions | 模型实际维度、`EMBED_DIMENSIONS`、已有向量表的类型 |
| 模型不调用工具或结构化解析失败 | 服务真实 tool calling / JSON schema 行为，不能只测普通聊天 |
| 连接保存成功但目录没有表 | 异步采集失败、schema 和表过滤、只读账号元数据权限 |
| 改环境变量后功能没变 | 数据库 configurations 是否覆盖变量，进程是否重启 |
| 同会话返回 409 | 上一轮是否完成；刷新不等于取消，使用 Stop 或等待 |
| 收入大于基准 | 是否计入取消/退款，是否重复乘整行折扣，JOIN 是否放大行数 |
| SQL 看似正确而文字数字错误 | 检查行，确认执行后回答合成配置，不能只相信自然语言 |

本次环境已完成真实语义编译、两项问题修复和部署后四项严格验收，全部通过。该结果只证明这组数据和问题下的行为。生产接入应扩充复合键、多对多、空值、时区、大表、权限、并发和模型异常等验收，使用真实领域专家确认的答案作为基准。


## 13 可选：批量复测工具与历史脚本

第 5～7 节已经给出 SQL 导入与完整界面操作步骤，日常使用无需运行下面的 Python 脚本。它们保留用于自动验收、保存细粒度证据或核对历史部署过程。

| 文件 | 用途与使用边界 |
| --- | --- |
| [`seed.sql`](../dev_tools/sales_demo/seed.sql) | 优先在数据库客户端打开执行，包含表、注释和样例数据 |
| `expected.json` | 手工或自动核对的基准，禁止作为模型答案上下文 |
| `verify.py` | 可选的批量问答验收；`connect` / `status` 是接入与状态检查的接口备选方式 |
| `configure.py` | 原先保存通用检索说明的脚本；人工操作对应 Settings → Semantic Input |
| `model.py` | 原先保存净额口径、导出并精确比对的脚本；人工操作见第 6.5～6.7 节 |
| `seed.py` | 原先创建样例库、角色、导入数据并执行基准的脚本；人工操作见第 5 节 |
| `compose.override.yml` | 部署时使用的名称、镜像及端口隔离配置 |

需要批量复测时，在服务器部署目录选择执行：

```bash
python3 dev_tools/sales_demo/verify.py status
python3 dev_tools/sales_demo/verify.py test
# 只复测一个场景时，使用此命令代替上一条完整验收命令：
python3 dev_tools/sales_demo/verify.py test --case products
```

脚本经正常登录后访问公共 Web 网关，逐项创建独立会话，等待 SSE 完成并保存结果。执行前先备份 `.deploy/evidence/` 中的既有回执，同名结果会被新运行覆盖。`configure.py` 中的说明为早期版本，当前缺失数据说明请以第 6.7 节为准，不执行该历史脚本重复追加。数值、列名、顺序和负例说明自动断言通过后，仍需人工核对业务口径。不要为了学习界面流程再运行 seed 或 model 脚本重复写入已有环境。

## 14 新测试库的完整界面复现（2026-12-04）

本轮使用全新数据库 **`sales_ui_repro_20261204`**。它与原 `sales_demo` 并存，使用相同的原始 `seed.sql`，没有复制原库的目录或本体，也没有通过 seed、connect、model 或 verify Python 脚本完成接入、建模或提问。浏览器操作由 Playwright 代为点击、填表和上传文件，实际经过的仍是产品页面及其正常请求链路。正常登录会话、运行日志与导出文件的核对属于辅助取证。

### 14.1 数据库界面创建与 SQL 导入

本轮使用临时 **Adminer 4.8.1**，在服务器上只绑定 `127.0.0.1:18041`，通过 SSH 隧道从工作站浏览器访问；它连接 Compose 网络中的 `postgres:5432`。这与第 5.1 节“本地图形客户端通过 SSH 直连数据库”是两个不同入口，切勿把 Web 端口 18041 当成 PostgreSQL 端口。已有数据库客户端时无需安装 Adminer。

若要使用与本轮完全相同的数据库界面，可在服务器启动临时工具：

```bash
docker run -d --name ontology-repro-adminer --network ontology-demo_default \
  -p 127.0.0.1:18041:8080 adminer:4.8.1
```

在工作站另一个终端运行 `ssh -N -L 18041:127.0.0.1:18041 10.0.14.55`，再打开 `http://127.0.0.1:18041`。这些命令只准备数据库客户端，数据和本体仍按下面的页面操作完成。已有同名容器或端口时先核对其归属，不要直接删除。本轮结束后已关闭该临时工具和隧道。

实际操作：

1. 在 Adminer 登录页选择 PostgreSQL，服务器填 `postgres`，管理员账号 `postgres`，初始数据库 `postgres`；密码从受限配置填写，不出现在截图或本文。
2. 点击 **SQL命令**，单独执行 `CREATE DATABASE sales_ui_repro_20261204;`，收到成功结果。
3. 在左侧 **数据库** 下拉框选择新库。点击 **导入 → 文件上传 → Choose File**，选择仓库原始 `seed.sql`，保持“出错时停止”勾选，点击 **执行**。
4. 页面显示 **15 条查询已成功执行**。在 **模式** 下拉框选择 `sales` 后，可看到四张表；默认 `public` 下显示“没有表”不代表导入失败。
5. 在新库的 SQL命令 中执行第 5.3 节三个 GRANT，将数据库名替换为新库名。本轮复用已存在的 `ontology_demo_reader`，没有重复 CREATE ROLE 或修改其密码。
6. 执行[独立检查 SQL](../dev_tools/sales_demo/ui-repro-check.sql)，确认 `current_database()`、各表行数、总额和地区/商品分组基准。Adminer 可将该文件按上述导入方式执行；取消“仅显示错误”即可看到 SELECT 结果表。

![在数据库界面创建全新数据库](evidence/ui-repro-20261204/repro-01-create-db.png)

![选择原始 SQL 文件上传](evidence/ui-repro-20261204/repro-02-import-sql.png)

![SQL 文件的 15 条语句全部执行成功](evidence/ui-repro-20261204/repro-03-import-done.png)

![新库的独立 SQL 基准结果](evidence/ui-repro-20261204/repro-05-baseline.png)

实际基准仍为：customers/products/orders/order_items = **4/3/8/11**；总额 **20,400 CNY**、完成订单 **4**；地区 **East 11,500、North 6,500、South 2,400**；商品 **Laptop 14,500、Desk 4,700、Mouse 1,200**。另在数据库客户端查询权限函数，确认该账号对新库可 CONNECT、可使用 sales schema、可 SELECT orders，但不可 INSERT orders。

![新库账号权限核对](evidence/ui-repro-20261204/repro-09-permissions.png)

### 14.2 界面接入与触发本体生成

按第 6.1 节新建 PostgreSQL 连接，唯一变化是 Database 填 `sales_ui_repro_20261204`。Host=`postgres`、Port=`5432`、User=`ontology_demo_reader`，表白名单保持四表正则。点击 **Test Connection**，出现 **Connection successful.** 后点击 **Create**；没有通过接口另设 schemas 过滤条件。

![新库连接测试成功后点击 Create](evidence/ui-repro-20261204/repro-06-connection-test.png)

随后进入 **Data → sales_ui_repro_20261204 → sales**，确实采集出四张表及 16 列。后台采集于北京时间 **14:45:15** 开始，**14:47:35** 完成，目录向量 20 条，耗时约 **139.6 秒**。

![新库已采集四张表，尚未生成术语](evidence/ui-repro-20261204/repro-08-catalog.png)

**这次实测修正了一个操作缺口：创建连接只触发数据采集，不会立即触发语义编译。** 原实例的开关已打开，页面依然显示旧的 **14:06** ready 时间，但新库四张表的 Terms 均为 0。本轮先等数据采集完成，再于 **14:47:51～14:47:53** 在 Management 将 Enable Semantic Compilation 关闭一次、开启一次，状态变为 running。没有点击 Reset，也没有删除原库语义层。

![通过编译开关触发生成，状态变为 running](evidence/ui-repro-20261204/repro-11-compile-triggered.png)


编译于 **14:52:52（北京时间）**完成。新库生成 **4 个术语、13 个列属性、3 条语义外键**，新库编译耗时约 **299.2 秒**；原库无需重新生成表级语义。这个模型配置下，从创建连接到编译结束约需 7 分 37 秒，等待期间应看最新时间和新库术语数量，不能只看一个 ready 标记。

![编译完成后的状态与时间](evidence/ui-repro-20261204/repro-14-ready.png)

### 14.3 在界面中校正口径、保存 SQL 属性和导出核对

1. 在 **Settings / 设置 → Semantic Input / 语义输入** 核对第 6.4 节的通用说明。本轮点击 Edit、Save，再刷新核对；说明中没有预置 20,400 等答案。
2. 在 **Data / 数据 → 新库 → sales → order_items → discount_amount**，按第 6.5 节保存整行折扣说明。
3. 在 **Glossary / 术语表** 选择带有新库后缀的 `Order Item (sales_ui_repro_20261204.sales.order_items)`，将其 Discount Amount 列属性保存为同一说明。原库已有同名术语，所以系统自动加库、schema、表后缀，不能误选原库的 Order Item。
4. 创建 SQL 属性时，名称使用 **UI Repro Net Sales Amount**，关联上述新库术语，说明沿用第 6.6 节的净额、粒度、时间字段和空集约定。在 SQL 编辑框使用下面的完整限定名，点击 **Validate SQL / 验证 SQL → Save / 保存**，刷新核对。

```sql
SELECT line_item.quantity * line_item.unit_price - line_item.discount_amount AS net_sales_amount
FROM sales_ui_repro_20261204.sales.order_items line_item
JOIN sales_ui_repro_20261204.sales.orders completed_order
  ON line_item.order_id = completed_order.order_id
WHERE completed_order.status = 'completed'
```

该语句由 Auto Ontology 按数据库连接路由，`数据库.schema.表` 用于消除同名表歧义。直接在 PostgreSQL 客户端执行基准 SQL 时，先选择新库，使用 `sales.表` 即可。

![物理字段的整行折扣说明](evidence/ui-repro-20261204/repro-15-column-saved.png)

![新库术语中保存相同的列属性说明](evidence/ui-repro-20261204/repro-16-attribute-saved.png)

![修复后保存并刷新读取的 SQL 属性](evidence/ui-repro-20261204/repro-20-sql-repaired.png)

在 **Import / Export / 导入导出** 中仅勾选新库，导出 Auto Ontology YAML。新库修改前后精确比较：只有物理 discount_amount 描述、对应列属性描述、手工 SQL 属性这三处业务差异；SQL 属性引用的 **6 个列 ID 全部属于新库**。另导出原 `sales_demo` 前后版本，忽略列表排序后内容完全一致。证据见 [model-validation.json](evidence/ui-repro-20261204/model-validation.json)。

![导出范围只勾选新库](evidence/ui-repro-20261204/repro-13-export-scope.png)

### 14.4 复现过程中发现的多库绑定问题与修复

本轮并非直接一次通过。原版本在两个数据库都存在 `sales.order_items`、`sales.orders` 时，即使 SQL 写了新库限定名，SQL 属性校验、创建和更新仍可能从混合目录中取到原库列 ID。页面能显示保存成功，但仅导出新库时遗漏该 SQL 属性。不能把“保存成功”当成绑定正确的证明。

修复位于 `auto_ontology/server/sql_attributes/service.py`：从 SQL 语法树读取数据库限定名，先选择对应数据库，再获取 schema、解析列和生成向量。多连接且未限定数据库、跨库 SQL、未知数据库及连接与 SQL 不匹配的情况明确拒绝；单连接原有写法继续兼容。多个库并存时，SQL 属性应按上面的三段式名称编写。

![多库 SQL 未指定数据库时明确拒绝保存](evidence/ui-repro-20261204/repro-19-ambiguous-rejected.png)

回归测试使用真实 SQL 解析器构造两个同名 schema/表，旧镜像的 validate/create/update 三项均能复现错误；修复后连同问答合同和已有回归共 **718 项通过**（1 条测试依赖弃用提示）。本次没有运行整个仓库的数据库集成测试或前端全量 CI。

北京时间 **15:02:05** 只更新 API 服务到 `auto-ontology:a397a691-ui-repro-fix`，镜像 ID 为 `sha256:04ba7f59378997b598df31b43bde3a2f9386fd381f2aea56719ad441d58e11a7`；没有迁移应用库结构或重启共享模型服务。随后在界面重新编辑、校验、保存 SQL 属性，并重新导出验证新库列引用。原先错误绑定的截图未用作通过证据。

该阶段实际前端镜像为 `auto-ontology-frontend:a397a691-i18n-20261204`（ID `sha256:244edaf9548081e8ff3467349f80e686e1e3ea63f959411e01924187ba3b20cc`），页面已显示中文，因此前后截图存在中英文标签差异；第 14.4 节的后端修复没有改动它。后续前端更新见第 14.6～14.7 节。


### 14.5 界面问答首次失败与执行路由修复

首次总额问答于 **15:06:04～15:08:26** 执行，因步骤预算耗尽返回“无法构造查询”，没有 SQL 和结果表；会话 ID 为 `e79b073e-ca53-4911-9aaf-5c30a20c6550`。该失败保留在报告中，没有换成脚本调用或把 API 的 `target_db` 偷加到界面请求中。

![首次界面总额问答失败，未作为通过记录](evidence/ui-repro-20261204/repro-21-total-initial-failure.png)

源码检查发现另一处独立缺口：`connector_routing.py` 只按 `(schema, table)` 比较已检索的表，丢弃 SQL 中的 PostgreSQL 数据库限定名。两库存在同名表时无法确定连接；只有原库表进入视野时还可能提前选中原库。

本轮补上 **连接均为 PostgreSQL 时** 的显式库名路由：SQL 中只有一个库限定名时，以它过滤候选连接；未知库、跨库和目标库的表尚未检索到时不回退到原库；未限定库名时保留原来的歧义拒绝行为。其他数据库引擎仍使用原路由规则，本次未验证混合引擎的同名表场景。

新增 7 项路由测试，旧版本 4 项失败、3 项通过；修复后扩大到 **737 项通过**（1 条依赖弃用提示），Ruff 检查通过。于 **15:11:59（北京时间）** 更新 API 到路由修复镜像 `auto-ontology:a397a691-ui-repro-routing`，ID **`sha256:d69fc0ae6ea471fa547215b236a3d8a08adee4cb65ae5952952c0a427e19b6fa`**，随后健康检查为 healthy。该镜像同时包含第 14.4 节的 SQL 属性绑定修复。


### 14.6 广告缺失解释的界面校正与中间验收

路由修复后的首轮广告回答指出新库没有广告支出字段，但没有明确说“因此无法计算”，未满足本轮严格负例标准。没有将“列出缺失字段”直接算作通过。本轮在 **设置 → 语义输入 → 自定义提示词 → 编辑** 中追加通用说明，保存、刷新后核对：

```text
When the requested measure has no supporting fields, the final answer must explicitly state that it cannot be computed from the available data and identify the missing data. Do not leave this consequence implicit, and never report zero merely because the data is missing.
```

这段说明要求把“缺什么”与“所以算不出来”都说清楚，不包含广告测试的专用答案，也不包含任何预期数值。第 6.7 节已更新为完整版本；历史 `configure.py` 只用于说明旧流程，不要执行它来覆盖当前界面配置。

![界面保存并刷新回读的完整通用说明](evidence/ui-repro-20261204/repro-24-prompt-final.png)

另外，**15:13:53** Web 容器更新重启，部分进行中的页面出现 network error，读取会话也曾短暂返回 502。后端没有随之重启。恢复后使用独立浏览器会话重新发起验收；该阶段 Web 镜像 ID 为 `sha256:8808f661d2f7066977b4d91f15f1db1420842cd2e9fdee52905e30494305c198`，标签仍为 `auto-ontology-frontend:a397a691-i18n-20261204`。标签可被重用，复核部署时应同时记录镜像 ID。

四项问题均从聊天输入框发送，每项使用独立会话。当时 Chat 尚无数据库下拉框，因此这一阶段在每个问题前增加 `Use only database sales_ui_repro_20261204.`；三个数值问题还增加 `Qualify table references as sales_ui_repro_20261204.sales.<table> so the source is explicit.`。其余问题与第 7 节相同。必须检查返回 SQL 的库名；在自然语言中点名数据库并不是权限隔离机制。没有向问题提供基准数值。


产品用例在更新通用说明后的第一轮仍于 **15:19:05** 返回无法构造查询（会话 `8b7cf4e3-76a7-4e0e-9b7b-6ecdf39144db`），因此该轮只有三项通过，未宣布全部通过。为定位原因，另运行一次只读引擎诊断，记录工具观察；它不创建数据库、接入连接或修改本体，也不计入界面验收成绩。

![产品问题的步骤预算失败记录](evidence/ui-repro-20261204/repro-29-product-budget-failure.png)


### 14.7 将明确选库能力接到聊天界面

产品问题的同题单独重试仍失败（`0f142a8d-e60c-4612-8ad7-3d8d4ab2f651`）。只读诊断虽然曾用 3 次工具调用完成正确查询，但不能代替界面通过，也不能据此宣布模型波动已修复。

此次流程暴露出界面能力缺口：后端原本支持 `target_db` 来限定检索和连接，但聊天输入区没有选库入口。只在问题中点名新库时，检索仍可能同时展示两个库的同名表。为让界面流程明确可操作，本轮增加 **查询数据库** 下拉框，列出已接入的数据库；选择后由正常界面请求传给现有后端，不再靠文字猜测检索范围。生成回答期间不可切换，默认“所有已接入数据库”保留原有行为。

实现只涉及 `ChatView.tsx`、`useChat.ts` 和三条中英文界面文案；没有新增接口或权限绕过。已通过相关文件 ESLint、TypeScript 检查、4 项 i18n 测试和 Next.js 生产构建。构建期间缺少运行密钥的提示来自不含 `.env` 的构建环境，正式运行继续使用原受限配置。

**现在复现时以本节为准：**新建会话 → 在“查询数据库”选择 `sales_ui_repro_20261204` → 发送第 7 节原始问题。无需再添加英文选库前缀。浏览器刷新后应重新确认下拉框，选择仅用于下一次发送，不代表旧会话的历史执行库已被改变。

该前端于 **15:31:50（北京时间）** 部署，镜像为 `auto-ontology-frontend:a397a691-ui-repro-db-picker`，ID 为 `sha256:b1228a6afb1bf6cf9432e455ad720d9acbf57a0267a5e2edadfe09170567ccb3`。部署前对服务器同期中文界面更新进行了文件比对，差异仅为上述三份文件，保留了现有中文界面。回执见 [frontend-deployment.json](evidence/ui-repro-20261204/frontend-deployment.json)。

### 14.8 选库后的负例仍失败：将明确解释要求加入提交校验

选库后的第一轮，产品、总额、地区分别返回正确结果；广告负例于 **15:38:18** 完成，会话 `51e323a5-cd08-4f2e-8bab-3090aa54df8a`。回答说明没有广告支出字段，却再次遗漏“因此无法计算”。这说明仅保存通用提示词仍不足以稳定满足明确的解释要求，本轮仍记为 **3/4，通过标准不变**。

![选库后广告回答仍缺少无法计算的明确结论，此记录不算通过](evidence/ui-repro-20261204/repro-34-negative-scoped-incomplete.png)

在 `react/output_contract.py` 增加缺失数据说明约定，并在 `loop.submit()` 的无 SQL 回答分支应用：仅当问题明确含有“缺失/不可用”及“无法计算/确定”的要求、回答又宣称数据缺失时，检查其是否说明不能得到所求结果。未满足时返回纠正意见，让模型重新提交；保留先检索后回答的门槛，最后一次提交也不能跳过。程序不拼接固定答案、不写入基准数值、不将缺失数据当成零。

这是一项针对明确中英文表达的格式约束，不是完整的事实核验器，也不保证识别所有同义表达。普通术语解释、缺失描述清单等未要求计算结论的问题不受此约束；带 SQL 的回答仍走原有 SQL、列名及执行检查。

新增 11 项针对性测试后，运行整个 Text-to-SQL 测试目录、SQL 属性数据库范围测试及 SQL 标识符/等价性测试，共 **938 项通过**，Ruff 通过。两条提示分别来自 AnyIO 测试插件弃用 API、只读镜像中的 pytest 缓存目录不可写，不影响测试结论。第一次测试命令误用了不存在的测试文件路径，退出失败且未执行测试；修正路径后取得上述结果，没有将命令失败计作通过。[完整测试日志](evidence/ui-repro-20261204/contract-pytest.log)。

北京时间 **15:44:47** 仅更新 API，镜像为 **`auto-ontology:a397a691-ui-repro-contract`**，ID **`sha256:8683f85d80271e7011d2da51a77a693f8bea36ffa41a7f8bb3b0871ff253b1ce`**，随后健康状态为 healthy。它基于路由修复镜像构建，包含 SQL 属性绑定、执行路由及说明校验；前端保持第 14.7 节镜像，未修改本体或业务数据。[部署回执](evidence/ui-repro-20261204/contract-deployment.json)。

部署后的前两次广告问答（`c2528a8c-4b2d-4f9a-8176-b581bc4e407c`、`65f1d46f-0021-4c37-9738-596f55cb0538`）仍失败，后台原因为 `no_submission`，返回通用失败提示。独立只读诊断观察到模型先输出普通文字，经提醒后调用 submit 并给出完整说明，但它不是这两次 UI 调用的原始轨迹，也不能代替 UI 验收。

本轮于 **15:50** 再从 **设置 → 语义输入 → 编辑 → 保存** 追加通用工具提交说明，刷新确认持久化；完整内容已合并到第 6.7 节。该说明要求所有回答通过 submit 完成，信息回答以空 SQL 提交完整解释，被拒绝后重新调用工具，不增加任何广告专用结论或业务数值。之后重新发送全部原始问题作为最终验收。

![界面保存并刷新核对的最终通用提示](evidence/ui-repro-20261204/repro-36-protocol-prompt.png)

### 14.9 最终界面验收结果与复现结论

以下四项均在最终 API 镜像、查询数据库下拉框及 15:50 保存的完整通用提示下执行，每项新建会话，发送第 7 节原始问题。四项在这一轮均首次通过，没有在问题中提供预期数值。更早的失败与重试保留在前文和回执中。

| 用例 | 实际结果 | 从发送到结果持久化 | 结论 |
| --- | --- | --- | --- |
| 总额与订单数 | 20,400 CNY；4 个完成订单 | 107.98 秒 | 通过 |
| 地区统计 | East 11,500；North 6,500；South 2,400 | 53.37 秒 | 通过 |
| 中文产品统计 | Laptop 14,500；Desk 4,700；Mouse 1,200 | 52.16 秒 | 通过 |
| 广告支出缺失反例 | 明确无法计算，指出广告支出数据缺失；无 SQL、无替代数值 | 28.83 秒 | 通过 |

三个数值问题的 SQL 均限定 completed、2026 年 11 月，并对每条明细计算 `quantity * unit_price - discount_amount`。总额使用 `COUNT(DISTINCT order_id)`；地区与商品按金额降序；列名和列顺序与问题完全一致。当前 `order_date` 是 DATE，SQL 的 11 月 1 日至 30 日 BETWEEN 包含整月；换成时间戳字段后应重新核对时间边界。

浏览器实际发送的请求均包含 `target_db=sales_ui_repro_20261204`。请求内容通过观察正常页面请求留存，没有拦截修改请求；随后仅用已登录 GET 读取持久化会话核对文字、SQL、结果行和时间。带明确请求范围时，返回 SQL 使用 `sales.表` 是正常写法，无须再强制三段式库名前缀。

完整问题、会话 ID、实际请求、SQL、数据行、耗时及失败历史见 [acceptance.json](evidence/ui-repro-20261204/acceptance.json)。独立 SQL 基准在问答后再次只读核对，数据未变；四个应用容器 healthy，本地与服务器本轮相关源文件一致，见 [runtime-final.json](evidence/ui-repro-20261204/runtime-final.json)。

![最终总额界面结果](evidence/ui-repro-20261204/repro-38-total-final.png)

![最终地区界面结果，列名为 region 和 revenue](evidence/ui-repro-20261204/repro-39-regions-final.png)

![最终中文产品界面结果](evidence/ui-repro-20261204/repro-40-products-final.png)

![最终广告缺失解释，明确无法计算且未返回销售额](evidence/ui-repro-20261204/repro-37-negative-final.png)

本次已用一个全新数据库完成 SQL 文件导入、界面接入、采集、触发编译、人工建模、导出核对和界面问答，确认**修正后的流程在本组数据与部署配置下可复现**。新库及本体保留供继续使用；临时 Adminer、SSH 隧道及本地导出的登录状态在验收后清理。业务建模没有通过 Python 脚本或隐藏写接口替代页面操作；辅助程序用于修复部署、测试和只读取证。

模型在早期配置下出现过预算耗尽、漏写解释及不提交工具等失败。本轮四项通过不代表生产稳定性或任意提问准确率；尚未完成大数据量、并发、故障恢复及混合数据库引擎验收。本体仍保留原认证状态，没有把自动生成结果伪装为已认证。

本次改动基于更新后的远端 `dev`（`7e3bb13b`）整合；它与整合前基础树内容相同，因此无需重新处理中文界面源码冲突。构建回执以镜像 ID 和源码哈希为准，旧的镜像标签与首次验收记录保留用于追溯。
