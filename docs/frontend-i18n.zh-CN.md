# 前端中英文切换：实现、部署与验收

更新日期：2026-12-04。基于 Auto-Ontology 1.4.0，部署地址：<http://10.0.14.55:18040>。

## 使用方式

首次打开页面默认使用简体中文。登录页和登录后页面的右上方都有语言选择框，可以选择“简体中文”或“English”。选择立即生效，刷新页面和在模块之间跳转会保留选择。

语言偏好保存在当前浏览器的 `auto-ontology-locale` Cookie 中，有效期一年。清除站点 Cookie 后恢复默认中文。这是浏览器偏好，不是账户配置；同一浏览器切换账户时会沿用该浏览器的语言选择。

界面语言影响导航、表头、按钮、表单说明、占位符、空状态、弹窗及无障碍标签。业务术语名称、数据库和表列名称、用户输入、SQL、模型回答、自定义提示词保持原文。例如 `Customer`、`sales_demo` 不会因为切换中文而重命名。模型回答语言仍由问题和模型提示词决定。

![中文登录页](evidence/i18n/login-zh.png)

![英文登录页](evidence/i18n/login-en.png)

## 实现方式

没有使用浏览器自动翻译或 DOM 文本替换。源代码中明确标记需要翻译的界面文案，避免误改业务内容。

| 文件 | 职责 |
| --- | --- |
| [语言类型](../frontend/types/i18n.ts) | 限定支持 `zh-CN` 和 `en` |
| [词典与翻译函数](../frontend/lib/i18n/index.ts) | 中文默认值、偏好校验、英文回退及参数插值 |
| [中文词典](../frontend/lib/i18n/zh-CN.json) | 以英文原文为消息标识，集中维护中文文案 |
| [语言上下文](../frontend/contexts/LocaleContext.tsx) | 保存 Cookie、更新 `html.lang`、通知组件更新并刷新服务端组件 |
| [静态文案组件](../frontend/common/LocalizedText.tsx) | 服务端页面和 JSX 静态文案使用；不增加额外 DOM 元素 |
| [语言选择器](../frontend/common/LanguageSwitcher.tsx) | 登录页与顶栏共享的语言控件 |
| [服务端标题](../frontend/lib/i18n/server.ts) | 根据同一 Cookie 生成已配置的页面标题 |
| [根布局](../frontend/app/layout.tsx) | 首屏读取 Cookie，使服务端 HTML 与客户端使用同一语言 |

切换语言不会重新加载整个浏览器页面，使用 React 状态与 `router.refresh()` 更新界面，保留对话草稿等客户端状态。静态选项的内部值、接口参数、权限标识、React 列表 key 均保留原值，仅翻译显示标签。面包屑通过 `translateLabel` 区分内置栏目名称与用户命名的对象。

新增界面文案时，在中文词典中补充词条，并在组件中显式调用：

```tsx
const { t } = useTranslation();
<button>{t('Save')}</button>;
<span>{t('Remove {value0}', { value0: database.name })}</span>;
```

根布局并行等待共享列表查询完成后再传递缓存，使服务端和浏览器首屏使用同一份数据，避免连接页面从骨架到列表的 hydration 不一致。用户菜单在首次客户端挂载后显示，避免登录缓存提前就绪造成首屏不一致。

参数值直接插入对应位置，不对业务名称进行二次翻译。缺失词条保留英文，不显示空白。技术缩写、原始后端诊断和既有日期格式可能仍保留其原始表示。

## 实际部署

正式运行目录为 `/home/module/auto-ontology-1.4.0`；本次构建及回滚材料位于 `/home/module/auto-ontology-i18n-20261204`。

此次只更新 `auto-ontology-frontend` 服务。没有执行数据库迁移、重置语义层或重建采集任务。

1. 使用锁文件固定的 pnpm 10.34.3 安装依赖，在 Linux、Node.js 22 环境执行 `pnpm build`，产出 Next.js standalone 文件。
2. 构建容器使用独立 tmpfs 工作目录，限制为 6 CPU、10 GiB 内存。安装和构建不读取生产 `.env` 中的凭据。
3. 以原来的 `auto-ontology-frontend:a397a691` 运行镜像为基础，替换 `/app/app` 中的前端产物，保留原运行用户、启动命令、健康检查和迁移工具。
4. 新镜像标签为 `auto-ontology-frontend:a397a691-i18n-20261204`，同步前端源码后，仅重新创建前端服务：

```bash
cd /home/module/auto-ontology-1.4.0
docker compose -p ontology-demo -f docker-compose.yml -f dev_tools/sales_demo/compose.override.yml up -d --no-deps --no-build auto-ontology-frontend
docker inspect ontology-demo-web --format '{{.State.Status}} {{.State.Health.Status}} {{.Image}}'
```

现场构建目录保留 `frontend-source.tar.gz`、`build.log`、`image-build.log`、`Dockerfile.frontend-runtime` 和 `compose.before-i18n.yml`。源码文件校验清单随验收材料保存。正常全新构建仍可使用仓库原有 [frontend/Dockerfile](../frontend/Dockerfile)，此次复用了同版本运行基础以减少测试机上的重复依赖安装。

