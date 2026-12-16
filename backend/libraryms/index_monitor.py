"""检索运维。自动任务和管理页共用跨进程互斥锁及任务记录。"""
from datetime import timedelta
import json
import logging
from threading import Thread

from flask import current_app, g
from sqlalchemy.exc import SQLAlchemyError

from libraryms import app, db
from libraryms.admin_logs import display
from libraryms.catalog_actions import CatalogError
from libraryms.operations import IndexSyncLog as Job, api, audit, now, paginate, serial

logger = logging.getLogger(__name__)


def failure_reason(error):
    # 不把模型路径、数据库连接信息、文件名或底层报错直接发送到界面。
    if isinstance(error, CatalogError):
        return str(error)
    if isinstance(error, ImportError):
        return "检索依赖不完整，请检查 AI 和检索依赖"
    if isinstance(error, SQLAlchemyError):
        return "无法读取馆藏或记录任务，请检查数据库"
    if isinstance(error, TimeoutError):
        return "其他维护进程占用索引，请稍后重试"
    if isinstance(error, OSError):
        return "无法读写索引或模型文件，请检查权限和磁盘空间"
    if isinstance(error, ValueError):
        return "索引校验未通过，请核对模型配置与文件，必要时全量重建"
    if isinstance(error, RuntimeError) and "构建时" in str(error):
        return "构建期间馆藏或索引发生变化，请重新同步"
    return "检索服务执行失败，请检查模型和服务日志"


def claim_lock():
    from filelock import FileLock, Timeout
    from services.index_maintenance import INDEX_PATH
    INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
    # 管理请求拿锁后交给同进程的后台线程释放。发布文件时仍使用维护命令的锁。
    lock = FileLock(str(INDEX_PATH) + ".task.lock", thread_local=False)
    try:
        lock.acquire(timeout=0)
    except Timeout as exc:
        raise CatalogError("已有索引任务正在执行，请稍后再试", 409) from exc
    return lock


def finish(job, reason="", report=None, retry=None):
    job.finished_at = now()
    job.duration_ms = max(0, round((job.finished_at-job.started_at).total_seconds()*1000))
    job.status = "failed" if reason else "success"
    job.reason = reason
    if report is not None:
        job.coverage = json.dumps(report, ensure_ascii=False)
    if reason and retry:
        job.retry_at = job.finished_at + timedelta(seconds=retry)
    if job.admin_id is not None:
        audit("index_"+job.mode, operator=(job.admin_id, job.operator), result=job.status,
              task_id=job.id, duration_ms=job.duration_ms, reason=reason)


def reserve(mode, operator=None):
    # 拿到系统文件锁后，仍在运行中的旧记录只能来自异常中断的进程。
    for old in Job.query.filter_by(status="running"):
        finish(old, "上次服务中断，任务未正常结束")
    uid, name = operator or (None, "系统自动")
    job = Job(mode=mode, admin_id=uid, operator=name, started_at=now(), status="running")
    db.session.add(job)
    db.session.flush()
    job_id = job.id
    db.session.commit()
    return job_id


def execute(job_id, mode, retry=None):
    from services.index_maintenance import inspect_indexes, maintain
    report = None
    try:
        if mode != "check":
            from services.semantic_search_service import get_search_service
            maintain(automatic=mode == "auto", rebuild=mode == "rebuild",
                     search=get_search_service(), emit=logger.info)
        report = inspect_indexes()
        if not report["healthy"]:
            raise CatalogError("覆盖校验发现异常，请检查索引并同步")
    except Exception as exc:
        db.session.rollback()
        finish(db.session.get(Job, job_id), failure_reason(exc), report, retry)
        db.session.commit()
        raise
    finish(db.session.get(Job, job_id), report=report)
    db.session.commit()


def automatic(retry):
    lock = claim_lock()
    try:
        try:
            job_id = reserve("auto")
        except SQLAlchemyError:
            # 尚未升级日志表的旧库仍可自动更新索引。
            db.session.rollback()
            logger.warning("无法写入同步记录，请运行 flask init-operations。")
            from services.index_maintenance import maintain
            from services.semantic_search_service import get_search_service
            maintain(automatic=True, search=get_search_service(), emit=logger.info)
            return
        execute(job_id, "auto", retry)
    finally:
        lock.release()


def background(application, lock, job_id, mode):
    try:
        with application.app_context():
            execute(job_id, mode)
    except Exception as exc:
        logger.warning("索引任务 %s 失败 (%s)", job_id, type(exc).__name__)
    finally:
        lock.release()


@app.post("/api/admin/index-tasks")
@api
def admin_index_start(data):
    mode = data.get("mode")
    if mode not in ("check", "sync", "rebuild"):
        raise CatalogError("请选择索引操作")
    if mode == "rebuild" and data.get("confirmation") != "全量重建":
        raise CatalogError("全量重建需要再次确认")
    try:
        lock = claim_lock()
    except ImportError as exc:
        raise CatalogError(failure_reason(exc), 503) from exc
    try:
        job_id = reserve(mode, (g.account.aid, g.account.username))
        application = current_app._get_current_object()
        thread = Thread(target=background, args=(application, lock, job_id, mode),
                        name="admin-index-task", daemon=True)
        try:
            thread.start()
        except RuntimeError as exc:
            # 由失败响应钩子记录操作人，任务本身也必须退出运行态。
            job = db.session.get(Job, job_id)
            job.finished_at, job.duration_ms = now(), 0
            job.status, job.reason = "failed", "无法启动后台线程，请稍后重试"
            db.session.commit()
            raise CatalogError("无法启动后台线程，请稍后重试", 503) from exc
        application.extensions["admin_index_task"] = thread
    except Exception:
        lock.release()
        raise
    return dict(id=job_id, msg="已提交索引任务")


@app.get("/api/admin/index-status")
@api
def admin_index_status():
    try:
        from services.index_maintenance import inspect_indexes
        return inspect_indexes()
    except Exception as exc:
        raise CatalogError(failure_reason(exc), 503) from exc


def task_data(job):
    data = serial(job)
    data.pop("admin_id")
    data["operator"] = display(job.operator)
    data["coverage"] = json.loads(job.coverage) if job.coverage else None
    return data


@app.get("/api/admin/index-tasks")
@api
def admin_index_tasks():
    enabled = bool(current_app.config.get("INDEX_AUTO_SYNC"))
    worker = current_app.extensions.get("index_sync")
    pending = bool(worker and worker.pending.is_set())
    scheduled = getattr(worker, "retry_at", None)
    query = Job.query.order_by(Job.id.desc())
    recent = query.first()
    last = query.filter(Job.mode != "check", Job.status == "success").first()
    page = paginate(query, query.count())
    page["items"] = [task_data(job) for job in page["items"]]
    running = recent and recent.status == "running"
    if running:
        # 上次若异常退出，允许手动恢复，避免把旧记录永久显示成正在运行。
        try:
            lock = claim_lock()
        except CatalogError:
            pass
        else:
            lock.release()
            running = False
            for item in page["items"]:
                if item["status"] == "running":
                    item.update(status="failed", reason="任务已中断，可重新执行")
    state = "running" if running else "pending" if pending else "retry" if scheduled else "idle"
    return dict(page, enabled=enabled, state=state, latest=recent.id if recent else None,
                retryAt=scheduled.isoformat() if scheduled else None,
                lastSync=last.finished_at.isoformat() if last else None)
