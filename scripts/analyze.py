"""小丑 AI · 离线聊天统计。只读取用户指定的明文文件。"""

import argparse
import csv
import json
import re
import sys
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from statistics import mean

ROLES = {
    "我": "me",
    "她": "other",
    "他": "other",
    "对方": "other",
    "动态": "post",
    "me": "me",
    "other": "other",
    "post": "post",
}
QUOTE = [
    "只是普通朋友",
    "你想太多了",
    "把我当妹妹",
    "你能不能成熟一点",
    "认识得比你早",
    "你要这么想我也没办法",
]
TAGS = ["邀约", "接受", "拒绝", "单独外出", "回避", "借口"]
DEFAULT = "学长,男同事,游戏搭子,健身教练,她亲哥,同事,学弟,学姐,前任,邻居,室友,同桌"


def read(path):
    text = Path(path).read_text(encoding="utf-8-sig")
    ext = Path(path).suffix.lower()
    if ext == ".json":
        rows = json.loads(text)
        if not isinstance(rows, list):
            raise ValueError("JSON 顶层应为数组")
    elif ext == ".csv":
        rows = list(csv.DictReader(text.splitlines(keepends=True)))
    elif ext in (".txt", ".md"):
        rows = []
        for i, line in enumerate(text.splitlines(), 1):
            if not line.strip():
                continue
            m = re.fullmatch(
                r"(\d{4}[-/]\d\d[-/]\d\d \d\d:\d\d(?::\d\d)?)\s+(\S+?)\s*[:：]\s*(.+)",
                line.strip(),
            )
            if not m:
                raise ValueError(f"第 {i} 行格式错误，请参考 examples")
            rows.append(dict(zip(("time", "sender", "text"), m.groups())))
    else:
        raise ValueError("仅支持 TXT、MD、CSV、JSON 明文")
    for i, r in enumerate(rows, 1):
        try:
            dt = datetime.fromisoformat(r["time"].replace("/", "-"))
            role = ROLES[r["sender"].strip()]
            msg = r["text"].strip()
            if not msg or dt.tzinfo or len(r["time"]) < 16:
                raise ValueError
        except (KeyError, TypeError, ValueError, AttributeError):
            raise ValueError(f"第 {i} 条记录无效，请核对 time、sender、text") from None
        yield dt, role, msg


def level(n):
    return ["安全区", "黄毛在附近", "牛角已长出", "纯爱战士倒下", "牛头人本牛"][
        sum(n > x for x in (20, 50, 80, 99))
    ]


