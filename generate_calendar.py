"""生成当前干支年及之后两个干支年的订阅日历。"""
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import sxtwl

GAN = "甲乙丙丁戊己庚辛壬癸"
ZHI = "子丑寅卯辰巳午未申酉戌亥"
GAN_ELEMENTS = dict(zip(GAN, "木木火火土土金金水水"))
ZHI_ELEMENTS = dict(zip(ZHI, "水土木木土火火土金金土水"))
BEIJING = timezone(timedelta(hours=8))
TERM_NAMES = {1: "小寒", 3: "立春", 5: "惊蛰", 7: "清明", 9: "立夏",
              11: "芒种", 13: "小暑", 15: "立秋", 17: "白露", 19: "寒露",
              21: "立冬", 23: "大雪"}


def month_boundaries(first_year, last_year):
    """寿星天文历返回北京时间；包含下一年立春，供末月结束边界使用。"""
    result = []
    day = date(first_year, 2, 1)
    while day < date(last_year + 1, 2, 10):
        lunar = sxtwl.fromSolar(day.year, day.month, day.day)
        if lunar.hasJieQi() and lunar.getJieQi() in TERM_NAMES:
            term = lunar.getJieQi()
            t = sxtwl.JD2DD(lunar.getJieQiJD())
            instant = datetime(int(t.Y), int(t.M), int(t.D), int(t.h), int(t.m), tzinfo=BEIJING) + timedelta(seconds=t.s)
            result.append((instant, TERM_NAMES[term]))
            if day.year == last_year + 1 and term == 3:
                break
        day += timedelta(days=1)
    assert len(result) == (last_year - first_year + 1) * 12 + 1
    assert result[0][1] == result[-1][1] == "立春"
    return result


def current_three_year_terms(now):
    now = now.astimezone(BEIJING)
    terms = month_boundaries(now.year - 1, now.year + 2)
    # 立春当天以实际交节时刻判断当前干支年。
    offset = 12 if now >= terms[12][0] else 0
    return terms[offset:offset + 37]


def day_ganzhi(day):
    # 公历 2000-01-07 为甲子日；逐日连续循环，不随农历月份重置。
    index = (day - date(2000, 1, 7)).days % 60
    return GAN[index % 10] + ZHI[index % 12]


def format_pillar(label, ganzhi):
    stem, branch = ganzhi
    return f"{label}柱：{ganzhi}（{stem}{GAN_ELEMENTS[stem]}·{branch}{ZHI_ELEMENTS[branch]}）"


def escape(value):
    return value.replace("\\", "\\\\").replace("\n", "\\n").replace(";", "\\;").replace(",", "\\,")


def fold(line):
    """RFC 5545：每物理行至多 75 个 UTF-8 字节，不拆开汉字。"""
    parts, current = [], ""
    for char in line:
        if len((current + char).encode("utf-8")) > 75:
            parts.append(current)
            current = " "
        current += char
    return "\r\n".join(parts + [current])


def event(day, kind, title, description, stamp, sequence=1):
    return [
        "BEGIN:VEVENT",
        f"UID:ganzhi-{kind}-{day:%Y%m%d}@ganzhi.calendar",
        "DTSTAMP:" + stamp,
        "LAST-MODIFIED:" + stamp,
        f"SEQUENCE:{sequence}",
        f"DTSTART;VALUE=DATE:{day:%Y%m%d}",
        f"DTEND;VALUE=DATE:{day + timedelta(days=1):%Y%m%d}",
        "SUMMARY:" + escape(title),
        "DESCRIPTION:" + escape(description),
        "TRANSP:TRANSPARENT",
        "STATUS:CONFIRMED",
        "END:VEVENT",
    ]


def write_calendar(filename, name, events, color):
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0",
        "PRODID:-//Ganzhi Calendar//ZH-CN",
        "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
        "X-WR-CALNAME:" + name,
        "X-WR-CALDESC:当前干支年及之后两个干支年；立春换年；北京时间交节；日干支按零点换日。",
        "X-WR-TIMEZONE:Asia/Shanghai", "X-APPLE-CALENDAR-COLOR:" + color,
    ]
    for item in events:
        lines.extend(item)
    lines.append("END:VCALENDAR")
    Path(filename).write_bytes(("\r\n".join(map(fold, lines)) + "\r\n").encode("utf-8"))


def main():
    instants = current_three_year_terms(datetime.now(BEIJING))
    # 日期以实际交节日期为准；详情中的时刻四舍五入至分钟。
    terms = [(instant.date(), (instant + timedelta(seconds=30)).strftime("%H:%M"), term)
             for instant, term in instants]
    start, end = terms[0][0], terms[-1][0]
    first_year = start.year
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    daily, monthly = [], []
    for index, (day, clock, term) in enumerate(terms[:-1]):
        iso = day.isoformat()
        year_index = first_year + index // 12 - 4
        year = GAN[year_index % 10] + ZHI[year_index % 12]
        month = GAN[(2 * (year_index % 5) + 2 + index % 12) % 10] + ZHI[(2 + index % 12) % 12]
        following = terms[index + 1]
        monthly.append(event(day, "month", f"{month}月",
            f"{year}年 · {month}月开始\n节气：{term}\n交节：{iso} {clock}（北京时间，约至分钟）\n"
            f"本月到下一交节：{following[0]} {following[1]}（北京时间）\n"
            "以十二节划分流月，不按农历初一。全天事件标记交节所在日期，实际从上述时刻起换月。\n"
            "节气来源：寿星天文历 sxtwl 2.0.7。", stamp))
        # 每日事件为全天事件，交节当天显示交节后的年、月干支。
        year_line = format_pillar("年", year)
        month_line = format_pillar("月", month)
        while day < following[0]:
            day_name = day_ganzhi(day)
            description = "\n".join((year_line, month_line, format_pillar("日", day_name)))
            daily.append(event(day, "day", day_name, description, stamp, sequence=3))
            day += timedelta(days=1)
    write_calendar("ganzhi.ics", "干支", daily + monthly, "#8E5AC7")
    print(f"已生成 {start} 至 {end - timedelta(days=1)}：{len(daily)} 条每日事件、{len(monthly)} 条流月事件。")


if __name__ == "__main__":
    main()
