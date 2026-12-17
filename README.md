# 图书管理系统

[功能展示](#功能展示) · [读者使用指南](#普通用户部分) · [管理员使用指南](#管理员部分) · [管理中心配置](#管理中心) · [新设备首次运行](#新设备首次运行)

## 概述

前端页面基于 React + React-Router + Antd 开发，后端由 FastAPI 统一接收请求，现有业务接口和页面由 Flask 提供。主要功能分为三部分：

**普通用户**

- 登录和注册功能
- 用户实现个人信息及密码的更改
- 实现个人座右铭的发布和删除
- 对图书图文信息的搜索（支持多类别搜索）和查看
- 查看热门借阅、收藏以及新录入的图书
- 在留言板留言或查看过往留言，留言支持回复和输入文字、表情、图片以及点赞
- 对图书进行借阅和归还
- 对图书进行收藏和信息导出
- 生成用户画像/标签和图书数据分析图
- 个性化推荐图书

**管理员用户**

管理员可使用普通用户的功能，也可在[管理中心](#管理员部分)处理馆务。

- 查看借还趋势、读者活跃度、热门借阅与收藏排行
- 录入、编辑和删除图书，批量导入或导出书目，设置库存预警并调整库存
- 审核新书入馆和归还申请，跟进逾期借阅并发送站内催还通知
- 管理读者账号，查看阅读偏好、借阅和收藏明细
- 检查检索索引覆盖情况，查看维护历史和馆务操作日志
- 在读者端置顶或取消置顶留言，删除留言和回复

**其他**

- 未登录页面的路由保护功能
- 面包屑导航功能
- 丰富且较完备的提示信息
- 访客可在首页搜索馆藏、浏览热门借阅和新书，并查看图书详情及可借数量
- 逾期未还的图书会限制新借阅。图书违约页提供费用明细和模拟缴费功能
- 读者和管理员每次登录都需完成山水拼图。连续 3 次账号或密码错误后暂停登录 30 秒，刷新后继续倒计时。拼图失误和网络故障不计入密码错误次数。



## 如何使用本项目

仓库包含已构建的网页、正式书目和封面。新设备可以直接启动后端，无需先安装 Node.js。数据库中的实际账号、借还记录、实时库存、私有配置及检索模型和索引留在原设备。需要延续实际业务记录时，请先单独备份和恢复数据库。

**从旧版本升级**　请先备份数据库并暂停借还写入。在 `backend` 的虚拟环境中运行 `python -m flask --app libraryms init-accounts` 补建账号和收藏日期表，按[借阅流水升级说明](#借阅流水升级)核对旧记录。如需添加这批书，请按[增量导入本地图书](#增量导入本地图书)操作。升级后需重新登录。

新注册账号和新建的示例账号使用带独立随机盐的 PBKDF2-SHA256 哈希。旧账号成功登录后，系统在同一事务中保存哈希并清空原密码字段。尚未登录的旧账号仍保留原有凭证，升级后应一并备份账户表和新增的两张表。无密码的模拟读者不会获得登录权限。

### 新设备首次运行

在仓库根目录打开 PowerShell。以下步骤使用 Python 3.10 和一个新建的空 MySQL 数据库 `bookms`。

```powershell
cd backend
python -m venv lmsenv
.\lmsenv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

创建 `backend/.env`，将下面的示例用户名和密码替换为本机 MySQL 凭证。保留 `FLASK_APP` 以便使用下文的 `flask` 命令。

```
FLASK_APP=libraryms
DATABASE_URL=mysql+pymysql://root:123456@localhost:3306/bookms

SQLALCHEMY_TRACK_MODIFICATIONS=False
```

在同一终端初始化空库并关联示例借阅。仅需原有 77 种图书时，将第二条改为 `flask build --skip-extra-books`。

```powershell
flask initdb
flask build
flask migrate-loans --apply
flask migrate-loans
flask import-books --dry-run
```

完整初始化后应有 840 种图书、840 张封面和 6,927 册可借库存。首次迁移会关联 10 条示例借阅，再次预演应显示待新增和待核对各 0 条。书目预检应跳过全部 763 条增补记录。

要启用管理中心的“模拟数据 · 只读”，先生成一次第二阶段样本。模拟结果和 AI 索引均按需在目标设备生成。智能检索的模型安装及双索引核验见[混合检索说明](backend/RETRIEVAL.md)。

```powershell
python -m scripts.reader_simulation --stage 2
python -m scripts.reader_simulation --stage 2 --verify
```

在 `backend` 目录的虚拟环境中启动服务。后续启动只需执行这一条命令。

```powershell
python -m uvicorn main:app --host 127.0.0.1 --port 5000 --reload
```

打开[图书管理系统](http://127.0.0.1:5000/)、[健康检查](http://127.0.0.1:5000/api/health)或 [FastAPI 接口文档](http://127.0.0.1:5000/docs)。本地示例管理员为 `zzc`，读者有 `zjc`、`abc`、`赵怀真`、`沈梦溪`、`asd`、`海月`、`test`，初始密码均为 `123456`。



### 借阅流水升级

首次安装按上方步骤建表并关联示例借阅。旧库升级前先备份，在暂停借阅、归还和审核写入的维护时段进入 `backend` 并使用后端虚拟环境。在启动新版本服务前依次运行下列命令。

```powershell
python -m flask --app libraryms migrate-loans
python -m flask --app libraryms migrate-loans --apply
python -m flask --app libraryms migrate-loans
```

第一条只预演。第二条仅创建缺失的 `loan_records` 表并写入新关联，请保留命令输出的批次号。第三条应显示待新增 0 条。以后直接导入旧格式的借阅或模拟数据后也要执行一次。原借阅、历史、账单和馆藏库存保持不变。遇到缺失或重复匹配，按 `loan_records.issue` 核对，未确认前请勿直接改动原始数据。多册合并的旧记录保持原有粒度。

需要撤回未发生后续操作的导入批次时，用 `python -m flask --app libraryms migrate-loans --undo 批次号`。此命令只删除该批的关联，保留新建的空表和新借阅。已经发生归还、审批或缴费的批次不能直接撤回，应先核对后续流水并使用备份恢复演练。

## 管理中心

已有数据库升级后，在 `backend` 的虚拟环境中运行 `flask init-operations`。即使之前运行过这个命令，升级到第六阶段也应再运行一次。命令可重复执行，补建缺失的馆务表、`index_sync_log` 和 `admin_operation_log.result`，已有日志保留原编号并标为成功。新数据库运行 `flask initdb` 时会一并创建。旧借阅需要按借阅流水迁移步骤建立关联，无法确认归属的记录不可催还。

在[登录页](http://127.0.0.1:5000/login)选择管理员登录后，进入[数据概览](http://127.0.0.1:5000/home/admin)。也可以从读者端的头像菜单进入。原有[读者管理](http://127.0.0.1:5000/home/readerManage)和[信息审核](http://127.0.0.1:5000/home/infoCheck)地址保留。各页面截图和操作示例见[管理员使用指南](#管理员部分)。

- [操作日志](http://127.0.0.1:5000/home/operationLogs)支持按操作人、业务类型、结果和北京时间日期区间筛选，起止日都计入。涵盖馆藏编辑、库存、导入及导出、读者管理、新书与归还审核、催还和手动索引维护。详情可逐字段查看差异。读者使用内部编号，联系方式及个人简介仅保留填写和变更状态。导出记录表示服务端已生成数据，浏览器是否完成保存以本机下载记录为准。升级前未记录的操作不会补造。
- [索引监控](http://127.0.0.1:5000/home/indexManage)按正式馆藏中的有效文本核对向量与 BM25 索引，汇总数字按馆藏编号去重。页面刷新只读取状态，点击“检查索引”会额外保留一次校验结果。“增量同步”复用未变化的内容，“全量重建”需要输入确认文字，验证后备份并替换文件。服务端自动同步及管理员手动任务均进入维护历史，包含耗时、结果和失败原因。自动同步失败时从 5 秒开始退避重试，间隔最长 300 秒。独立命令行维护仍通过终端输出结果，不生成管理员操作记录。

- 默认读取日常库。点击热门图书或借阅状态可查看对应明细。趋势图展示最近有借还记录的月份及之前的 6 或 12 个月，当前月份可能尚未结束。读者活跃度按最近一次借出日期统计。
- 热门借阅、收藏及跳转后的明细在日常库按馆藏编号统计，在模拟快照按 ISBN 统计。同名不同版各自计数，改名沿用原编号。已下架或无法唯一关联的借阅保留在历史明细中，不参加当前馆藏排行。
- 在概览、馆藏、库存、逾期或读者管理右上角选择“模拟数据 · 只读”，可查看第二阶段的馆藏快照及 500 名模拟读者。数据来自本地 `backend/data/reader_simulation/stage2/`，无需启动独立演示站或执行数据库导入。信息审核仅操作日常库。
- [馆藏管理](http://127.0.0.1:5000/home/bookManage)按书名、作者、ISBN 或出版社搜索，可叠加分类、库存和排序条件，每页显示 10 种书。图书详情可跳转至该版本的借阅和收藏明细。目录支持导出全部、筛选或跨页勾选的图书，提供 Excel、UTF-8 CSV 和 JSON。
- “批量导入”提供 Excel 和 JSON 模板，也支持 UTF-8 CSV。每批最多 2,000 条、12 MB，表格取首张工作表。必填书名、作者、ISBN、可借库存，选填出版社、分类、出版日期、定价和简介。可附加按 ISBN 命名的封面 ZIP（压缩包 ≤64 MB，匹配的图片解压合计 ≤200 MB，单张 ≤5 MB）。先预览，勾选核实过的同名不同版，再确认入馆。确认后直接新增正式馆藏，不覆盖已有书目、待审书目或库存，成功提交后统一触发索引同步。可在预览页下载报告，已提交批次在“导入记录”中保留逐条结果。
- [库存管理](http://127.0.0.1:5000/home/stockManage)按版本统计实有册数，等于可借、在借和归还待审册数之和。无法关联的借阅单列。可借为零标记缺货，默认 1–3 册标记偏低。日常馆藏预警线可在 2–999 册之间设置。采购、报损、遗失、盘点和馆藏编辑产生的人工变动均可在“调整记录”中查看。
- [逾期管理](http://127.0.0.1:5000/home/overdueManage)分开展示今天至未来三天到期、逾期 1–7 天、8–30 天及超过 30 天的流水。仅对未还、无待审归还、关联完整的逾期记录提供站内催还，每笔按北京时间每天至多一次。勾选当前页后可批量确认。任一笔状态变化时整批取消。读者在导航栏铃铛查看提醒并标为已读，管理员在“催还记录”查看送达时间及已读状态。系统不会自动发送提醒。
- 新书从馆藏管理提交，在信息审核中按待审编号通过或驳回。单本录入允许同名不同版，ISBN-10 会转换成 ISBN-13，并与待审和已入馆书目查重。编辑时保持 ISBN 不变。封面可上传 5 MB 以内的 JPG、PNG 或 WebP 静态图片，审核通过后写入 `backend/pics/<ISBN>.jpg`。修改正式馆藏可直接替换封面。
- 在借或归还待审的书不能删除。删除时清理对应收藏，保留借阅历史和封面文件。若操作期间库存或书目发生变化，刷新后重新核对。成功的提交、审核、编辑及删除会随业务事务记录操作人、时间、版本编号与修改内容，索引按自动同步配置更新。
- 读者详情展示借阅、收藏和最近动态。日常库仅展示有日期的借还和收藏动态。编辑、删除仅对日常读者开放，有未归还或待审批图书时不能删除。删除前须输入读者名确认。

## 增量导入本地图书

已有馆藏时，在 `backend` 的虚拟环境中运行 `flask import-books --dry-run` 预检，再运行 `flask import-books`。该命令只新增正式馆藏，跳过已存在的 ISBN 或规范化书名。它不会重置库存、创建账号或生成借阅记录。启用自动同步后，有新增书目时会在提交后统一更新两份索引。

随仓库提供的 [初始化 JSON 和封面](backend/scripts/book_import/README.md) 已可直接使用。刷新[访客馆藏](http://127.0.0.1:5000/preview/books)，按“最新入馆”排序查看结果。库存为 0 的书可搜索和查看详情，暂时不能借阅。

## 模拟库存与读者行为

空库执行 `flask initdb` 和 `flask build` 时，会在馆藏导入后为内置读者 `zjc` 和管理员 `zzc` 一并生成个人阅读样例。旧库可在 `backend` 虚拟环境中单独补充，不需要重新建库或重置账号。已有数据时普通 `flask build` 仍跳过预置账号和行为。

```powershell
python -m flask seed-activity --dry-run
python -m flask seed-activity
```

完整示例馆藏中，`zjc` 新增 20 笔已还借阅、16 条带日期的收藏和 212 条推荐事件，偏好推理、科幻和计算机。推荐事件包含搜索、曝光、浏览、收藏、借出及归还，和业务表有重叠。`zzc` 新增 18 笔已还借阅、14 条带日期的收藏，偏好文学、历史、传记和管理。管理员与读者按角色和账号编号分别归属，管理员不写入读者专用的推荐事件表，也不会产生模拟的管理操作日志。

样例从正式馆藏中选择唯一 ISBN，排除已有借阅和收藏。馆藏不足时按实际书目减少。历史借阅安排在已有未结借阅之前，借期内归还，保留原借阅、归还申请、账单及可借库存。新增借阅的 `request_key` 和推荐事件的 `event_key` 以 `demo:activity:v1:` 开头。相同账号重复执行会跳过整批，也不会恢复之后手动取消的收藏。旧库需先具备借阅流水、收藏日期和推荐事件表。

`flask initdb` 只建表，`flask build` 从 `books.json` 的 `number` 字段载入新增书目的初始可借册数。已有这份文件时无需重新生成库存。若需从原始导出材料重新分配模拟库存，可先运行 `python -m scripts.book_import.export --simulate-stock --install`，该命令只写本地文件。现有数据库中的余量不会被重复初始化覆盖。

在 `backend` 目录运行 `python -m scripts.reader_simulation` 可生成 100 名虚拟读者的两年行为样本。用 `python -m scripts.reader_simulation --verify` 核对文件并回放事件。模拟在独立的内存环境中执行，结果保存在 `data/reader_simulation/stage1/`，可直接打开 `report.html`。[查看运行说明与分阶段计划](backend/scripts/reader_simulation/PLAN.md)

已有第一阶段数据时，在 `backend` 目录运行 `python -m scripts.reader_simulation.demo` 即可查看[热门排行](http://127.0.0.1:5001/preview/hotRanking)、[模拟读者记录](http://127.0.0.1:5001/demo/readers)和[统计报告](http://127.0.0.1:5001/demo/report)。演示站使用独立的只读 SQLite 内存库，保留日常使用的 MySQL 数据和库存。

第二阶段使用 500 名读者和同一份馆藏。在 `backend` 的虚拟环境中运行 `python -m scripts.reader_simulation --stage 2` 生成完整批次，再运行 `python -m scripts.reader_simulation.demo --stage 2` 打开[第二阶段演示站](http://127.0.0.1:5002/preview/hotRanking)。已有批次时直接启动演示即可。

需要把模拟数据写入单独的测试数据库时，将 `DATABASE_URL` 指向测试库，执行 `flask initdb` 建表，再执行 `flask build --with-readers`。该选项会导入第二阶段批次并扣除尚未归还或待审批的库存，重复导入会跳过同一批次。普通 `flask build` 保持原有行为。[查看校验、导入和演示说明](backend/scripts/reader_simulation/PLAN.md)

## 图书语义检索

在 `backend` 目录激活项目虚拟环境后使用以下命令。关键词搜索和 Flask 原有功能只需要基础依赖。要在网页、FastAPI 或命令行中使用语义搜索，请安装 AI 依赖并构建一次索引。

### 安装可选依赖

在已安装 `requirements.txt` 的 Python 3.10 环境中，使用 GTX 1050 Ti 等 Pascal 显卡时选用 [PyTorch 官方支持的 CUDA 12.6 版本](https://pytorch.org/blog/pytorch-2-12-release-blog/)。仅使用 CPU 时，将第一行末尾的 `cu126` 换为 `cpu`。

```powershell
python -m pip install torch==2.12.1 --index-url https://download.pytorch.org/whl/cu126
python -m pip install -r requirements-ai.txt
python -m pip check
```

### 配置与运行

保留 `backend/.env` 中原有的 `DATABASE_URL`。以下是可选配置的默认值，环境变量优先于文件配置，相对路径从 `backend` 目录解析。

```dotenv
EMBEDDING_MODEL=BAAI/bge-small-zh-v1.5
EMBEDDING_DEVICE=auto
EMBEDDING_BATCH_SIZE=8
EMBEDDING_MODEL_DIR=data/models
EMBEDDING_INDEX_PATH=data/embeddings/books.npz
```

- `auto` 优先使用 NVIDIA CUDA。缺少 GPU、CUDA 初始化失败或 GPU 推理时显存不足时，当前编码器会改用 CPU，重新计算本次输入。命令输出显示实际推理设备。
- `cpu` 强制使用 CPU。`cuda` 强制使用 GPU，无法使用时会报错。显存紧张时可将批大小调低到 4 或 2。
- 首次编码会从 Hugging Face 下载固定版本的 [BGE 中文模型](https://huggingface.co/BAAI/bge-small-zh-v1.5) 到本地缓存。缓存完整后可以离线推理。两条命令都需要连接项目 MySQL，仅读取正式书目。

```powershell
# 首次构建，或在新增、修改、删除书目后增量更新
python -m scripts.build_embeddings

# 用自然语言检索，按余弦相似度从高到低显示
python -m scripts.search_embeddings "想读一本讲人类与外星文明对抗的科幻小说" --top-k 3

# 更换模型、替换本地权重或索引损坏时全量重建
python -m scripts.build_embeddings --rebuild
```

每本书按书名、作者、分类、出版社、简介拼接文本。默认模型将超出 512 个 token 的尾部截断，生成 512 维单位向量。查询时仅给搜索词添加模型推荐的中文检索指令。NumPy 在 CPU 上计算余弦相似度，分数用于排序。

索引通过 `bid` 和文本的 SHA-256 摘要识别变更。待审核书目和空文本不参与编码，库存和价格变化不会触发重算。检索会跳过已删除或内容已变更的图书，并提示更新索引。模型缓存和索引均已加入 Git 忽略列表。

### 在网页上搜索

启动统一后端后，打开首页、图书列表或访客预览页。默认使用「关键词搜索」，切换到「AI 语义搜索」后，输入「想读一本讲人类与外星文明对抗的科幻小说」，按回车或点击搜索。页面按相关程度显示最多 10 本书，清空输入或切换模式可恢复全部书目。访客可以查看详情，借阅和收藏仍需登录。

首次编码或查询会加载模型。模型和索引在同一后端进程内复用，显存有限时建议保持单进程运行。仅部署语义检索且未启用自动同步时，书目变更后可执行 `python -m scripts.build_embeddings`。下次语义查询会自动读取更新后的索引，无需重启。更换模型或设备配置时请重启后端。

### FastAPI 接口

`GET /api/books/semantic-search` 接受两个查询参数。

| 参数 | 约束 |
| --- | --- |
| `q` | 必填，1 至 200 个字符，不能全为空白 |
| `top_k` | 可选，1 至 50 的整数，默认 10 |

可在 [FastAPI 接口文档](http://127.0.0.1:5000/docs) 调试，或用 PowerShell 直接请求。

```powershell
$q = [uri]::EscapeDataString("想读一本讲人类与外星文明对抗的科幻小说")
Invoke-RestMethod "http://127.0.0.1:5000/api/books/semantic-search?q=$q&top_k=3"
```

成功时返回与关键词接口 `GET /api/books/search` 结构一致的图书数组，每本书额外包含 `score`。结果按相似度降序排列，库存和价格取自正式书目。没有有效记录时返回空数组。参数错误返回 422，模型、依赖、索引或数据库不可用时返回 503。AI 服务异常时仍可切换到关键词搜索。

## 中文混合检索与本地重排

首页、图书列表和访客预览页均可选择「AI 混合检索」。例如输入「东野圭吾的推理小说」，按回车可查看最多 5 本书。已有关键词搜索、语义搜索和借阅接口保持原地址。

在 `backend` 虚拟环境中安装两组依赖，即可统一维护向量和 BM25 索引。已有的向量索引会复用。

```powershell
python -m pip install -r requirements-ai.txt -r requirements-retrieval.txt
python -m scripts.rebuild_indexes --dry-run
python -m scripts.rebuild_indexes
python -m scripts.check_indexes
python -m uvicorn main:app --host 127.0.0.1 --port 5000
```

首次初始化可在 `flask initdb` 后执行 `flask build --with-indexes`，需要同时导入模拟读者的测试环境可执行 `flask build --with-readers --with-indexes`。测试库请单独设置 `EMBEDDING_INDEX_PATH` 和 `BM25_INDEX_PATH`。

MySQL 部署启用混合检索后默认自动同步，可在 `backend/.env` 用 `INDEX_AUTO_SYNC=true` 或 `false` 显式控制并重启。新书审核通过、馆藏文字变更和删除提交后，后台合并更新向量和 BM25 索引，期间关键词搜索立即可用。只改库存、价格或出版日期不会重算。启动统一后端时会核对一次，补齐停机期间的变更。可用 `python -m scripts.check_indexes` 查看覆盖率，或用 `python -m scripts.rebuild_indexes` 手动同步。

按 [配置示例](backend/retrieval.env.example) 向 `backend/.env` 补充配置。设 `HYBRID_SEARCH_ENABLED=true` 后重启，单轮问答和 SSE 多轮推荐将使用混合检索。需要提高前几名的相关性时，可另行下载本地重排模型并启用 `RERANKER_ENABLED`。

[部署、接口与评测说明](backend/RETRIEVAL.md) 包含索引维护、缓存失效规则和复测命令。当前[检索评测集](backend/evaluation/retrieval_queries.json)覆盖 840 种图书、31 个分类，共 144 条查询。[完整报告](backend/evaluation/results.json)按题型和新旧馆藏分别统计前五名的检索质量。

## AI 智能问答

在图书列表或[访客预览页](http://127.0.0.1:5000/preview/books)选择「AI 智能问答」。按回车发送，Shift + 回车换行。来源卡片提供详情、借阅和收藏，访客执行借阅和收藏时仍需登录。

试着依次提问「推荐几本小说」「第二本讲了什么」「它还有库存吗」「对比前两本」「换一批」。书单编号按最近一次推荐的顺序解析。查库存会重新读取正式书目，历史卡片展示回答当时的数据。换一批会排除近期来源，剩余匹配不足时可能返回空书单。

「停止生成」保留页面上的部分文字，可重试。「重新生成」仅替换最后一轮，失败时保留原回答。刷新后重新进入智能问答可恢复当前会话。选择「新对话」会先清空当前视图，首次完整回答后再建档。

### 账号历史与访客会话

- **登录用户**可在「对话记录」中查看今天、昨天和更早的对话。窄屏上点击「对话记录」打开抽屉。首次提问自动生成标题，不额外调用模型。重新登录后选择原会话，即可继续追问。
- **查看历史**可用「加载更多对话」分页查看会话，打开对话后用「查看更早的问答」向前翻页。历史卡片保存当时的书目和库存快照，追问时重新查库。打开历史不会将整段聊天记录传给模型。
- **管理历史**可从每条对话右侧的菜单重命名或删除。「清空全部历史」包括尚未加载的会话。确认删除后会一并删除相关问答，无法撤销。退出登录会清除浏览器中的当前会话指针，保留数据库历史。
- **访客**使用临时会话，默认保留最近 5 轮，闲置 30 分钟后失效。访客记录不会自动导入登录账号。访客可用「清空历史」立即删除当前会话。

- **查馆藏。** 输入「《三体Ⅱ》还有库存吗？」或 ISBN。明确的书目查询直接读取 MySQL 正式书目，不调用生成模型。区分零库存与库存未知，书名建议使用书名号。
- **找推荐。** 输入「推荐几本日本悬疑推理小说」。先完成上面的本地语义检索配置和索引构建。问答复用同一份模型缓存和索引，优先采用与问题中明确分类相符的候选书。
- **核对来源。** 系统只有书目和简介，无法核实章节原文。启用生成后，推荐理由旁会显示简介摘录，编号对应下方卡片。服务端检查图书编号与摘录，推荐理由仍可能有误，可打开详情核对。

### 生成模型配置

默认不需要 API Key。未配置密钥时仍可查询馆藏或获取本地推荐书单。要启用云端生成，在 `backend` 虚拟环境中执行 `python -m pip install -r requirements-llm.txt`，将以下配置放在本地 `backend/.env`，保留数据库和向量设置。填入自己的密钥并重启后端。

```dotenv
# 智能图书问答（留空密钥时仅用本地馆藏）
LLM_PROVIDER=deepseek
LLM_API_KEY=
LLM_BASE_URL=https://api.deepseek.com
LLM_MODEL=deepseek-flash
LLM_TIMEOUT=30
LLM_TEMPERATURE=0.3
LLM_MAX_TOKENS=800
RAG_TOP_K=5
RAG_MIN_SCORE=0.45
RAG_ENABLED=true

# 流式输出与临时会话，超时单位为秒
LLM_STREAM_ENABLED=true
LLM_STREAM_TIMEOUT=60
CHAT_ENABLED=true
CHAT_MAX_ROUNDS=5
CHAT_SESSION_TTL=1800
CHAT_MAX_SESSIONS=100
CHAT_MAX_CONTEXT_CHARS=6000
SSE_HEARTBEAT_INTERVAL=15
JWT_SECRET_KEY=

# 登录用户的 MySQL 历史，保留期限单位为天
CHAT_PERSISTENCE_ENABLED=true
CHAT_HISTORY_PAGE_SIZE=20
CHAT_MAX_CONVERSATIONS_PER_USER=100
CHAT_TITLE_MAX_LENGTH=50
CHAT_HISTORY_RETENTION_DAYS=90
```

默认使用 [DeepSeek 的 Chat Completions 接口](https://api-docs.deepseek.com/zh-cn/) 和 [JSON 输出](https://api-docs.deepseek.com/zh-cn/guides/json_mode)。接入其他兼容服务时将 `LLM_PROVIDER` 改为 `openai-compatible`，同时替换地址、模型名和密钥。地址填到 API 根路径（如 `https://example.org/v1`），后端自动追加 `/chat/completions`。远程地址使用 HTTPS。超时设置单位为秒。

云端调用可能产生费用。启用后，登录用户和访客都可以触发调用。生成时发送指令、检索问题，以及候选书的编号、书名、作者、分类和最多 600 字符的简介。补充阅读偏好时可能额外调用一次模型，将上一轮主题和当前问题改写成独立检索句。历史主题受 `CHAT_MAX_CONTEXT_CHARS` 限制。请勿在问题中写入个人信息。密钥只放在后端，勿提交到 Git。设为 `RAG_ENABLED=false` 并重启后可关闭外部生成，保留本地检索。

首次配置时用 `python -c "import secrets; print(secrets.token_urlsafe(48))"` 生成独立的 `JWT_SECRET_KEY`，仅保存在本地。已有随机密钥时保留原值。留空时每次启动随机生成，重启或更换密钥后需要重新登录。

### 从第八阶段升级

在 `backend` 目录运行以下 PowerShell 命令。使用现有 MySQL 连接和 JWT 密钥，补齐上述环境变量。升级后旧令牌缺少账号编号和角色，请退出并重新登录一次。原先仅在内存中的临时历史无法迁移。

```powershell
.\lmsenv\Scripts\Activate.ps1
python -m pip install -r requirements-llm.txt
python -m flask --app libraryms init-chat-db
python -m uvicorn main:app --host 127.0.0.1 --port 5000 --workers 1
```

`init-chat-db` 可重复执行，仅创建缺失的 `chat_conversation` 和 `chat_message`。无需重新导入预置数据、重建向量索引或删除旧表。已有同名表时该命令不修改表结构。

**默认存储策略**

| 配置 | 用途 |
| --- | --- |
| `CHAT_PERSISTENCE_ENABLED` | 开启后按签名令牌中的角色与账号编号隔离。关闭时新问答仅存于内存，数据库中已有历史保留，账号管理接口返回 `503 history_disabled` |
| `CHAT_HISTORY_PAGE_SIZE` | 会话与消息的默认每页条数，默认 20，允许 1 至 100 |
| `CHAT_MAX_CONVERSATIONS_PER_USER` | 每个账号最多 100 个有效会话。达上限时保留原历史，需先删除不需要的对话 |
| `CHAT_TITLE_MAX_LENGTH` | 自动标题和手动标题的长度上限，默认 50 个字符 |
| `CHAT_HISTORY_RETENTION_DAYS` | 按最后一次成功写入或重命名时间计算，默认 90 天。读取不延长保留期 |
| `CHAT_MAX_ROUNDS` | 账号问答最多读取最近 5 轮作为检索上下文。完整历史独立分页。临时会话只保留该轮数 |

过期历史对接口不可见，访问账号列表时清理该账号的过期记录。管理员可在 `backend` 环境运行 `python -m flask --app libraryms prune-chat-history` 清理所有账号的过期记录。此命令会实际删除过期数据，部署时可按需安排定期执行。

账号记录保存在 MySQL。启用 [Redis 共享会话与缓存](backend/REDIS.md) 后，未过期的访客会话可跨进程访问并在后端重启后继续使用。未启用时，临时会话保存在本进程，重启后失效。默认最多 100 个临时会话，满载时优先移除最久未访问的会话。

### SSE 与多轮对话

| 方法和地址 | 用途 |
| --- | --- |
| `POST /api/books/ask/stream` | 请求体包含 `question` 和可选的 `top_k`。首次省略 `conversation_id`，追问携带该值。账号会话建议传最新 `conversation_version`。重新生成时另传最后一轮的 `regenerate_id`，值取该轮的 `request_id`，问题保持不变 |
| `GET /api/books/conversations?page=1&page_size=20` | 登录后按更新时间倒序列出 `items`，通过 `has_more` 判断是否继续分页 |
| `POST /api/books/conversations` | 登录后可显式创建空会话，省略请求体或传 `{"title":"科幻入门"}`，成功返回 201 |
| `GET /api/books/conversations/{conversation_id}` | 返回按时间正序排列的 `turns`。账号会话默认取最新一页，用 `limit` 控制条数，将上次响应的 `next_before` 作为 `before` 获取更早记录，直到值为空 |
| `PATCH /api/books/conversations/{conversation_id}` | 传 `{"title":"新的标题"}` 修改自己账号的会话标题 |
| `DELETE /api/books/conversations/{conversation_id}` | 删除会话，成功返回 204 |
| `DELETE /api/books/conversations` | 删除当前账号全部会话及问答，成功返回 204 |

登录用户通过 `Authorization: Bearer <access_token>` 访问。访客首次提问不带凭证，随后在请求头 `X-Guest-Token` 中传回首次 `start` 返回的 `guest_token`。不要把凭证放入 URL、日志或截图。浏览器仅将当前会话编号和访客凭证存到 `sessionStorage`。

浏览器用 `fetch` 发起 POST 并增量读取 `text/event-stream`。事件之间以空行分隔，`data` 是 JSON。反向代理需关闭响应缓冲，并将读取超时设为大于心跳间隔。

| 事件 | 客户端处理 |
| --- | --- |
| `start` | 记录 `conversation_id`、`request_id`、`max_rounds` 及首次访客凭证 |
| `status`、`fallback` | 展示 `text` 进度或本地检索提示 |
| `sources` | 用 `books` 替换本轮来源列表 |
| `delta` | 追加 `text`。每条推荐通过候选编号和原文摘录校验后立即发出。直接查库或本地降级通常只发一条 |
| `done` | 本轮已保存，包含 `request_id`、`fallback`。持久化会话在数据库提交成功后额外返回 `conversation`，包括编号、标题、更新时间和最新 `version` |
| `error` | 展示 `message`，本轮未保存。已有部分答案时不拼接另一份本地书单 |
| `: ping` | 等待时默认每 15 秒发送注释心跳，忽略即可 |

请求开始前可能返回 401（身份失效）、404（会话不存在、过期或无权访问）、409（并发追问或重新生成冲突）、422（输入无效）、429（限流或会话容量已满）。收到部分数据后断线时，刷新历史可确认服务器是否已完成。停止操作会中断网络请求，已经开始的本地推理可能继续到当前计算结束。

`LLM_STREAM_ENABLED=false` 会让服务端一次性读取模型结果，前端仍使用 SSE。`LLM_STREAM_TIMEOUT` 限制每次推荐生成的总耗时。`CHAT_ENABLED=false` 时前端收到 `503 chat_disabled` 后使用原单轮接口。修改配置后重启服务。

### 单轮问答接口

`POST /api/books/ask` 接收 JSON。必填字段 `question` 去除首尾空白后为 1 至 500 个字符。可选整数 `top_k` 限制来源数量，范围 1 至 10，默认读取 `RAG_TOP_K`。PowerShell 示例

```powershell
$body = @{ question = '推荐几本日本悬疑推理小说'; top_k = 3 } | ConvertTo-Json
$result = Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:5000/api/books/ask' -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($body))
$result.answer
$result.sources | Select-Object key, name, author, number
```

响应包含文本 `answer`、按引用顺序排列的完整书目数组 `sources` 和布尔值 `fallback`。

| 场景 | 行为 |
| --- | --- |
| 书目事实查询或有效生成 | 返回馆藏回答，`fallback=false` |
| 未启用生成、模型超时、配额不足或引用校验全部失败 | 返回本地匹配书单，`fallback=true` |
| 没有可靠依据 | 返回资料不足提示，`sources=[]`。可按实际馆藏调整相似度下限 `RAG_MIN_SCORE` |
| 参数错误 | HTTP 422 |
| 同一客户端地址每分钟超过 10 次或已有 2 个并发问答请求 | HTTP 429，响应头 `Retry-After` 给出建议等待秒数 |
| 数据库、必要的向量依赖或索引不可用 | HTTP 503。检查 MySQL、依赖与索引状态 |

单轮和 SSE 共用问答额度。Redis 可用时跨进程计数，未启用或连接失败时使用本地配额。可通过 `GET /api/health/redis` 检查当前状态。将 `services.rag_service` 和 `services.llm_service` 的日志级别设为 INFO，可查看检索耗时、生成耗时和供应商返回的总 Token 数。

## 回归测试

在已安装基础依赖、语义检索依赖和问答依赖的 `backend` 虚拟环境中安装测试依赖后运行后端测试。测试使用 SQLite 内存库、模拟编码器和模拟模型 HTTP 响应，无需 GPU、本地 MySQL 或真实密钥。

```powershell
python -m pip install -r requirements-test.txt -r requirements-retrieval.txt
python -m unittest discover -s tests -v
```

持久化测试还会创建临时 SQLite 文件，关闭数据库连接并重新登录，验证旧快照和实时库存。前端测试在已安装依赖的 `my-app` 目录执行 `npm test -- --watchAll=false --runInBand`。

## 功能展示

起始页

![首页的馆藏搜索、热门借阅与新书速递](screenshot/1.png)

[查看手机端首页截图](screenshot/landing-mobile.png)。访客可直接在首页按书名或描述搜索，也可点击「馆藏浏览」查看全部图书。点击热门借阅或新书速递中的封面，可以查看简介和可借数量。

### 访客馆藏浏览

在首页选择「馆藏浏览」进入 `/preview/books`。关键词搜索支持按书名、作者、ISBN、类别或出版社查找。也可以用 AI 语义搜索、AI 混合检索或 AI 智能问答。首页提交的搜索词和模式会带入馆藏页。最近主动提交的搜索词按模式和字段保存在当前标签页，可点击「清空历史」移除。

![访客馆藏书架](screenshot/21.png)

分类和可借状态用于筛选当前结果。语义搜索和混合检索默认按相关性展示，选择其他排序方式后只调整当前结果的顺序。「最新入馆」沿用新书接口的图书编号倒序。书架与列表的选择会保存在当前浏览器。

[手机端馆藏](screenshot/catalog-mobile.png) · [列表视图](screenshot/2.png) · [智能问答](screenshot/catalog-qa.png)

点击书名、封面或「详情」查看简介与库存。关闭详情即可继续浏览。借阅和收藏需要登录，已借完的书仍可查看详情。

<details>
<summary>查看图书详情和登录引导</summary>

![图书详情](screenshot/catalog-detail.png)

![访客借阅提示](screenshot/3.png)

</details>

### 访客热门排行

在 `/preview/hotRanking` 切换热门借阅榜、热门收藏榜和新书速递。借阅榜按累计借阅记录、收藏榜按现有收藏记录展示，最多各 10 本。热度条以当前榜单最大值为基准。新书速递展示最近入馆的 3 本图书。可复制当前地址分享所选榜单。

![热门借阅榜](screenshot/22.png)

[手机端排行](screenshot/ranking-mobile.png) · [热门收藏榜](screenshot/ranking-collect.png) · [新书速递](screenshot/ranking-new.png)

### 登录与注册

登录页默认选择「读者登录」。管理员需先切换到「管理员登录」。填写用户名和密码后点击「登录」，页面会弹出安全验证窗口。手机上从底部展开。[查看手机端登录页](screenshot/login-mobile.png)

拖动滑块把拼图移到缺口处，或直接点按缺口中心。使用键盘时，按方向键移动，按住 Shift 可加快移动，按回车确认。验证通过后自动登录。按 Esc 或关闭窗口可以返回修改账号。

![山水书院登录页](screenshot/login.png)

<details>
<summary>查看桌面和手机拼图、表单提示与倒计时</summary>

![桌面端山水拼图](screenshot/login2.png)

![手机端底部验证面板](screenshot/login-captcha-mobile.png)

![必填项提示](screenshot/login3.png)

![连续三次登录失败后的倒计时](screenshot/login4.png)

</details>

**升级现有部署**时，在后端虚拟环境运行 `python -m pip install -r requirements.txt` 安装 Pillow 等依赖，更新静态文件并重启后端。旧版登录客户端需要同步更新。

| 请求 | 用途 |
| --- | --- |
| `POST /login/captcha` | 提交 `username`、`isAdmin` 获取拼图和 `challengeId`，有效期 120 秒。换图可传入上一幅的 `previous` 场景编号。 |
| `POST /login/captcha/verify` | 提交相同身份、`challengeId` 和原图像素坐标 `x`。每道题只验证一次，通过后得到 30 秒内有效的 `captchaToken`。 |
| `POST /login` | 提交相同身份、密码和 `captchaToken`。无论密码是否正确，凭证均只能使用一次。 |

默认单进程模式使用内存保存短期状态。多进程部署需启用共享 Redis，限流与服务故障行为见 [Redis 部署和验证](backend/REDIS.md#行为和故障处理)。

注册页用于创建读者账号。填写用户名、密码、确认密码、电话号码并选择性别，可以点击《读者服务条款》阅读说明。密码强度仅供参考。注册成功后点击「前往登录」，页面会预填用户名。[查看手机端注册页](screenshot/register-mobile.png)

![读者注册页](screenshot/register.png)

### 普通用户部分

| 想完成的操作 | 页面与截图 |
| --- | --- |
| 选书与交流 | [馆藏浏览](#登录后的馆藏浏览) · [热门排行](#登录后的热门排行) · [留言板](#留言板) · [我的收藏](#我的收藏) |
| 借书与还书 | [借阅确认](#借阅确认) · [我的借阅](#我的借阅) · [借阅历史](#借阅历史) · [图书违约](#图书违约) |
| 账号与阅读偏好 | [个人中心](#个人中心) · [个性推荐](#个性推荐) · [访问提示](#访问提示与返回入口) |

留言、收藏和借阅截图使用演示账号及示例记录。点击各节下方的链接可查看操作细节和手机端界面。

#### 登录后的馆藏浏览

登录后进入 `/home/bookList`。顶部导航可直达馆藏浏览、热门排行、我的借阅和我的收藏。点击右上角的账号可查看个人中心、个性推荐、借阅历史、图书违约和留言板，管理员还可进入信息审核和读者管理。

![读者馆藏书架](screenshot/index2.png)

书架和列表均支持关键词、语义和混合检索，也可以向 AI 提问。最近搜索按账号保存在当前标签页，与访客历史分开。选择「全部状态」可切换到「我的收藏」或「当前在借」，继续按分类和排序查看检索结果。实心红心表示已收藏，再次点击即可取消收藏。

[查看列表](screenshot/index.png) · [手机端馆藏](screenshot/reader-mobile.png)

#### 借阅确认

在馆藏或排行榜点击「借阅」，核对书名和应还日期后点击「确认借阅」。每次借出 1 册，按北京时间计算 30 天借期。每个账号最多同时借阅 5 册，同一馆藏编号最多 2 册。

![读者确认借阅《山茶文具店》前核对应还日期](screenshot/loan-confirm.png)

- **再次借阅**　「再借」会生成独立流水，借期从本次借出日重新计算。两册同名图书可以用流水尾号和应还日期区分。网络异常时，请先到「我的借阅」核对结果。
- **等待审核**　提交归还申请后，点击「查看申请」可核对待审书目。待审核的册数仍占用额度，审核通过后才恢复库存。
- **逾期限制**　有逾期未还图书时，借阅窗口会提示「暂时无法借阅」。从窗口进入「图书违约」可核对账单和归还状态。

[手机端确认借阅](screenshot/loan-confirm-mobile.png) · [同一本书的两笔流水](screenshot/loan-copies.png) · [归还待审核](screenshot/loan-pending.png) · [逾期借阅提示](screenshot/loan-blocked.png)

<details>
<summary>借阅请求重试与记录核对</summary>

每次确认借阅发送图书编号 `book_id` 和独立 `request_id`。同一操作重试沿用请求编号。借阅、历史和账单返回同一 `loan_id`。申请和审批使用记录编号、流水号及当前 `version` 核对状态，发生冲突时先刷新列表。

</details>

#### 登录后的热门排行

在 `/home/hotRanking` 切换热门借阅榜、热门收藏榜和新书速递。榜单和详情均可直接借阅或收藏。在借阅榜完成借阅或在收藏榜更改收藏后，当前榜单会重新获取统计数据。可直接打开带 `?tab=collect` 或 `?tab=new` 的地址回到对应榜单。

![读者热门借阅榜](screenshot/index3.png)

[热门收藏榜](screenshot/reader-collect.png) · [新书速递](screenshot/reader-new.png) · [手机端排行](screenshot/reader-ranking-mobile.png)

#### 留言板

从账号菜单打开「留言板」`/home/messageBoard`。在「写留言」里输入读书感想或荐书理由，可添加表情和一张图片。发布前可以预览或移除图片。

![读者留言板上的置顶共读话题、读者回复和留言概览](screenshot/board-overview.png)

切换到「我的留言」可以找回自己发起的讨论。留言可按「最新发布」或「最多点赞」排序，置顶留言始终排在前面。点击「回复」即可在原留言下参与讨论。

[图文留言预览](screenshot/board-compose.png) · [回复共读话题](screenshot/board-reply.png) · [手机端留言板](screenshot/board-mobile.png)

#### 我的收藏

打开「我的收藏」`/home/collectList`，在「书架」和「列表」之间切换。按书名、作者或 ISBN 搜索，再选「可借」「已借完」或「在借」，可以继续按分类筛选、按收藏时间或库存排序。

![我的收藏书架显示可借数量、收藏日期和在借标记](screenshot/collection-overview.png)

点击「批量管理」勾选图书，可导出所选书目或取消收藏。取消收藏不影响借阅记录，提示出现时可点击「撤销」。没有勾选图书时，导出范围为当前筛选的全部结果。

[列表视图](screenshot/collection-list.png) · [按文学分类筛选](screenshot/collection-filter.png) · [批量管理](screenshot/collection-batch.png) · [手机端收藏](screenshot/collection-mobile.png)

#### 我的借阅

在「我的借阅」`/home/borrowList` 点击「3 天内到期」或「已逾期」，可以直接找到需要处理的图书。展开「应还日历」，选择标有册数的日期，即可查看当天要还的书。

![我的借阅概览、临期提醒和每册图书的应还日期](screenshot/loan-overview.png)

单册归还时，点击「申请归还」核对书名和应还日期。一次还多本书时，点击「批量归还」勾选记录，每笔申请归还 1 册。待审核的册数单独显示，不再计入应还日历。

[应还日历](screenshot/loan-calendar.png) · [单册归还确认](screenshot/loan-return.png) · [批量归还](screenshot/loan-batch.png) · [手机端借阅](screenshot/loan-mobile.png)

#### 借阅历史

在「借阅历史」`/home/borrowHistory` 查看累计借阅次数、已归还记录和平均借阅时长。点击月度趋势柱或分类名称，可以筛选下方的阅读足迹。

![借阅历史中的月度借阅趋势、阅读分类分布与阅读足迹](screenshot/history-stats.png)

「时间轴」按借出月份分组，点击未归还记录的「查看在借」可定位到对应流水。「紧凑列表」方便核对多条记录。「导出 CSV」会导出当前筛选的全部结果。

[按月查看时间轴](screenshot/history-timeline.png) · [筛选已归还的文学图书](screenshot/history-filter.png) · [手机端借阅历史](screenshot/history-mobile.png)

#### 图书违约

打开「图书违约」`/home/defaultRecord`，点击「待缴罚金」查看未缴账单，点击「逾期未还」查找还需归还的图书。展开「费用明细」可核对超期天数、册数和金额。

![图书违约概览和归还状态不同的两笔待缴账单](screenshot/fees-overview.png)

新借阅从应还日次日起每册每天计费 1 元。归还申请待审期间暂停新增计费，审核通过后按申请日截止，驳回后按实际日期重算。旧借阅沿用原应还日和 31 天取整规则。

「模拟缴费」只标记该笔账单已缴，不会实际扣款。缴费和还书分别处理，逾期未还的书仍需申请归还。点击「查看借阅」或「查看历史」可以核对对应记录。

[待缴账单与费用明细](screenshot/fees-details.png) · [模拟缴费确认](screenshot/fees-payment.png) · [已缴记录](screenshot/fees-paid.png) · [手机端账单](screenshot/fees-mobile.png)

#### 个人中心

登录后从右上角账号菜单进入「个人中心」`/home/self`。阅读概览中的数字可以直接打开对应列表。「当前在借」统计借阅列表里的在借册数，「累计借阅」按借阅历史记录计次。「即将到期」包含今天至三天后应还的图书，不含已逾期的图书。

![个人中心、座右铭和阅读足迹](screenshot/self.png)

- 「编辑资料」可修改电话号码和个人简介。电话号码默认隐藏，点击眼睛图标即可查看。简介最多 120 字，允许清空。
- 「账号安全」需先验证原密码。新密码不能与原密码相同。操作成功后，当前页面更新登录令牌，其他设备需要重新登录。
- 点击头像可选择 5 MB 以内的 JPG、PNG 或 WebP 图片，调整缩放和位置。只上传裁剪结果，也可以恢复默认首字头像。
- 「添加座右铭」可保存不超过 100 字的寄语。点击书签右侧的垃圾桶可单独删除，单条删除和全部清空都需要确认。
- 阅读偏好根据借阅历史和收藏类别展示，点击「查看个性推荐」可进入推荐页面。

「阅读足迹」按借阅日期统计。选择年份后，点击月份查看对应的借阅日历，点击高亮日期可以筛选当天书目。同一天借阅多本书只算一个借阅日。缺失或无效的日期不计入趋势和年报，仍计入累计借阅。

「年度阅读报告」汇总当年的借阅次数、借阅天数、活跃月份及首末借阅书目。收藏只计入当年加入且仍然保留的图书。升级前没有收藏日期的图书会单独提示，不补填日期。

[手机端个人中心](screenshot/profile-mobile.png) · [编辑资料](screenshot/profile-edit.png) · [修改密码](screenshot/profile-password.png) · [更换头像](screenshot/profile-avatar.png) · [添加座右铭](screenshot/profile-motto.png) · [年度阅读报告](screenshot/profile-year.png)

#### 个性推荐

从个人中心点击「查看个性推荐」，或从账号菜单进入「个性推荐」`/home/userProfile`。

![个性推荐的阅读画像、类别分析和推荐书架](screenshot/recommendations.png)

- 「我的阅读画像」按借阅历史和当前收藏的记录数排列类别，展示前三类。借阅或收藏后，点击「重新生成」更新画像和书架。
- 「阅读类别分布」默认显示前五类，可展开查看全部。次数和占比按全部有效类别计算，同一本书的借阅和收藏分别计数。词云显示最多九个类别，字号随记录数增大。
- 「为你推荐」从偏好类别中各随机选一本书。点击「换一批」只更新书架，可能遇到相同书目。加载失败时仍可查看原书单。
- 点击书卡可查看详情、收藏或确认借阅。还没有记录时，可先从馆藏或热门排行选择一本喜欢的书。

[手机端个性推荐](screenshot/recommendations-mobile.png) · [首次使用引导](screenshot/recommendations-start.png)

### 管理员部分

在登录页切换到「管理员登录」，登录后进入「数据概览」。在读者端也可以打开头像菜单，选择「管理中心」。

| 想完成的操作 | 页面与截图 |
| --- | --- |
| 查看馆务与读者记录 | [数据概览](#数据概览) · [读者管理](#读者管理) |
| 维护图书与库存 | [馆藏管理](#馆藏管理) · [库存管理](#库存管理) · [信息审核](#信息审核) |
| 跟进借阅与留言 | [逾期管理](#逾期管理) · [留言管理](#留言管理) |
| 检查系统与追溯操作 | [索引监控](#索引监控) · [操作日志](#操作日志) |

截图中的账号和业务记录均为示例。右上角标有「模拟数据 · 只读」的页面展示 500 名模拟读者的快照。录入图书、调整库存或发送催还通知前，请切回「日常馆藏」。模拟数据的生成方法见[模拟库存与读者行为](#模拟库存与读者行为)。

#### 数据概览

切换 6 个月或 12 个月查看借还趋势。在「热门图书」中切换借阅榜和收藏榜，点击书名可查看该版本的明细。点击「借阅状态」下的条目可查看对应的读者。

![数据概览中的借还趋势、读者活跃度、借阅榜和借阅状态](screenshot/admin-overview.png)

[收藏榜前十名](screenshot/admin-top-saved.png) · [日常馆藏与读者性别分布](screenshot/admin-daily.png) · [手机端数据概览](screenshot/admin-mobile.png)

#### 馆藏管理

按书名、作者、ISBN 或出版社搜索，结合分类和库存筛选书目。点击「详情」核对版本和借阅情况，或在列表中编辑、删除和导出图书。

![馆藏目录中的图书封面、ISBN、可借库存及管理操作](screenshot/admin-catalog.png)

- 单本录入时，填写[新增图书](screenshot/admin-book-add.png)表单并提交，待[信息审核](#信息审核)通过后入馆。已有书目可查看[图书详情](screenshot/admin-book-detail.png)或[编辑图书](screenshot/admin-book-edit.png)。
- [批量导入](screenshot/admin-import.png)支持 Excel、CSV 和 JSON，可附带封面 ZIP。先查看[逐条校验结果](screenshot/admin-import-preview.png)，核对同名书的版本。确认后，符合条件的书目直接入馆。

#### 库存管理

点击「偏低」或「缺货」筛选需要补充的书目。核对可借、在借和归还待审册数后，点击[调整库存](screenshot/admin-stock-adjust.png)选择原因并预览变动。已提交的变动可在「调整记录」中查询。

![库存预警列表中的实有册数、可借册数、在借册数和归还待审册数](screenshot/admin-stock.png)

#### 逾期管理

按到期时间或逾期天数筛选借阅。可单笔催还，也可勾选多笔后打开[批量催还确认窗口](screenshot/admin-reminder.png)，核对读者和书名后再发送。每笔借阅每天最多提醒一次，可在「催还记录」查看已读状态。

![逾期管理中的到期分组、应还日期、逾期天数和催还入口](screenshot/admin-overdue.png)

#### 读者管理

在「读者名册」中按读者名或借阅状态筛选。点击「查看详情」可查看阅读偏好、借阅记录、当前收藏和最近动态。切换到「日常馆藏」后可编辑读者资料。读者还有未归还或归还待审的图书时，不能删除其账号。

![读者名册中的主要偏好、借阅与收藏数量、未归还册数和最近借阅日期](screenshot/admin-readers.png)

[读者详情](screenshot/admin-reader-detail.png) · [借阅明细](screenshot/admin-reader-loans.png) · [收藏明细](screenshot/admin-reader-saved.png)

#### 信息审核

在「新书入馆审核」中点击[查看并审核](screenshot/admin-new-review.png)，核对 ISBN、书目信息和库存后通过或驳回。处理下方的归还申请时，按借阅流水核对归还数量、超期天数和缴费情况。通过后系统更新库存。

![信息审核页上方的新书入馆申请和下方的归还申请](screenshot/admin-review.png)

#### 索引监控

对照可检索书目总数，查看向量索引和 BM25 索引的覆盖情况。点击「检查索引」会保留一次校验结果，检查、同步和重建的耗时与结果可在「维护历史」中查看。

![向量索引和 BM25 索引的覆盖率、同步任务及维护历史](screenshot/admin-index.png)

#### 操作日志

按操作人、业务类型、操作结果和日期筛选记录。打开[操作详情](screenshot/admin-log-detail.png)，可逐项对比图书分类、可借库存等字段修改前后的值。

![馆务操作日志中的筛选条件、操作对象、结果和详情入口](screenshot/admin-logs.png)

#### 留言管理

点击「返回读者端」，从头像菜单进入「留言板」。打开留言右上角的「⋮」菜单，可置顶、取消置顶或删除留言。要单独删除一条回复，点击该回复右侧的「删除」。

![读者留言板中已置顶留言的管理菜单和各条回复的删除入口](screenshot/admin-board.png)

### 访问提示与返回入口

| 访问场景 | 页面提示与操作 |
| --- | --- |
| 未登录时打开「我的借阅」等读者页面 | [请先登录](screenshot/access-sign-in.png)，点击「前往登录」进入登录页。 |
| 使用读者账号进入管理中心 | [需要管理员权限](screenshot/access-reader.png)，点击「返回馆藏」继续浏览图书。 |
| 打开的地址不存在 | [404 页面不存在](screenshot/access-404.png)，点击「前往主页」返回首页。 |

## 赞赏与支持

![](other/rewardqrcode.png)

## 参考资料

- https://ant.design/components/overview-cn
- https://fullstackopen.com/zh/#course-contents
- https://reactrouter.com/en/main/start/overview
- https://github.com/JeffDing99/books
- https://github.com/zhanghuanhao/LibrarySystem
- https://github.com/lyric777/Book-Management-System
- https://github.com/plusmultiply0/db-big-assignment
- https://charts.ant.design/zh/examples/gallery

