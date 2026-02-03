#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
main_cookie.py 南科大 TIS 成绩查询脚本（手动填 Cookie 版本）
@author: CodeAlan
@date: 2026-01-23

适用场景：
- CAS 登录触发验证码/二次认证，脚本无法自动登录
- 你已在浏览器登录 TIS，可从开发者工具复制 tis.sustech.edu.cn 域 cookie
"""

# ================== 用户配置区（手动填写） ==================
# 从浏览器里复制 tis.sustech.edu.cn 域的 Cookie：
# 需要至少包含：route=...; JSESSIONID=...
TIS_ROUTE = "填这里"
TIS_JSESSIONID = "填这里"

# 个人成绩查询抓包为 02（如你抓包不同，以你的为准）
ROLE_CODE = "02"
# ============================================================

import urllib3
import requests

urllib3.disable_warnings()

BASE = "https://tis.sustech.edu.cn"
GO_URL = f"{BASE}/cjgl/grcjcx/go/2"
PDSC_URL = f"{BASE}/component/pdsc"
GRADE_URL = f"{BASE}/cjgl/grcjcx/grcjcx"
XSZD_URL = f"{BASE}/cjgl/grcjcx/xszd"
GPA_URL = f"{BASE}/cjgl/grcjcx/getgpa"

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/144.0.0.0 Safari/537.36 Edg/144.0.0.0"


def _wcswidth(s: str) -> int:
    s = "" if s is None else str(s)
    return sum(2 if ord(ch) > 127 else 1 for ch in s)


def _pad(s: str, width: int) -> str:
    s = "" if s is None else str(s)
    return s + " " * max(0, width - _wcswidth(s))


def build_session(route: str, jsessionid: str) -> requests.Session:
    s = requests.Session()
    s.verify = False
    s.headers.update({
        "User-Agent": UA,
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8,en-GB;q=0.7,en-US;q=0.6",
        "Connection": "keep-alive",
    })
    # 注入 tis 域 cookie
    s.cookies.set("route", route, domain="tis.sustech.edu.cn", path="/")
    s.cookies.set("JSESSIONID", jsessionid, domain="tis.sustech.edu.cn", path="/")
    return s


def open_grade_page_and_set_role(s: requests.Session):
    """
    复刻浏览器点击“个人成绩查询”的关键前置步骤：
    1) GET go/2
    2) POST component/pdsc: qxdm=00315&jsdm=02
    """
    # 1) 打开成绩页面
    r1 = s.get(
        GO_URL,
        headers={
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
            "Referer": f"{BASE}/authentication/main",
            "Upgrade-Insecure-Requests": "1",
        },
        timeout=15,
        allow_redirects=True,
    )
    if r1.status_code != 200:
        raise RuntimeError(f"go/2 failed: HTTP {r1.status_code} {r1.text[:120]}")

    # 2) pdsc 设角色
    r2 = s.post(
        PDSC_URL,
        headers={
            "Accept": "*/*",
            "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
            "Origin": BASE,
            "Referer": f"{BASE}/authentication/main",
            "X-Requested-With": "XMLHttpRequest",
        },
        data=f"qxdm=00315&jsdm={ROLE_CODE}",
        timeout=15,
    )
    if r2.status_code != 200:
        raise RuntimeError(f"pdsc failed: HTTP {r2.status_code} {r2.text[:120]}")


def fetch_xszd(s: requests.Session):
    """可选：浏览器通常会先调一次"""
    s.post(
        XSZD_URL,
        headers={
            "Accept": "*/*",
            "Origin": BASE,
            "Referer": GO_URL,
            "RoleCode": ROLE_CODE,
            "X-Requested-With": "XMLHttpRequest",
        },
        timeout=15,
    )


def fetch_gpa(s: requests.Session) -> dict:
    """GPA 汇总：POST 空 body"""
    r = s.post(
        GPA_URL,
        headers={
            "Accept": "*/*",
            "Origin": BASE,
            "Referer": GO_URL,
            "RoleCode": ROLE_CODE,
            "X-Requested-With": "XMLHttpRequest",
        },
        timeout=15,
    )
    ct = (r.headers.get("Content-Type") or "").lower()
    if r.status_code != 200 or "application/json" not in ct:
        raise RuntimeError(f"getgpa not json: HTTP {r.status_code} CT={r.headers.get('Content-Type')} {r.text[:160]}")
    return r.json()


def fetch_grades(s: requests.Session, page_size: int = 50) -> list:
    """成绩列表：按抓包 payload，自动翻页"""
    all_rows = []
    current = 1
    base_payload = {
        "xn": None,
        "xq": None,
        "kcmc": None,
        "cxbj": "-1",
        "pylx": "2",
        "current": 1,
        "pageSize": page_size,
        "sffx": None,
    }

    while True:
        payload = dict(base_payload)
        payload["current"] = current

        r = s.post(
            GRADE_URL,
            headers={
                "Accept": "application/json, text/javascript, */*; q=0.01",
                "Content-Type": "application/json",
                "Origin": BASE,
                "Referer": GO_URL,
                "RoleCode": ROLE_CODE,
                "X-Requested-With": "XMLHttpRequest",
            },
            json=payload,
            timeout=15,
        )

        ct = (r.headers.get("Content-Type") or "").lower()
        if r.status_code != 200 or "application/json" not in ct:
            raise RuntimeError(f"grcjcx not json: HTTP {r.status_code} CT={r.headers.get('Content-Type')} {r.text[:160]}")

        data = r.json()
        if data.get("code") != 200:
            raise RuntimeError(f"grcjcx failed: code={data.get('code')} msg={data.get('msg') or data.get('msg_en')}")

        content = data.get("content") or {}
        lst = content.get("list") or []
        all_rows.extend(lst)

        if content.get("isLastPage") is True or content.get("hasNextPage") is False:
            break
        if not lst:
            break

        pages = content.get("pages")
        if isinstance(pages, int) and current >= pages:
            break

        current += 1

    return all_rows


def print_summary(gpa: dict):
    g = gpa.get("GPA", "-")
    pm = gpa.get("PM", "-")
    zrs = gpa.get("ZRS", "-")
    hdxf = gpa.get("HDXF", "-")
    tgkc = gpa.get("TGKC", "-")
    pmfw = gpa.get("PM_FW", gpa.get("BL", "-"))

    print("GPA 概览")
    print(f"  GPA: {g}    排名: {pm}/{zrs}    排名范围(%): {pmfw}")
    print(f"  获得学分: {hdxf}    通过课程数: {tgkc}")
    print()


def print_grades_table(rows: list):
    if not rows:
        print("（没有查到成绩）")
        return

    rows = sorted(rows, key=lambda r: (r.get("xnxq") or "", r.get("kcdm") or "", r.get("kcmc") or ""))

    lines_by_sem = {}
    for r in rows:
        sem = r.get("xnxqmc") or r.get("xnxq") or "未知学期"
        course = f"{r.get('kcdm') or '-'} {r.get('kcmc') or '-'}"
        xf = "-" if r.get("xf") is None else str(r.get("xf"))
        zpcj = r.get("zpcj") or r.get("xszscj") or "-"
        xscj = r.get("xscj") or "-"
        pm_, zrs_ = r.get("pm"), r.get("zrs")
        rank = f"{pm_}/{zrs_}" if pm_ and zrs_ else "-"
        khfs = r.get("khfs") or "-"
        kcxz = r.get("kcxz") or "-"

        lines_by_sem.setdefault(sem, []).append({
            "课程": course,
            "学分": xf,
            "总评": str(zpcj),
            "等级": str(xscj),
            "排名": rank,
            "考核": khfs,
            "性质": kcxz,
        })

    cols = ["课程", "学分", "总评", "等级", "排名", "考核", "性质"]

    colw = {c: _wcswidth(c) for c in cols}
    for ls in lines_by_sem.values():
        for row in ls:
            for c in cols:
                colw[c] = max(colw[c], _wcswidth(row.get(c, "")))

    def sep(ch="─", mid="┼"):
        return mid.join(ch * (colw[c] + 2) for c in cols)

    top = "┌" + sep("─", "┬") + "┐"
    mid = "├" + sep("─", "┼") + "┤"
    bot = "└" + sep("─", "┴") + "┘"
    header = "│" + "│".join(f" {_pad(c, colw[c])} " for c in cols) + "│"

    total = sum(len(v) for v in lines_by_sem.values())
    print(f"共 {total} 条成绩\n")

    for sem in sorted(lines_by_sem.keys()):
        print(f"【{sem}】")
        print(top)
        print(header)
        print(mid)
        for row in lines_by_sem[sem]:
            line = "│" + "│".join(f" {_pad(row[c], colw[c])} " for c in cols) + "│"
            print(line)
        print(bot)
        print()


def main():
    if not TIS_ROUTE or not TIS_JSESSIONID or "填这里" in (TIS_ROUTE, TIS_JSESSIONID):
        print("✗ 请先在脚本最前面的配置区填写 TIS_ROUTE / TIS_JSESSIONID")
        print("  获取方法：浏览器登录 TIS -> 开发者工具 Network -> 任选一个 tis 请求 -> Headers -> Cookie")
        print("  复制其中的 route=... 和 JSESSIONID=... 填入即可")
        return

    s = build_session(TIS_ROUTE, TIS_JSESSIONID)

    # 模拟浏览器点击“个人成绩查询”
    open_grade_page_and_set_role(s)

    # 可选：先调 xszd（浏览器会调）
    fetch_xszd(s)

    # GPA + 成绩
    gpa = fetch_gpa(s)
    rows = fetch_grades(s, page_size=150)

    print_summary(gpa)
    print_grades_table(rows)


if __name__ == "__main__":
    main()
