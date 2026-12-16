# 中文混合检索

## 在本机启用

所有命令都在 `backend` 目录的项目虚拟环境中运行。先完成 [MySQL 和语义模型配置](../README.md#图书语义检索)。已经有数据的库无需再次执行 `flask build`。

```powershell
python -m pip install -r requirements-ai.txt -r requirements-retrieval.txt
python -m scripts.rebuild_indexes --dry-run
python -m scripts.rebuild_indexes
python -m scripts.check_indexes
```

把 [retrieval.env.example](retrieval.env.example) 中缺少的配置补到 `.env`，保留原有数据库、Redis 与问答配置。需要重排时单独执行 `python -m scripts.download_reranker`。脚本下载固定版本的 BAAI/bge-reranker-base，约 1.1 GB，校验五个文件的 SHA256。服务使用本地 safetensors 权重，首次重排会加载模型。仅检索不需要大模型 API Key。

```powershell
python -m uvicorn main:app --host 127.0.0.1 --port 5000
```

### 查询与返回

```powershell
$q = [uri]::EscapeDataString("东野圭吾的推理小说")
Invoke-RestMethod "http://127.0.0.1:5000/api/books/hybrid-search?q=$q&top_k=5" |
    Select-Object key,name,author,number,bm25_score,vector_score,rrf_score,reranker_score
```

- `q` 必填，长度 1 至 200，不能全为空白。`top_k` 范围 1 至 50，默认 5。前端点击搜索或按回车才触发推理。
- 数组使用现有书目字段和书号 `key`，按最终排名返回。两路原始分分别是 BM25 和余弦相似度。融合分为各路 `权重 / (K + 名次)` 之和，名次从 1 开始，按书号去重。重排分是模型原始输出。未参与的分数为空。融合和重排分均不表示百分比。
- 输入“推理小说”“理财类”等明确条件时，在融合候选中按本馆分类筛选后再取前 K 本，因此可能少于请求条数。紧邻分类的日本、美国、英国、德国、法国还会匹配作者字段中的方括号地区标记。未标注地区的作者可能被漏掉。用书名号指定标题时跳过该筛选。
- 没有候选时返回空数组。请求不合法返回 422，数据库故障或两路同时不可用返回 503。一路故障时保留另一路，重排失败时保留融合排名。问答中的库存、价格和书目事实仍优先查询 MySQL。只有向量分参与 `RAG_MIN_SCORE` 判断，关键词证据会另行核对。
- `HYBRID_SEARCH_ENABLED` 控制问答推荐。未配置时沿用语义检索。显式调用混合搜索接口无需打开问答开关。SSE 与单轮共用检索，换一批时扩大召回并剔除已推荐的书。

## 参数和运维

| 环境变量 | 建议值 | 说明 |
|---|---|---|
| HYBRID_SEARCH_ENABLED | true | 单轮和多轮推荐使用混合检索 |
| HYBRID_BM25_TOP_K / HYBRID_VECTOR_TOP_K | 20 / 20 | 两路候选数 |
| HYBRID_FUSION_TOP_K / HYBRID_RRF_K | 15 / 60 | 融合候选数与排名平滑常数 |
| BM25_WEIGHT / VECTOR_WEIGHT | 1 / 1 | 融合权重，均须大于零 |
| RERANKER_ENABLED | false | 启用前下载模型 |
| RERANKER_MODEL | BAAI/bge-reranker-base | 当前支持的模型，版本固定在 retrieval/config.py |
| RERANKER_DEVICE | auto | 自动优先 CUDA，不可用或运行失败后重试 CPU。手动指定 cpu 或 cuda 固定设备 |
| RERANKER_BATCH_SIZE / RERANKER_MAX_LENGTH | 2 / 256 | 每批文档数与查询和文档的合计 token 上限 |
| RERANKER_TOP_K | 5 | 服务未显式指定数量时的默认值，不能超过融合候选数 |
| HYBRID_CACHE_ENABLED / HYBRID_CACHE_TTL | true / 600 | 还需启用 Redis，过期时间以秒计 |

问答和 API 显式指定返回条数时覆盖服务默认值。请求数量大于候选窗口时相应扩展窗口。修改环境变量后重启服务。显存有限时建议使用单进程，向量模型用独立的 `EMBEDDING_DEVICE` 选择设备。

## 馆藏自动同步

MySQL 部署默认跟随 `HYBRID_SEARCH_ENABLED`，SQLite 默认关闭。可在 `.env` 显式设置 `INDEX_AUTO_SYNC=true` 或 `false` 后重启服务。自动同步需要安装上面的两组依赖。独立测试库请同时设置专用的 `EMBEDDING_INDEX_PATH` 和 `BM25_INDEX_PATH`，相对路径从 `backend` 算起。

- 正式图书新增、审核通过、下架，以及书名、作者、分类、出版社、简介变更，在最外层事务提交后触发。待审、驳回、事务回滚、库存、价格和出版日期变更不触发。
- Web 请求只发出通知。后台线程合并约 0.6 秒内的提交，复用语义检索模型，遇到新提交通知会继续下一轮。首次加载模型和大批量导入可能需要更长时间。期间关键词检索读取当前数据库，智能检索会跳过已删除或文本摘要不符的候选。
- 启动统一后端时会检查并补齐遗漏。任务失败会记录日志，并从 5 秒开始退避重试，最长间隔 5 分钟。程序外直接执行的 SQL 不发送通知，可手动运行下方同步命令。
- `flask import-books` 和 `flask build` 在实际新增书目后统一同步一次，命令等待同步完成。预检或跳过重复书目不会自动同步。显式传入 `--with-indexes` 可强制执行检查和同步。

BM25 对书名、作者、分类、出版社、简介分别按 4、3、2、1、1 次计词，使用 jieba 搜索模式和正值 IDF。默认复用未变更书目的分词和向量，移除已删除的书目并按当前馆藏重新计算 BM25 统计量。

## 手动检查和恢复

| 命令 | 用途 |
| --- | --- |
| `python -m scripts.check_indexes` | 只读核对正式书目的编号和文本摘要，报告缺失、过期、多余的编号及空文本数。退出码 0 表示一致，1 表示需要同步，2 表示命令执行异常。 |
| `python -m scripts.rebuild_indexes --dry-run` | 预览需要编码、复用和移除的向量数量及 BM25 是否要更新。不会加载向量模型或写入索引。 |
| `python -m scripts.rebuild_indexes` | 复用未变化的向量，按需重建 BM25。两份均已同步时跳过写入。 |
| `python -m scripts.rebuild_indexes --rebuild` | 更换模型、替换权重或修复损坏的向量索引时全量构建，可加 `--dry-run` 预览。 |

首次初始化可用 `flask build --with-indexes`，也可和 `--with-readers` 同用。索引在数据库提交后构建。构建失败时，修复问题后单独执行同步命令即可。不同数据库应使用独立的索引目录，避免测试库覆盖正式索引。

统一维护命令与后台任务共享文件锁，先写临时文件，读回校验并复核正式馆藏。手动同步按时间戳保留备份，自动同步只在 BM25 索引旁的 `backups/auto/` 保留上一个版本。每份文件单独替换，第二份替换失败会尝试回滚第一份。旧的单索引构建脚本不使用这把锁，请避免并发运行。下次检索自动读取新版本，无需清空 Redis。默认模型、索引和备份目录均已由 Git 忽略。

[Redis](REDIS.md) 使用独立的 `hybrid` 键，包含查询、数量、配置、两份索引版本、模型版本和书目摘要的哈希。缓存只存书号及排名分数，每次请求从 MySQL 读取正式书目和库存。切换权重、模型或索引后旧键自然过期。故障降级的结果不写入混合缓存，Redis 不可用时直接检索。下层向量排名缓存使用独立的 Redis 配置。

## 复测

在 `backend` 目录、项目虚拟环境中执行以下命令。本次使用 CUDA，如只使用 CPU，将 `--device cuda` 改为 `--device cpu`。

```powershell
python -m scripts.check_indexes
$env:OMP_NUM_THREADS="4"
$env:MKL_NUM_THREADS="4"
python -m scripts.evaluate_retrieval --device cuda --output evaluation/results.json
python -m scripts.benchmark_hybrid_cache
```

`--mode bm25|vector|hybrid|rerank` 可单测一种方案，`--limit 5` 可快速检查前五条。局部复测时省略 `--output` 或另存文件，保留完整报告。每种方案单独预热一次，计时包含 MySQL 读取，排除 HTTP、共享缓存和对话模型调用。脚本校验馆藏指纹和所用索引的逐书摘要，遇到书目变化或检索降级会停止，不生成新的汇总文件。

### 馆藏与标注

[评测集](evaluation/retrieval_queries.json) 对应 [840 种正式馆藏](evaluation/catalog.sha256)。前 60 条沿用原问题，复核后为其中 24 条补充相关书目，另增 84 条问题。共 144 条查询、1,251 个相关性标注，覆盖 31 个分类。每种图书至少作为一条分类题的相关结果出现。馆藏覆盖与单书检索的测试范围有区别。

| 类型 | 数量 | 标注方法 |
|---|---:|---|
| 书名 | 24 | 核对书名、别名、版次和分卷。指定上下册时均计入，指定一卷时只标该卷。 |
| 作者 | 24 | 按作者栏匹配，计入署名合著。问题限定了分类时再取交集。例如刘慈欣的科幻作品含 4、16、160、169，排除合著随笔集 290。 |
| 分类 | 32 | 每个正式分类各一条，列出该分类全部书号。另有一条日本推理小说题，按推理类作者逐一核对，包括缺少国别前缀的译著。 |
| 描述 | 64 | 根据书名、作者和简介判断情节、人物或主题是否直接符合问题，允许跨分类和多个答案。例如小米创业史包括《小米创业思考》和《一往无前》。 |

标注先于本轮排名固定，检索结果不参与生成答案。按答案书号另分三组。39 条仅含初始书目（1–77），71 条仅含新增书目（78–840），34 条横跨两批。分组只用于统计，所有查询都在完整馆藏中检索。

每题采用二元相关性，取前五名，重复书号仅首次得分。Hit@5 表示至少找到一本相关书的查询比例，Recall@5 按相关书总数计算，MRR@5 取首个命中的倒数排名，NDCG@5 衡量靠前位置的相关性。指标均先逐题计算再取平均。32 条题目的相关书超过 5 本，因此全组 Recall@5 理论上限为 **0.8627**，即逐题 `min(1, 5 / 相关书数)` 的均值。延迟 P95 按升序取第 137 条。

### 2026-12-16 实测

BM25 在 CPU 上运行，向量和重排使用 NVIDIA GeForce GTX 1050 Ti。两路各召回 20 本，等权 RRF（K=60）保留 15 本，重排批大小为 2，最大长度 256。重排时 GPU 张量峰值 1,180 MiB。对比的是原始排序，关闭了页面和问答层的分类筛选。不同批次的问题与答案集合不同，旧版 77 种馆藏的分数不能直接用于判断升降。

| 方案 | 前五命中数 | Hit@5 | Recall@5 | MRR@5 | NDCG@5 | P95（毫秒） |
|---|---:|---:|---:|---:|---:|---:|
| BM25 | 132/144 | 0.9167 | 0.7477 | 0.8579 | 0.8471 | 45.26 |
| 向量 | 135/144 | 0.9375 | 0.7400 | 0.8538 | 0.8020 | 58.92 |
| 混合 RRF | 141/144 | 0.9792 | 0.7914 | 0.9074 | 0.8763 | 75.61 |
| 混合后重排 | 142/144 | 0.9861 | 0.8091 | 0.9516 | 0.9281 | 1314.29 |

仅含新增书目的 71 条查询中，混合检索与重排均命中 70 条，NDCG@5 分别为 0.8940 和 0.9451。混合检索的分类题 NDCG@5 为 0.6875，低于书名、作者和描述题。重排找回了动物小说题，但两种方案都没在前五名找到抱错孩子的日本小说《如父如子》和童书《银河铁道之夜》。[完整报告](evaluation/results.json) 保留各方案的题型分项、答案分组和漏检问题。延迟仅供本机参考。

### 网页接口和缓存复核

在本机 5000 端口逐条调用 `GET /api/books/hybrid-search`，传入评测集中的 `query` 作为 `q`，固定 `top_k=5`，按返回的 `key` 计分。保留页面的分类筛选，关闭重排。实际接口命中 141/144，Recall@5 为 0.8179，MRR@5 为 0.9300，NDCG@5 为 0.9204。分类题 NDCG@5 从原始排序的 0.6875 提高到 0.8764，但《如父如子》、动物小说和童书三题仍未命中。仅含新增书目的问题命中 70/71。该结果单列，未混入上表的原始排名。

独立的 Redis 专项测试沿用页面的分类筛选，关闭重排。相同 144 条问题在单线程未命中、单线程命中、4 线程命中时的 P95 分别为 108.10、58.06、436.96 毫秒，三轮返回的书号和顺序一致。该脚本仅连接本地 Redis，使用随机前缀并清理临时键。

### 馆藏变化后的更新

1. 用 `python -m scripts.check_indexes` 检查两份索引，需要同步时运行 `python -m scripts.rebuild_indexes`。库存变化不影响文本指纹。
2. 复核变化的书目、全部相关作者与分类，以及可能新增答案的描述题。按实际书号更新 `evaluation/retrieval_queries.json`，书号分配方式改变时同步复核分组边界。
3. 确认答案后，用 `scripts.evaluate_retrieval.catalog_version(load_books())` 计算新指纹并更新 `evaluation/catalog.sha256`。重新运行完整评测，更新汇总文件和上表。
4. 运行 `python -m unittest discover -s tests -p "test_retrieval_eval.py"`。测试从仓库种子数据构建内存 SQLite 馆藏，核对书号、正文、标注覆盖和报告指纹。正式快照变化时同时更新种子与测试预期。
