"""Deterministic multi-day records only for the disposable Playwright database."""

from sqlalchemy import select


def history():
    from app.db import (
        DATA,
        DB,
        Account,
        Contact,
        Job,
        Message,
        MessageRead,
        Run,
        Template,
        User,
        now,
        today,
    )

    if not DATA.name.startswith("caibao-ui-"):
        raise RuntimeError("UI test database required")
    with DB.begin() as db:
        aid = db.scalar(select(Account.id))
        midnight = today()
        current = now()
        owner = db.scalar(select(User.id))
        private = "23456789"
        club = "66778899"
        person = db.scalar(select(Contact).filter_by(account=aid, qq=private, kind="user"))
        person.consent = "allowed"
        person.alias = "林小夏"
        person.policy = {"scopes": ["manual"]}
        person.proof = "本地隔离验收"
        person.category = "读书会"
        person.tags = ["周末活动"]
        people = ["陈晨", "青禾", "安然", "苏凡", "夏天", "小满", "星河", "明月"]
        for i in range(126):
            qq = str(55551000 + i)
            status = ("allowed", "allowed", "unknown", "unsubscribed", "unknown")[i % 5]
            day = midnight - 86400 * (i % 26)
            db.add(
                Contact(
                    account=aid,
                    qq=qq,
                    kind="user",
                    listed=True,
                    name=people[i] if i < len(people) else "成员 " + str(i + 1),
                    created=day,
                    joined=day,
                    category=("社群", "摄影", "读书会")[i % 3],
                    consent=status,
                    stage=("lead", "interested", "following", "won", "lead")[i % 5],
                    won_at=day if i % 5 == 3 else None,
                )
            )
        groups = [{"group_id": int(club), "group_name": "城市读书会", "member_count": 286}]
        groups.extend(
            {"group_id": 76541000 + i, "group_name": name, "member_count": 82 + i * 13}
            for i, name in enumerate(
                [
                    "周末徒步",
                    "设计分享",
                    "城市摄影社",
                    "展览交流",
                    "咖啡研习会",
                    "观影小组",
                    "新书共读",
                    "户外活动",
                    "硬件交流",
                    "茶话会",
                    "志愿者小组",
                    "读书会筹备",
                ]
            )
        )
        db.add(
            Template(
                name="报名提醒", kind="文本", body="周六下午两点签到，请提前十分钟到场。", image=""
            )
        )
        for i, name in enumerate(["周末活动报名提醒", "入群欢迎", "读书会日程"]):
            job = Job(
                account=aid,
                kind="send" if i != 1 else "flow",
                name=name,
                trigger="schedule" if i != 1 else "join",
                state="done",
                schedule={"mode": "now"} if i != 1 else {},
                payload={"targets": [{"kind": "user", "qq": private}], "body": "读书会通知"}
                if i != 1
                else {"nodes": [], "edges": []},
            )
            db.add(job)
            db.flush()
            for j in range(12):
                failed = i == 0 and j == 10
                ts = midnight - 86400 * (12 - j) + 36000
                db.add(
                    Run(
                        job_id=job.id,
                        key=f"playwright-job-{i}-{j}",
                        state="failed" if failed else "success",
                        created=ts,
                        finished=ts + 2,
                        success=int(not failed),
                        failed=int(failed),
                        trace=[
                            {
                                "ok": not failed,
                                "at": ts + 2,
                                "text": "发送超出限额" if failed else "执行完成",
                            }
                        ],
                    )
                )
        for name, schedule, hour in (
            ("每日阅读计划", {"mode": "daily", "time": "08:30"}, 8 * 3600 + 1800),
            ("讲座直播提醒", {"mode": "once", "at": midnight + 86400 + 19 * 3600}, 19 * 3600),
            ("书单更新", {"mode": "cron", "cron": "0 9,18 * * *"}, 9 * 3600),
        ):
            db.add(
                Job(
                    account=aid,
                    kind="send",
                    name=name,
                    trigger="schedule",
                    state="active",
                    schedule=schedule,
                    next_at=midnight + 86400 + hour,
                    payload={
                        "targets": [{"kind": "user", "qq": private}],
                        "body": name,
                        "image": "",
                    },
                )
            )
        # Populate the same SQL tables as incoming events. No production responses are replaced.
        messages = []
        for index, (ins, outs, ai) in enumerate(
            [
                (19, 45, 10),
                (25, 62, 13),
                (43, 67, 11),
                (37, 52, 10),
                (36, 59, 12),
                (64, 82, 14),
                (42, 65, 11),
                (27, 58, 14),
                (56, 81, 22),
                (41, 69, 16),
                (64, 104, 32),
                (33, 72, 13),
                (57, 91, 20),
                (62, 109, 26),
            ]
        ):
            first = midnight - (13 - index) * 86400
            latest = max(first, min(first + 70000, current - 700))
            for j in range(outs + ins):
                incoming = j < ins
                group = j % 3 == 0
                number = (j + index) % len(people)
                target = str(55551000 + number)
                messages.append(
                    dict(
                        account=aid,
                        kind="group" if group else "user",
                        target=club if group else target,
                        created=first + int((latest - first) * j / (outs + ins)),
                        name=people[number] if not group or incoming else "城市读书会",
                        sender=target if incoming else "12345678",
                        direction="in" if incoming else "out",
                        source="qq" if incoming else "ai" if j - ins < ai else "manual",
                        body="已报名本周活动，谢谢。" if incoming else "报名信息已收到。",
                        status="received" if incoming else "sent",
                    )
                )
        db.bulk_insert_mappings(Message, messages)
        db.add(
            MessageRead(
                user_id=owner,
                account=aid,
                last_id=db.scalar(select(Message.id).order_by(Message.id.desc()).limit(1)),
            )
        )
        for i, (kind, qq, who, text) in enumerate(
            [
                ("user", "55551000", "陈晨", "收到了，周六见！"),
                ("user", "55551003", "苏凡", "我也想参加下一期的共读。"),
                ("group", club, "青禾", "这周的分享顺序发到群里了。"),
                ("user", private, "林小夏", "你好，想了解一下这周的读书会。"),
                ("user", private, "我", "这周六下午在市图书馆三楼，主题是城市与建筑。"),
                ("user", private, "林小夏", "可以带一本自己喜欢的书吗？"),
                ("user", private, "我", "当然可以，最后半小时是自由分享时间。"),
            ]
        ):
            out = who == "我"
            db.add(
                Message(
                    account=aid,
                    kind=kind,
                    target=qq,
                    body=text,
                    name=who if not out else "林小夏",
                    direction="out" if out else "in",
                    source="manual" if out else "qq",
                    status="sent" if out else "received",
                    remote_id=str(80 + i),
                    created=max(midnight, current - 480 + 60 * i),
                    sender="12345678" if out else "55551001" if kind == "group" else qq,
                )
            )
    return groups