如需回退，只将当前 Compose 覆盖文件中 `auto-ontology-frontend` 的镜像改回 `auto-ontology-frontend:a397a691`，再执行上面的单服务更新命令。不要整份覆盖旧 Compose 备份，以免覆盖其他服务后续的变更。回退不涉及数据库数据。

## 验收记录

本地类型检查通过，前端 Vitest **6 个文件、29 项测试通过**。新增测试覆盖默认语言、非法偏好回退、英文恢复、参数原样保留及全部中文词条的插值完整性。ESLint 无错误；保留原有退出登录硬跳转产生的一条警告。

```powershell
Set-Location frontend; corepack pnpm exec tsc --noEmit; corepack pnpm exec vitest run; corepack pnpm exec eslint .
```

浏览器验收使用实际部署地址与正常登录会话，不使用模拟接口。

| 场景 | 验证内容 |
| --- | --- |
| 首次访问登录页 | 无语言 Cookie 时显示中文，`html.lang=zh-CN` |
| 登录页切换 | 英文标签正确，已输入的邮箱保持不变 |
| 偏好持久化 | 刷新后保持英文，切回中文后正常恢复 |
| 对话页 | 导航、输入提示、操作按钮和页面标题随语言更新 |
| 草稿与历史 | 中英文往返切换后，对话草稿、URL、历史对话标题均未改变 |
| 术语表 | 8 个已存在术语的名称在切换前后完全相同，界面标签正确切换 |
| 数据浏览 | 数据连接名称保持原文，搜索、根节点和操作标签使用对应语言 |
| 连续刷新 | 连接设置页中英文交替切换并刷新 5 次，检查页面语言与浏览器运行时错误 |
| 新建连接弹窗 | 分别在中英文界面打开连接向导，核验步骤和按钮，然后取消，不创建测试连接 |
| 主要页面 | 连接、用户、分区、规则、语义输入、标签、导入导出、管理、SSO、探索、发现、分析、使用统计页面均实际访问 |

验收中曾复现连接页刷新时的 React hydration 错误。开发模式定位到服务端加载骨架与客户端已完成列表不一致，并发现用户菜单的会话缓存存在类似时序问题；上述首屏一致性修复后重新验收。

首轮对话检查遇到后端短暂不可连接，浏览器记录了两个 `/api/semantic-compilation/status` 的 500 响应。同期后端容器发生重建，恢复后重新执行对话验收通过。这些失败不作为通过证据。

![中文对话页与保留的草稿](evidence/i18n/chat-zh.png)

![英文对话页与相同的草稿](evidence/i18n/chat-en.png)

![中文术语表，业务术语仍保留原名](evidence/i18n/terms-zh.png)

![英文术语表](evidence/i18n/terms-en.png)


## 最终现场结果与复验

最终镜像 ID：`sha256:6cb13da774bd550db21bd12b15b8aa41fb535f16b6c9880e7e1ee9297e64646d`。容器 `ontology-demo-web` 状态为 `running / healthy`。同步后的 658 个前端源码文件与本地交付校验清单全部一致。

最终检查 14 个页面均返回 HTTP 200，页面运行时错误和 5xx 响应均为 0；连接设置页中英文交替切换并刷新 5 次均通过。登录、对话草稿、8 个业务术语名称和英文偏好持久化的检查在最终镜像上再次通过。此次对话验证只操作未发送的草稿，没有发起新的模型问答。

结构化证据：[部署与源码校验](evidence/i18n/deployment-results.json)、[页面与弹窗](evidence/i18n/browser-results.json)、[连续刷新](evidence/i18n/hydration-results.json)、[登录](evidence/i18n/login-results.json)、[对话状态](evidence/i18n/chat-results.json)、[术语](evidence/i18n/terms-results.json)、[服务端语言回退](evidence/i18n/ssr-results.json)。

复验脚本位于 [dev_tools/frontend_i18n](../dev_tools/frontend_i18n/)。脚本使用实际页面与接口，不包含登录凭据。先在 Playwright 会话中正常登录并选择中文，再从仓库根目录运行：

```powershell
npx --yes --package @playwright/cli playwright-cli -s=ontology-i18n open http://10.0.14.55:18040/settings/connections
# 在打开的浏览器正常登录后执行以下两条。
npx --yes --package @playwright/cli playwright-cli -s=ontology-i18n run-code --filename dev_tools/frontend_i18n/check-hydration.js
npx --yes --package @playwright/cli playwright-cli -s=ontology-i18n run-code --filename dev_tools/frontend_i18n/check-final.js
```

`check-login.js` 用独立未登录会话；`check-chat.js` 从中文对话页开始，执行后进入术语页，随后运行 `check-terms.js`。截图输出到 `docs/evidence/i18n/`；这些脚本不会提交对话或创建连接。语言 Cookie 的服务端回退可独立执行 `python dev_tools/frontend_i18n/check-ssr.py`。

![中文连接向导](evidence/i18n/connection-dialog-zh.png)

![英文连接向导](evidence/i18n/connection-dialog-en.png)

![中文数据浏览](evidence/i18n/data-zh.png)
