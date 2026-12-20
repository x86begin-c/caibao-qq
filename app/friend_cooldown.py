"""Persistent, per-account wait after a QQ 170 response. No failed request is replayed."""

import time

from sqlalchemy import func, select, update

from .db import FriendTask, FriendTaskItem, RequestAttempt

WAIT_MS = 2 * 60 * 60 * 1000
LIMIT = 3
MANUAL = "本任务已累计 3 次收到 QQ 返回码 170。请核对原 QQ 状态，再手动重试剩余名单。"
BLOCKED = "同一 QQ 的添加任务已累计 3 次收到 170。请先打开该任务，手动重试或取消。"
WAITING = "此 QQ 收到返回码 170，正在等待 2 小时。请在添加任务中查看进度。"


def milliseconds():
    return time.time_ns() // 1_000_000


def until(db, aid):
    end = db.scalar(
        select(func.max(RequestAttempt.cooldown_until)).filter_by(account=aid, kind="add_friend")
    )
    return end if end and end > milliseconds() else 0


def manual_task(db, aid):
    return db.scalar(
        select(FriendTask.id)
        .filter_by(account=aid, state="paused")
        .where(FriendTask.hits_170 >= LIMIT)
        .order_by(FriendTask.id)
        .limit(1)
    )


def record(db, attempt, at):
    # Persist in the same transaction as the failed write. A pause, cancellation,
    # a direct submission or a second list must not shorten the account wait.
    end = at + WAIT_MS
    attempt.cooldown_until = end
    db.execute(
        update(FriendTask)
        .filter_by(account=attempt.account)
        .where(FriendTask.state.in_(("active", "paused")), FriendTask.next_at < end)
        .values(next_at=end)
    )
    return end


def release(db, task_id, reason):
    db.execute(
        update(FriendTaskItem)
        .filter_by(task=task_id, state="waiting")
        .values(state="skipped", reason=reason)
    )


def after_rejection(db, task, end):
    """Called once when a running item becomes terminal, including crash recovery."""
    task.hits_170 += 1
    # Even a last-row hit (or cancellation during a write) must not let a
    # queued list start unattended when the two-hour account wait expires.
    if task.hits_170 >= LIMIT:
        db.execute(
            update(FriendTask)
            .filter_by(account=task.account, state="active")
            .where(FriendTask.id != task.id)
            .values(
                state="paused",
                detail="同一 QQ 已累计 3 次收到 170，已暂停排队。请核对原任务后手动继续。",
            )
        )
    if task.state == "cancelled":
        return
    task.next_at = max(task.next_at, end)
    if not db.scalar(select(FriendTaskItem.id).filter_by(task=task.id, state="waiting").limit(1)):
        task.state, task.next_at = "done", 0
        task.detail = "最后一条收到 QQ 返回码 170，没有剩余名单。"
    elif task.on_170 == "cancel":
        task.state, task.detail = "cancelled", "收到 QQ 返回码 170，已按设置自动取消剩余任务。"
        release(db, task.id, "收到 170 后自动取消，未提交")
    elif task.hits_170 >= LIMIT:
        task.state, task.detail = "paused", MANUAL
    elif task.state == "active":
        task.detail = ""