def analyze(rows, people=DEFAULT, focus="", clown=False):
    rows = list(rows)
    if not rows:
        raise ValueError("没有可用记录")
    data = sorted(dict.fromkeys(rows), key=lambda r: r[0])
    end = data[-1][0].date()
    start = end - timedelta(days=29)
    data = [r for r in data if r[0].date() >= start]
    names = {
        s.strip()
        for s in (people + "," + focus).replace("，", ",").split(",")
        if s.strip()
    }
    names.discard("她亲哥")
    if not names:
        raise ValueError("请提供人物代称")
    pattern = re.compile(
        "|".join(map(re.escape, sorted(names, key=lambda x: (-len(x), x))))
    )
    hits = Counter()
    recent = Counter()
    social = Counter()
    timeline = []
    opens = Counter()
    delays = []
    turns = []
    quotes = Counter()
    requests = []
    answers = {}
    outings = set()
    avoid = excuses = 0
    pending = None

    for dt, who, msg in data:
        day = dt.date()
        tag = next((x for x in TAGS if msg.startswith("[" + x + "]")), None)
        body = msg[len(tag) + 2 :] if tag else msg
        persons = set(pattern.findall(body.replace("她亲哥", "")))
        if who != "me":
            if who == "post":
                social.update(persons)
            else:
                hits.update(persons)
                if (end - day).days < 7:
                    recent.update(persons)
                quotes.update(q for q in QUOTE if q in body)
            if persons or tag:
                timeline.append(
                    [dt.isoformat(" "), who, tag or "提及", sorted(persons)]
                )
            if tag == "单独外出":
                outings.update((day, n) for n in persons)
            avoid += tag == "回避"
        if who == "post":
            continue
        if not turns or dt - turns[-1][0] >= timedelta(hours=6):
            opens[who] += 1
        if turns and who == "other" and turns[-1][1] == "me":
            delays.append((dt, (dt - turns[-1][0]).total_seconds() / 60))
        turns.append((dt, who))
        if who == "me":
            excuses += tag == "借口"
            if tag == "邀约" or (
                not tag and re.search(r"要不要一起|一起去.+[吗？?]|有空一起", body)
            ):
                pending = len(requests)
                requests.append(day)
        elif pending is not None:
            if day != requests[pending]:
                pending = None
            elif tag in ("拒绝", "接受") or (
                not tag and re.match("不了|没空|不去|改天吧|好呀|好啊|可以呀", body)
            ):
                reject = tag == "拒绝" or (
                    not tag and body.startswith(("不了", "没空", "不去", "改天吧"))
                )
                answers[pending] = (day, dt if reject else None)
                pending = None
    base = {
        "窗口": [str(start), str(end)],
        "有效记录": len(data),
        "去重数量": len(rows) - len(set(rows)),
        "我主动": opens["me"],
        "对方主动": opens["other"],
        "回复样本": len(delays),
        "平均等待分钟": round(mean(x for _, x in delays), 2) if delays else None,
        "借口标注": excuses,
        "经典语录": dict(quotes),
    }
    enough = len(turns) >= 10 and len(delays) >= 3 and sum(opens.values()) >= 3
    if clown:
        total = sum(opens.values())
        idx = (
            round(
                65 * opens["me"] / total
                + min(20, mean(x for _, x in delays) / 6)
                + min(15, excuses * 3)
            )
            if enough
            else None
        )
        return dict(base, 小丑指数=idx)
    rank = sorted(hits.keys() | social.keys(), key=lambda n: (-hits[n], -social[n], n))
    target = focus or (rank[0] if rank else None)
    rejected = [dt for _, dt in answers.values() if dt]
    paired = set()
    for dt, who, tag, ns in timeline:
        if tag == "单独外出" and target in ns:
            when = datetime.fromisoformat(dt)
            if any(x.date() == when.date() and x < when for x in rejected):
                paired.add(str(when.date()))
    dates = sum(n == target for _, n in outings)
    first, second = (
        [x for d, x in delays if ((end - d.date()).days < 15) == flag]
        for flag in (False, True)
    )
    slower = min(len(first), len(second)) >= 3 and mean(second) >= max(
        30, 2 * mean(first)
    )
    scores = {
        "频繁提及": 15 if hits[target] >= 10 else 0,
        "回复变慢": 15 if slower else 0,
        "单独外出": min(20, 5 * dates),
        "同日拒约后外出": min(25, 7 * len(paired)),
        "动态关联": min(12, 4 * social[target]),
        "回避标注": min(7, 4 * avoid),
        "对方主动": -min(15, 5 * opens["other"]),
    }
    idx = max(0, min(100, sum(scores.values()))) if enough and target in rank else None
    return dict(
        base,
        人物=target,
        黄毛雷达=[
            dict(代称=n, 聊天30天=hits[n], 聊天7天=recent[n], 动态=social[n])
            for n in rank
        ],
        邀约=len(requests),
        拒绝=len(rejected),
        接受=len(answers) - len(rejected),
        未判定=len(requests) - len(answers),
        同日关联日期=sorted(paired),
        单独外出天数=dates,
        前后半月等待均值=[round(mean(a), 2) if a else None for a in (first, second)],
        计分=scores,
        牛头人指数=idx,
        等级=level(idx) if idx is not None else "资料不足",
        特征匹配度=(
            min(100, hits[target] + 7 * dates + 7 * social[target])
            if idx is not None
            else None
        ),
        事件回溯=timeline,
    )


