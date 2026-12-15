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

```powershell
python -m scripts.evaluate_retrieval --device cuda
$env:OMP_NUM_THREADS="4"
$env:MKL_NUM_THREADS="4"
python -m scripts.evaluate_retrieval --device cpu
python -m scripts.benchmark_hybrid_cache
```

可选 `--mode bm25|vector|hybrid|rerank` 单独评测，省略时依次运行四种方案。`--limit 5` 仅适合快速检查。评测无云端调用，关闭共享缓存，预热后计时，包含读取 MySQL，不包含 HTTP。Redis 专项测试需要本地 Redis，用随机前缀比对 60 条查询在未命中、命中、4 线程命中时的书号及顺序，结束后清理临时键。

[评测集](evaluation/retrieval_queries.json) 包含 12 条书名、12 条作者、12 条分类和 24 条描述性问题，人工指定相关书号。每条问题使用二元相关性，计算前五名召回比例、首个相关结果的倒数排名和归一化折损累计增益，再对问题取平均。P95 按延迟排序取第 57 条。脚本会核对 77 本正式书目的编号、文本摘要和两个索引，出现检索降级时不报告该方案的成绩。更换馆藏后请先重新标注相关书号并重建索引，再用 `scripts.evaluate_retrieval.catalog_version(load_books())` 的结果更新 `evaluation/catalog.sha256`。

### 2026-12-14 实测

下表比较原始检索排序，不含页面和问答的分类筛选。设备为 NVIDIA GeForce GTX 1050 Ti，CPU 复测使用 4 个计算线程。两次运行的质量指标在四位小数上相同。BM25 在两次运行中都仅使用 CPU。重排时进程的 GPU 张量峰值约为 1,180 MiB。

| 方法 | Recall@5 | MRR@5 | NDCG@5 | GPU 轮 P95（毫秒） | CPU 轮 P95（毫秒） |
|---|---:|---:|---:|---:|---:|
| BM25 | 0.9342 | 0.9097 | 0.9131 | 6.72 | 14.94 |
| 向量 | 0.9275 | 0.9639 | 0.9225 | 25.60 | 49.11 |
| 混合 RRF | 0.9725 | 0.9639 | 0.9582 | 18.10 | 58.72 |
| 混合后重排 | 0.9892 | 0.9917 | 0.9807 | 1269.19 | 7565.54 |

本地示例配置采用混合检索，重排按需启用。相对纯向量，混合检索的 Recall@5 提高 4.50 个百分点。重排再提高 1.67 个百分点，但 GPU 轮 P95 超过 1 秒。样本来自本馆，题量有限，两次运行期间机器负载也不同，延迟只供本机参考。详见 [本次结果](evaluation/results.json)。

启用 Redis 后，混合检索专项测试的单线程未命中 P95 为 35.70 毫秒，命中后为 22.28 毫秒，4 线程并发命中为 72.65 毫秒。三轮的书号和顺序完全一致。缓存命中仍需查询 MySQL。该测试与上面的离线对比独立运行。
