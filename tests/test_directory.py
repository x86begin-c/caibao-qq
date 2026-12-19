from conftest import TEST_PASSWORD, create, ok
from sqlalchemy import select

from app.db import DB, Contact, Log, Message, today


def test_usage_counts_pending_receipts_and_minute_across_midnight(admin, acct, monkeypatch):
    other = create(admin, qq="44778899", token="second-test-permission")
    timestamp = today() + 20
    monkeypatch.setattr("app.management.now", lambda: timestamp)
    with DB.begin() as db:
        for i, (age, status) in enumerate(
            [
                (60, "sent"),
                (59, "sent"),
                (20, "unknown"),
                (13, "sending"),
                (11, "failed"),
                (10, "sent"),
                (5, "received"),
            ]
        ):
            db.add(
                Message(
                    account=acct,
                    kind="user",
                    target="99999",
                    created=timestamp - age,
                    direction="in" if i == 6 else "out",
                    source="qq" if i == 6 else "manual",
                    status=status,
                )
            )
        db.add(Contact(account=other, kind="user", qq="99112", listed=True))
    result = ok(admin.get("/api/account-usage"))["accounts"]
    assert result[str(acct)] == dict(minute=4, day=3, unknown=1, friends=0, groups=0, active=0)
    assert result[str(other)]["minute"] == 0 and result[str(other)]["friends"] == 1


def test_directory_labels_atomic_membership_and_permissions(admin, acct):
    other = create(admin, qq="44778899", token="second-test-permission")
    path = f"/api/accounts/{acct}"
    url = path + "/contacts/organize"
    with DB.begin() as db:
        people = []
        for i, (owner, kind, listed) in enumerate(
            [
                (acct, "user", True),
                (acct, "user", True),
                (acct, "user", False),
                (acct, "group", True),
                (other, "user", True),
                (acct, "user", True),
            ]
        ):
            person = Contact(
                account=owner,
                kind=kind,
                listed=listed,
                qq=str(889900 + i),
                consent="unsubscribed" if i == 1 else "allowed",
                stage="won" if i == 2 else "lead",
                category="一组",
                tags=["保留", "旧标签"] if i != 5 else [str(t) for t in range(32)],
                policy={"scopes": ["manual"]},
            )
            db.add(person)
            people.append(person)
    ids = [c.id for c in people]
    summary = ok(admin.get(path + "/contact-summary"))
    assert summary["total"] == 3
    assert summary["consent"] == {"allowed": 2, "unsubscribed": 1}
    assert ok(admin.get(path + "/contact-summary?listed=false"))["stages"] == {"lead": 3, "won": 1}
    assert ok(admin.get(path + "/contact-summary?kind=group"))["total"] == 1
    batch = dict(kind="user", ids=ids[:2], category="分享会", add=["活动"], remove=["旧标签"])
    for i in (2, 3, 4):
        assert admin.post(url, json=batch | {"ids": [ids[0], ids[i]]}).status_code == 409
    for bad in (
        {"ids": [ids[0], ids[5]]},
        {"ids": []},
        {"ids": [True]},
        {"ids": [ids[0], ids[0]]},
        {"add": ["旧标签"]},
        {"ids": list(range(1, 202))},
        {"consent": "allowed"},
        {"policy": {"scopes": ["ai"]}},
    ):
        assert admin.post(url, json=batch | bad).status_code in (400, 422)
    with DB() as db:
        first = db.get(Contact, ids[0])
        assert first.tags == ["保留", "旧标签"] and first.category == "一组"
    assert ok(admin.post(url, json=batch)) == {"changed": 2, "selected": 2}
    assert ok(admin.post(url, json=batch))["changed"] == 0
    with DB() as db:
        second = db.get(Contact, ids[1])
        assert second.tags == ["保留", "活动"] and second.category == "分享会"
        assert second.consent == "unsubscribed" and second.policy == {"scopes": ["manual"]}
        assert db.scalar(
            select(Log).where(Log.account == acct, Log.body.contains("批量整理联系人"))
        )
    assert ok(admin.post(url, json=dict(kind="group", ids=[ids[3]], category="")))["changed"] == 1
    assert ok(admin.post(url, json=batch | {"ids": [ids[2]], "listed": False}))["changed"] == 1
    viewer = dict(name="visitor", password=TEST_PASSWORD)
    ok(admin.post("/api/users", json=viewer | {"role": "viewer"}))
    ok(admin.post("/api/logout"))
    assert admin.get("/api/account-usage").status_code == 401
    ok(admin.post("/api/login", json=viewer))
    assert admin.post(url, json=batch).status_code == 403
    assert ok(admin.get(path + "/contact-summary"))["total"] == 3
