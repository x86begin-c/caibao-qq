"""Shared request/confirmation protocol for managed QQ instances on either OS."""

import secrets

PREFIX = b"\x1eCBG1:"
LIMIT = 16 * 1024


async def request(action, packet, verify, exchange):
    if action not in ("inspect", "apply", "check_chat", "create_chat"):
        raise ValueError("Invalid group operation")
    request_id = secrets.token_hex(16)
    # Identify the account through its paired connection before any native call.
    identity = await verify()
    if not identity or identity != packet["qq"]:
        raise ValueError("QQ identity changed")
    frame = await exchange(dict(id=request_id, action=action, identity=identity, packet=packet))
    approved = False
    if frame and frame.get("stage") == "verify" and action in ("apply", "create_chat"):
        fields = (
            ("qq", "group", "operation")
            if action == "apply"
            else ("qq", "name", "members", "operation")
        )
        values = {k: packet[k] for k in fields}
        if not all(frame.get(k) == v for k, v in values.items()):
            raise OSError("Unexpected QQ operation")
        approved = await verify() == identity
        frame = await exchange(dict(id=request_id, action="verify", approved=approved, **values))
    if not frame or frame.get("stage") != "result" or not isinstance(frame.get("data"), dict):
        raise OSError("Invalid QQ response")
    if (
        frame["data"].get("state") in ("submitted", "created", "rejected", "uncertain")
        and not approved
    ):
        raise OSError("Unverified QQ response")
    return frame["data"]
