import base64
import binascii
import re
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StringConstraints,
    field_validator,
    model_validator,
)

QQ = Annotated[str, StringConstraints(pattern=r"^[1-9][0-9]{3,15}$")]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Small = Annotated[str, StringConstraints(max_length=500)]
Body = Annotated[str, StringConstraints(max_length=4000)]
Role = Literal["admin", "operator", "viewer"]
Kind = Literal["user", "group"]
Consent = Literal["unknown", "allowed", "blocked", "unsubscribed"]
Stage = Literal["lead", "interested", "following", "won", "lost"]
Trigger = Literal["schedule", "friend_request", "private", "group", "join", "keyword", "webhook"]
Action = Literal[
    "start",
    "condition",
    "reply",
    "image",
    "tag",
    "ai",
    "product",
    "api",
    "follow",
    "notify",
    "review",
]
Operations = ("product", "price", "stock", "order", "consult", "custom")


class Form(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def urlcheck(v):
    if v:
        u = urlsplit(v)
        if (
            u.scheme not in ("http", "https")
            or not u.hostname
            or u.username
            or u.password
            or u.query
            or u.fragment
            or "\\" in v
            or any(x.isspace() for x in v)
        ):
            raise ValueError("请输入不含账号、参数、片段的 HTTP(S) 地址")
        _ = u.port
    return v.rstrip("/")


def picture(data):
    if not data:
        return ""
    if len(data) > 2800000:
        raise ValueError("图片最大为 2 MB")
    m = re.fullmatch(r"data:image/(png|jpeg|webp|gif);base64,([A-Za-z0-9+/=]+)", data)
    if not m:
        raise ValueError("请上传 PNG、JPEG、WebP 或 GIF")
    try:
        raw = base64.b64decode(m[2], validate=True)
    except binascii.Error as exc:
        raise ValueError("图片编码错误") from exc
    signatures = {
        "png": b"\x89PNG\r\n\x1a\n",
        "jpeg": b"\xff\xd8\xff",
        "gif": b"GIF8",
        "webp": b"RIFF",
    }
    if (
        len(raw) > 2097152
        or not raw.startswith(signatures[m[1]])
        or (m[1] == "webp" and raw[8:12] != b"WEBP")
    ):
        raise ValueError("图片类型或大小不符合要求")
    return data


class Login(BaseModel):
    name: str = Field(min_length=1, max_length=64, pattern=r"^[\w.@-]+$")
    password: str = Field(min_length=1, max_length=128)
    code: str = Field(default="", max_length=128)


class UserCreate(Login):
    role: Role


class UserEdit(Form):
    role: Role
    active: bool


class PassChange(BaseModel):
    current: str
    password: str = Field(min_length=10, max_length=128)


class FriendRule(Form):
    # Existing accounts with keywords used substring matching. Empty keywords match nothing.
    friend_mode: Literal["off", "keywords", "exact", "all"] = "keywords"
    friend_keywords: Small = ""
    friend_exclude: Small = ""
    friend_daily: int = Field(default=0, ge=0, le=2000)


class Policy(FriendRule):
    welcome: Body = ""
    first_reply: Body = ""
    dedup_seconds: int = Field(default=300, ge=30, le=86400)
    pause_after: int = Field(default=3, ge=1, le=10)

    @model_validator(mode="before")
    @classmethod
    def legacy_limits(cls, value):
        # Accept existing 1.8.x policies without rewriting the database on startup.
        if isinstance(value, dict):
            return {k: v for k, v in value.items() if k not in ("per_minute", "per_day")}
        return value


class AccountIn(Form):
    qq: QQ
    label: Small = ""
    login_url: Small = ""
    token: Small = ""
    policy: Policy = Field(default_factory=Policy)
    _url = field_validator("login_url")(urlcheck)


class AI(Form):
    enabled: bool = False
    provider: Small = "OpenAI"
    base_url: Small = "https://api.openai.com/v1"
    api_key: Small = ""
    model: Small = ""
    prompt: Body = "你是客服助手。请用简体中文简洁回答，资料不足时说明需要人工确认。"
    context: int = Field(default=8, ge=0, le=32)
    strategy: Literal["private", "mention", "all", "workflow"] = "private"
    sensitive: Small = "人工客服,投诉,退款,隐私,转人工"
    _url = field_validator("base_url")(urlcheck)


class Site(Form):
    api_key: Small = ""
    secret: Small = ""
    urls: dict[str, Small] = Field(default_factory=dict)

    @field_validator("urls")
    @classmethod
    def check_ops(cls, v):
        if set(v) - set(Operations):
            raise ValueError("未注册的网站操作")
        return {k: urlcheck(u) for k, u in v.items() if u}


class Query(Form):
    q: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


class TrialTurn(Form):
    role: Literal["user", "assistant"]
    content: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


class AITrial(Query):
    history: list[TrialTurn] = Field(default_factory=list, max_length=32)


class ContactPolicy(Form):
    scopes: list[Literal["manual", "job", "ai", "flow", "welcome"]] = Field(
        default_factory=lambda: ["manual"], max_length=5
    )
    keywords: Small = ""
    welcome: Body = ""
    auto_approve: bool = False
    automation: bool = False
    friend_trigger: Small = ""


class ContactOrganization(Form):
    kind: Kind
    ids: list[Annotated[int, Field(strict=True, gt=0, le=2**31 - 1)]] = Field(
        min_length=1, max_length=200
    )
    listed: bool = True
    # None leaves the category untouched. Only an explicit empty string removes it.
    category: Small | None = None
    add: list[Name] = Field(default_factory=list, max_length=32)
    remove: list[Name] = Field(default_factory=list, max_length=32)

    @model_validator(mode="after")
    def operations(self):
        if self.category is None and not self.add and not self.remove:
            raise ValueError("请选择整理方式")
        if set(self.add) & set(self.remove):
            raise ValueError("同一标签不能同时添加和移除")
        if len(self.ids) != len(set(self.ids)):
            raise ValueError("存在重复的记录")
        return self


class ContactIn(Form):
    kind: Kind = "user"
    qq: QQ
    alias: Small = ""
    category: Small = ""
    tags: list[Name] = Field(default_factory=list, max_length=32)
    source: Small = "QQ"
    stage: Stage = "lead"
    notes: Body = ""
    consent: Consent = "unknown"
    proof: Small = ""
    policy: ContactPolicy = Field(default_factory=ContactPolicy)


class TicketIn(Form):
    kind: Literal["invite", "favorite", "follow", "human"]
    qq: QQ | Literal[""] = ""
    group: QQ | Literal[""] = ""
    body: Small = ""
    due: int | None = Field(default=None, ge=0, lt=4102444800)

    @model_validator(mode="after")
    def required(self):
        if self.kind in ("invite", "favorite") and not self.group:
            raise ValueError("请指定群号")
        if self.kind != "favorite" and not self.qq:
            raise ValueError("请指定客户 QQ")
        return self


class LevelLookup(Form):
    numbers: list[QQ] = Field(min_length=1, max_length=8)


class GroupFriendIn(Form):
    qq: QQ
    verification: str = Field(default="", max_length=100)


class ApplicationBatch(Form):
    kind: Literal["add_friend", "join_group"]
    group: QQ | Literal[""] = ""
    by_number: StrictBool = False
    numbers: list[Annotated[str, StringConstraints(max_length=64)]] = Field(
        min_length=1, max_length=10000
    )
    exclude_managers: StrictBool = False
    min_qq_level: int = Field(default=0, strict=True, ge=0, le=999)
    verification: str = Field(default="", max_length=100)
    preview: bool = True

    @model_validator(mode="after")
    def source_group(self):
        if not self.group:
            if self.min_qq_level or self.exclude_managers:
                raise ValueError("成员筛选只适用于来源群")
            if len(self.numbers) > 100:
                raise ValueError("每次最多核对 100 个号码")
        if self.by_number:
            if self.kind != "add_friend" or self.group or "{群号}" in self.verification:
                raise ValueError("按 QQ 号添加好友不使用来源群或群号变量")
            return self
        if (self.kind == "add_friend") != bool(self.group):
            raise ValueError("添加群好友须指定来源群，申请加群无需来源群")
        return self


class ReviewBatch(Form):
    ids: list[Annotated[int, Field(gt=0, le=2147483647, strict=True)]] = Field(
        min_length=1, max_length=50
    )
    approve: bool
    note: Small = ""


class Decision(Form):
    approve: bool
    note: Small = ""


class TextImage(Form):
    body: Body = ""
    image: str = ""
    _image = field_validator("image")(picture)

    @model_validator(mode="after")
    def content(self):
        if not self.body and not self.image:
            raise ValueError("请输入内容或上传图片")
        return self


class TemplateIn(TextImage):
    name: Name
    kind: Literal["文本", "图片", "图文", "链接", "商品", "活动"] = "文本"

    @model_validator(mode="after")
    def validate_kind(self):
        if self.kind in ("图片", "图文") and not self.image:
            raise ValueError("该类型需要图片")
        if self.kind != "图片" and not self.body:
            raise ValueError("该类型需要文字")
        if self.kind == "链接" and not re.search(r"https?://\S+", self.body):
            raise ValueError("链接需要包含 http:// 或 https://")
        return self


class Target(Form):
    kind: Kind
    qq: QQ
    member: QQ | Literal[""] = ""

    @model_validator(mode="after")
    def member_target(self):
        if self.member and self.kind != "group":
            raise ValueError("只有群消息可以指定成员")
        return self


class MessageMark(Form):
    through: int = Field(strict=True, gt=0, le=2**63 - 1)


class SendIn(TextImage):
    target: Target


class KnowledgeIn(Form):
    account: int | None = None
    title: Name
    category: Small = "通用"
    content: str = Field(min_length=1, max_length=16000)
    active: bool = True


class Schedule(Form):
    mode: Literal["now", "once", "daily", "weekly", "monthly", "cron"] = "now"
    at: int | None = None
    time: str = Field(default="09:00", pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")
    weekday: int = Field(default=0, ge=0, le=6)
    day: int = Field(default=1, ge=1, le=31)
    cron: str = Field(default="", max_length=100)


class Batch(TextImage):
    targets: list[Target] = Field(min_length=1, max_length=100)

    @field_validator("targets")
    @classmethod
    def unique(cls, v):
        if len({(x.kind, x.qq, x.member) for x in v}) != len(v):
            raise ValueError("发送对象重复")
        return v


class Node(Form):
    id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,50}$")
    type: Action
    x: float = Field(default=0, ge=-10000, le=10000)
    y: float = Field(default=0, ge=-10000, le=10000)
    value: Body = ""
    image: str = ""
    field: Literal["text", "qq", "group", "event", "result"] = "text"
    op: Literal["contains", "equals", "starts"] = "contains"
    api: Literal["product", "price", "stock", "order", "consult", "custom"] = "product"
    delay: int = Field(default=24, ge=0, le=8760)
    _image = field_validator("image")(picture)


class Edge(Form):
    source: Name
    target: Name
    port: Literal["next", "yes", "no"] = "next"


class Graph(Form):
    nodes: list[Node] = Field(min_length=2, max_length=40)
    edges: list[Edge] = Field(min_length=1, max_length=80)
    keyword: Small = ""
    target: Target | None = None

    @model_validator(mode="after")
    def validate_graph(self):
        nodes = {n.id: n for n in self.nodes}
        roots = [n for n in self.nodes if n.type == "start"]
        if len(nodes) != len(self.nodes) or len(roots) != 1:
            raise ValueError("需要一个触发节点和唯一节点编号")
        links = {k: {} for k in nodes}
        for e in self.edges:
            if e.source not in nodes or e.target not in nodes or e.port in links[e.source]:
                raise ValueError("存在无效连线或同一出口连接多次")
            links[e.source][e.port] = e.target
        visited = set()

        def walk(k, path):
            if k in path:
                raise ValueError("工作流不能包含循环")
            if k in visited:
                return
            visited.add(k)
            n = nodes[k]
            out = links[k]
            if (n.type == "condition" and set(out) != {"yes", "no"}) or (
                n.type != "condition" and set(out) - {"next"}
            ):
                raise ValueError("条件必须连接是和否两个出口，其他节点使用默认出口")
            if n.type in ("tag", "condition", "reply", "notify", "follow") and not n.value:
                raise ValueError("请填写节点内容")
            if n.type == "image" and not n.image:
                raise ValueError("请添加图片")
            for child in out.values():
                walk(child, path | {k})

        walk(roots[0].id, set())
        if len(visited) != len(nodes):
            raise ValueError("存在未连接的节点")
        return self


class JobIn(Form):
    name: Name
    account: int
    kind: Literal["send", "flow"]
    trigger: Trigger = "schedule"
    schedule: Schedule = Field(default_factory=Schedule)
    payload: Batch | Graph

    @model_validator(mode="after")
    def validate_job(self):
        if self.kind == "send":
            if not isinstance(self.payload, Batch) or self.trigger != "schedule":
                raise ValueError("消息任务必须有时间和对象")
        elif not isinstance(self.payload, Graph):
            raise ValueError("请配置工作流节点")
        elif self.trigger == "keyword" and not self.payload.keyword:
            raise ValueError("请设置触发关键词")
        return self


class Hook(Form):
    id: Name
    event: Literal["order.completed", "ticket.updated", "consultation", "campaign", "custom"]
    qq: QQ | Literal[""] = ""
    group: QQ | Literal[""] = ""
    text: Body = ""
