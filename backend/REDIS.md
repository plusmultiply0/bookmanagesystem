# Redis 部署和验证

项目用 MySQL 持久化账号问答，用 Redis 共享访客历史、近期问答缓存、检索排序、限流额度与会话锁。Redis 服务可选。升级后即使关闭 Redis，也需要安装 [Python 依赖](requirements.txt)。

## 在 Windows 本机启用

以下命令使用 PowerShell。先启动 Docker Desktop，在项目根目录检查现有容器。

```powershell
docker ps -a --filter "name=book-redis"
```

- 已有手动创建的 `book-redis` 时，直接复用。若已停止，执行 `docker start book-redis`。不要再启动同名 Compose 服务。
- 新环境可在仓库根目录执行 `docker compose up -d redis`，再执行 `docker compose ps`。只在本机回环地址发布 6379 端口。Redis 8 的 AOF 写入 `book-redis-data` 卷。
- 运行 `docker exec book-redis redis-cli ping`，应返回 `PONG`。用 `docker compose stop redis` 停止 Compose 服务，或用 `docker stop book-redis` 停止手动容器。保留已有数据卷。

在已有后端虚拟环境中更新依赖，把 [Redis 配置示例](redis.env.example) 中缺失的项合并到 `backend/.env`，保留 MySQL、JWT、向量和模型配置。首次部署仍需完成[项目初始化](../README.md)，包括 MySQL 及语义索引准备。

```powershell
Set-Location backend
.\lmsenv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m flask --app libraryms init-chat-db
python -m uvicorn main:app --host 127.0.0.1 --port 5000 --workers 1
```

修改配置后重启后端。另开终端验证服务。

```powershell
Invoke-RestMethod 'http://127.0.0.1:5000/api/health'
Invoke-RestMethod 'http://127.0.0.1:5000/api/health/redis'
```

| Redis 检查结果 | HTTP | 处理方式 |
| --- | --- | --- |
| `ok` | 200 | 已收到 PING 响应，`latency_ms` 为本次连接检查耗时 |
| `disabled` | 200 | 未启用，检查 `REDIS_ENABLED` |
| `invalid_config` | 503 | 检查端口、超时、TTL、连接数与前缀后重启 |
| `degraded` | 503 | 检查容器、网络和密码，失败后 5 秒内跳过重连，之后下次访问自动重试 |

主健康检查独立于 Redis。单次 PING 只能验证连接。完整功能可用下面的联调测试检查。

## 参数与部署边界

| 参数 | 默认值 | 作用 |
| --- | --- | --- |
| `REDIS_ENABLED` | `false` | 示例中显式开启。关闭时还原进程内访客会话、限流与互斥 |
| `REDIS_HOST`、`REDIS_PORT`、`REDIS_DB` | `127.0.0.1`、`6379`、`0` | 后端从 Windows 宿主机连接 Redis |
| `REDIS_PASSWORD` | 空 | 仅供客户端认证，修改该值不会为容器设置密码。示例仅供本机开发 |
| `REDIS_MAX_CONNECTIONS` | 20 | 每个后端进程的连接池上限 |
| `REDIS_SOCKET_TIMEOUT` | 5 秒 | 命令超时，连接超时最多 1 秒 |
| `REDIS_CACHE_TTL` | 600 秒 | 排序和历史页缓存有效期 |
| `REDIS_SESSION_TTL` | 1800 秒 | Redis 访客会话闲置有效期。本地临时会话仍使用 `CHAT_SESSION_TTL` |
| `REDIS_KEY_PREFIX` | `bookms:v1` | 同一部署的进程使用同一前缀。不同项目或测试环境应分开 |
| `REDIS_LEASE_TTL` | 60 秒 | 并发名额及写锁每隔三分之一租期续租，异常退出后有限期回收 |

建议使用单实例 Redis 8，需支持 Lua、排序集合与哈希字段过期。多键脚本按单实例设计。Redis 包含问题、回答与引用快照，AOF 和备份也可能包含这些内容。将端口限制在受信任环境内，避免在日志或 Git 中保存密码或会话凭证。

