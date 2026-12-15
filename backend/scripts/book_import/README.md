# 馆藏增补预览

## 恢复随仓库提供的馆藏

当前版本已包含 `backend/data/book_import/books.json` 和对应的 763 张 `backend/pics/<ISBN>.jpg`。在 `backend` 目录配置好数据库和虚拟环境后，空库依次执行 `python -m flask --app libraryms initdb` 和 `python -m flask --app libraryms build`。已有库请用文末的增量导入命令。导入预置借阅记录后按[借阅流水升级说明](../../../README.md#借阅流水升级)核对并迁移旧记录。

其他设备可以直接使用这份正式书目。下面的预览和导出步骤仅用于准备新批次，需要额外的本地原始材料。`--install` 会更新正式书目文件，执行前请先检查预览并保留上一个版本。

## 从本地原始材料生成预览

在 `backend` 目录运行以下命令，从已有本地快照重新生成预览。仅用 Python 标准库，不连接网络或数据库。

```powershell
.\lmsenv\Scripts\python.exe -m scripts.book_import.preview
.\lmsenv\Scripts\python.exe -m unittest discover -s tests -p test_book_import_preview.py
```

默认目录 `backend/data/book_import/` 只跟踪正式的 `books.json`。也可使用 `--dir` 指定包含下列输入的私有目录。重新运行会覆盖该目录下的同名报告。

| 输入 | 内容 |
| --- | --- |
| `selection.json` | `counts` 包含 shelf、directory、intersection、rankExtra、unique。`books` 中每个对象有唯一字符串 id、title、author，可选 subjects（字符串数组）、category、date、isbn。源书号用于合并同一来源的重复项，不写入报告。 |
| `catalog.json` | bookitem、booknewitem 两个数组，每项含 bid、name、author、isbn、type。只需正式和待审书目快照。 |
| `decisions.json`（可选） | 用源书号索引的复核决定。title、author、category 修正展示，work、writer 仅用于同作品比对。hold 暂缓纳入，note 说明原因。复核决定只适用于对应来源和版本的快照。 |
| `wenzhou.zip`（可选） | [温州市图书馆开放书目 CSV](https://data.wenzhou.gov.cn/jdop_front/detail/data.do?iid=12476)。公开压缩包只涵盖部分记录。 |

`preview.html` 可直接离线打开，支持查询、筛选、导出。`preview.csv` 和 `preview.json` 保留全部判定，`candidates.csv` 仅列新增候选。所有文件都留在本地，勿提交个人书目。

## 判断规则

1. 同一来源按书号合并后再输入。目录与书架包含的书都纳入比对，不用进度、笔记内容、完成标记或时长。
2. 优先检查正式馆藏和待审书目。已知书号按 ISBN-10/13 校验并统一为 ISBN-13。其他条目按规范化题名和作者比对。不同作者的同名条目单列，避免原系统按书名关联借阅时出现歧义。
3. 同作品不同副题或版本可在复核文件中指定同一作品键。分册、续篇通常保留。批内同书优先保留有分类、日期的条目。源题名保留在报告中供复查。
4. 只对候选按规范化题名和著者查找纸书线索。排除已占用的 ISBN、套装价格和多个候选共用的书号。题名、著者一致仍可能对应不同版本，需核准出版社、出版年、译者、册次与价格。
5. 预览不写入馆藏、个人行为表或检索索引。正式入库需使用适合公开展示和检索的独立书目数据，复查最新正式及待审馆藏，单独确定库存。不要把私人选书清单或匹配线索直接作为导入文件。

## 准备本地初始化文件

在 `backend` 目录使用项目虚拟环境运行。第一条命令只检查，第二条才保存 JSON 和封面。两条命令均离线运行，不连接业务库。

```powershell
.\lmsenv\Scripts\python.exe -m scripts.book_import.export
.\lmsenv\Scripts\python.exe -m scripts.book_import.export --install
.\lmsenv\Scripts\python.exe -m unittest discover -s tests -p 'test_book_import*.py'
```

初始化时只读 `data/book_import/books.json`。文件是 UTF-8 JSON 数组，每项对应一条 `bookitem`，主键由数据库生成。

| 字段 | 含义 |
| --- | --- |
| `name`、`author`、`publish` | 书名、作者、出版方 |
| `isbn` | 13 位字符串，与 `pics/<isbn>.jpg` 对应 |
| `price` | 以元计的两位小数字符串。优先保留平台标价，另行核实的纸书定价见清单 |
| `number` | 初始可借册数。全新记录默认为 0，演示环境可以生成模拟库存 |
| `type`、`intro`、`pubdate` | 类别、简介、出版日期。按来源保留年、年月或年月日 |

`books_manifest.json` 按 ISBN 列出封面文件名、SHA-256、书目和价格来源、版本、译者、平台汇总评分及已合并的分卷名。部分电子书采用对应纸书的 ISBN，图像保留电子版封面，整套书使用首卷封面。

`books_pending.json` 保存未单独导出的书目和原因，包括已合并的分卷、缺少可核实 ISBN 的记录和待审冲突。不要把这个文件或清单一同初始化。

### 模拟库存

在 `backend` 下运行 `python -m scripts.book_import.export --simulate-stock` 可预览初始总册数。附加 `--install` 会将模拟册数写入本地 `books.json`。不带模拟参数重新导出时，按 ISBN 和书名保留已经设定的初始册数。该操作不改数据库。

用平台的汇总评价人数粗略估计需求，档内由 ISBN 的固定哈希确定具体数值。没有评价数据的书使用最低档。该数值只适用于演示。

| 评价人数 | 模拟册数 | 本批书种 | 本批册数 |
| --- | --- | --- | --- |
| 少于 500 或缺失 | 2–4 | 193 | 582 |
| 500–4,999 | 5–8 | 333 | 2,173 |
| 5,000–19,999 | 9–14 | 171 | 2,008 |
| 20,000 及以上 | 15–24 | 66 | 1,275 |
| 合计 | | 763 | 6,038 |

本批模拟库存已单独应用到本机新增的 763 条零库存记录。后续 `build` 和 `import-books` 仅对新书使用初始册数，重复导入不会补回已借出的书。后续模拟借阅需按[用户行为生成方案](../reader_simulation/PLAN.md)计算实际余量。

导出使用同一批次的 `preview.json`、`catalog.json`、`metadata/<序号>.json` 和 `artwork/<序号>.img`。可用 `editions.json` 按序号记录原始书名及人工核实的书号、出版方和来源等。换批时需重新核对序号和来源。工具校验书号、字段、重复项与 JPEG 内容，重复执行保留内容一致的图片，遇到不同内容的同名图片会暂缓该条记录。

原始选书清单、复核记录、元数据、报告及备份仅供本地使用。请保留私有目录，后续新增书目和封面在提交、发布或用于 AI 索引前需核对来源及授权范围。详见[微信读书 API 使用许可及服务协议](https://weread.qq.com/policy?type=api_agreement)。

## 写入本地数据库

在 `backend` 目录确认本机 `.env` 的 `DATABASE_URL` 指向目标库。已有数据时用以下命令预检和追加。

```powershell
.\lmsenv\Scripts\python.exe -m flask --app libraryms import-books --dry-run
.\lmsenv\Scripts\python.exe -m flask --app libraryms import-books
```

命令只读取 `books.json` 和 `pics/<ISBN>.jpg`。每次与实时的正式、待审书目及本批先前记录核对。相同书号或规范化书名只保留第一条，既有信息和库存不变。字段、书号、封面检查失败时会报告位置，整批不写入。数据库写入用同一事务，失败回滚。

全新空库先用 `flask initdb` 建表，再运行 `flask build`。该命令在空库创建原有示例数据，然后自动追加本机的 `books.json`。文件不存在时仍支持原来的示例初始化。已有业务记录时会跳过整批示例数据。使用 `flask build --skip-extra-books` 可跳过本地增补文件。