def card(r, path):
    from html import escape

    n = r["牛头人指数"]
    if n is None:
        raise ValueError("资料不足，未生成卡片")
    target = r["人物"]
    person = next(a for a in r["黄毛雷达"] if a["代称"] == target)
    label = target if len(target) <= 7 else target[:6] + "…"
    pairs = [
        ("关联代称", escape(label)),
        ("近 30 天提及", str(person["聊天30天"]) + " 次"),
        ("拒绝邀约", str(r["拒绝"]) + " 次"),
        ("同日拒约后外出", str(len(r["同日关联日期"])) + " 天"),
    ]
    lines = "".join(
        f'<text x="570" y="{175+65*i}">{k}</text><text x="1110" y="{175+65*i}" text-anchor="end" fill="#c22142">{v}</text>'
        for i, (k, v) in enumerate(pairs)
    )
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 640" width="1200" height="640">
    <rect width="1200" height="640" fill="#171b26"/><rect x="28" y="28" width="1144" height="584" rx="32" fill="#fffafa"/>
    <g font-family="Microsoft YaHei,PingFang SC,Noto Sans CJK SC,sans-serif" font-size="32" font-weight="bold" fill="#232337">
    <text x="82" y="107">小丑 AI　 /　 牛头人 Skill</text>
    <text x="270" y="322" text-anchor="middle" fill="#be123c" font-size="154">{n}%</text>
    <text x="270" y="400" text-anchor="middle">牛头人指数</text>
    <path d="M510 130V420 M80 452H1120" stroke="#dad8df" stroke-width="3"/>{lines}
    <text x="600" y="519" text-anchor="middle" font-size="45" fill="#bf153e">「{r['等级']}」</text>
    <text x="600" y="576" text-anchor="middle" font-size="23">娱乐统计 · 非真实概率 · 分享前请检查代称</text></g></svg>"""
    if Path(path).suffix.lower() != ".svg":
        raise ValueError("卡片文件名须以 .svg 结尾")
    with open(path, "x", encoding="utf-8") as f:
        f.write(svg)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("files", nargs="+")
    p.add_argument("--people", default=DEFAULT, help="逗号分隔的代称列表，替换默认词表")
    p.add_argument("--focus", default="", help="指定关注代称")
    p.add_argument("--clown", action="store_true", help="只看自己的互动投入")
    p.add_argument("--json", action="store_true")
    p.add_argument("--card", help="新建本地 SVG 报告图，仅牛头人模式")
    args = p.parse_args()
    if args.card and args.clown:
        p.error("小丑模式请使用文本或 JSON")
    try:
        result = analyze(
            (row for path in args.files for row in read(path)),
            args.people,
            args.focus,
            args.clown,
        )
        if args.card:
            card(result, args.card)
    except (ValueError, OSError) as e:
        p.error(str(e))
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return
    print("小丑 AI ｜ 离线互动报告 · 娱乐指数不代表出轨概率")
    key = "小丑指数" if args.clown else "牛头人指数"
    print(
        key,
        "资料不足" if result[key] is None else str(result[key]) + "%",
        result.get("等级", ""),
    )
    for k, v in result.items():
        if k in (key, "等级", "事件回溯"):
            continue
        if k == "黄毛雷达":
            for item in v:
                print(
                    "  {代称} ｜30天 {聊天30天} 次 · 7天 {聊天7天} 次 · 动态 {动态} 条".format(
                        **item
                    )
                )
        elif k == "特征匹配度" and v is not None:
            print(k, str(v) + "%")
        else:
            print(
                k, "：", json.dumps(v, ensure_ascii=False) if v is not None else "未知"
            )
    print("仅统计已提供记录。未命中不代表没发生，同日事件不证明因果。")


if __name__ == "__main__":
    main()