同一部署的多个 Uvicorn 进程需共享 MySQL、稳定的 JWT 签名密钥、Redis 实例、库编号、前缀和聊天配置。每个进程仍会独立加载向量模型，单 GPU 建议先使用一个进程。Redis 故障或主动关闭时，临时会话与限流只能在各自进程内生效。

## 行为和故障处理

- **登录拼图**在关闭 Redis 时使用单进程内存。启用 Redis 后，题目和凭证绑定用户名及登录身份，通过 `GETDEL` 一次性取用。Redis 配置无效或服务不可用时，登录接口返回 503，恢复后可重新取题。
- **登录限流**按客户端地址对取题、验题和登录分别计数。每 60 秒最多取题 30 次、验题 60 次、登录 60 次。相同地址、用户名和身份在 5 分钟窗口内连续 3 次密码验证失败，从第 3 次失败起暂停 30 秒。成功登录后清除该组合的失败次数。触发限制返回 429 和 `Retry-After`，前端按服务端给出的秒数提示。

- **访客**默认保存最近 5 轮，读取和成功写入都会刷新闲置时间。容量由 `CHAT_MAX_SESSIONS` 控制，满载时移除最久未访问的会话。重启后端后，未过期的共享会话可凭原访客凭证继续访问。会话过期、删除或内容已被更新时，迟到请求不能覆盖它。
- **账号**仅缓存默认最新页和生成所需的近期窗口。命中时仍检查 MySQL 中的归属、有效期和版本。翻页和会话列表直接查库。保存、改名、删除和清空后使相关缓存失效。即使缓存清理失败，旧版本也无法作为当前历史返回。
- **检索**缓存模型与向量索引对应的完整排序，键由索引指纹和查询摘要构成。不同返回条数可复用同一排序。每次从正式书目读取库存与价格，跳过下架和文本已变更的书。重建索引后根据内容自动更换缓存键，旧键到期回收。不会复用生成模型的最终回答。
- **限流**单轮和 SSE 共用每个客户端地址 60 秒最多 10 次的滑动窗口，整个部署同时最多 2 个问答。触发时返回 429 与 `Retry-After`。同一会话冲突返回 409。释放锁时校验随机令牌，避免过期写入者释放后来者的锁。
- **故障**Redis 不可用时跳过缓存，账号仍由 MySQL 校验版本。新访客会话可在本进程临时保存，已共享的会话暂停读写并返回 503。生成期间已获取的租约若失效，本轮不会报告保存成功。故障期间创建的本地会话在恢复后仍归原进程，不自动合并。调用方可在重试前读取历史核对。

## 回归测试与耗时对比

在 `backend` 目录安装 AI、问答和测试依赖。普通测试可离线执行。真实 Redis 测试使用独立随机前缀，仅清理当前测试创建的键。默认连接 `127.0.0.1:6379`，可用 `REDIS_TEST_PORT` 和 `REDIS_TEST_PASSWORD` 指定本机测试服务。

```powershell
python -m pip install -r requirements-ai.txt -r requirements-llm.txt -r requirements-test.txt
python -m unittest discover -s tests
$env:RUN_REDIS_TESTS = '1'
python -m unittest discover -s tests -p 'test_redis*.py'
Remove-Item Env:RUN_REDIS_TESTS
```

基准测试需要可用的正式书目、已下载的模型、当前向量索引和已启用的 Redis。它只读 MySQL，交替测量同一问题的本地推理和缓存命中，检查前 5 条排序与分数，单独报告冷启动。不会调用云端生成模型。

```powershell
python -m scripts.benchmark_redis --runs 20 --query "想读关于星际探索的科幻小说"
```

`p50` 表示中位耗时，`p95` 表示第 95 百分位耗时。该结果针对重复检索，不能推算首次查询或包含模型生成的整轮问答速度。
