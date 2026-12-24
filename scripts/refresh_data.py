#!/usr/bin/env python3
"""Refresh QDII fund data snapshot (data.json).

Sources (public, low-frequency, once per weekday morning):
- 天天基金/东方财富: fundmobapi FundMNBaseInfo (status/fees) +
  fund.eastmoney.com/<code>.html (单日累计购买上限)
- 蚂蚁基金 fund123.cn: saleStatus only (支付宝在售标记，无限额数字)
- 腾讯行情 qt.gtimg.cn: ETF price; premium vs IOPV field when present,
  otherwise keep previous ETF snapshot.
Direct-sales (直销) differences are curated manually in data.json
(directLimits) from fund-company announcements; this script preserves
them and flags needsReview when agency limit changed since verification.
"""
import json, re, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data.json"
UA = {"User-Agent": "Mozilla/5.0", "Referer": "https://fund.eastmoney.com/"}

# code, index, company, shareClass, directOnly
POOL = [
 ("270042","nasdaq","广发","A",0),("006479","nasdaq","广发","C",0),
 ("040046","nasdaq","华安","A",0),("014978","nasdaq","华安","C",0),
 ("161130","nasdaq","易方达","A",0),("012870","nasdaq","易方达","C",0),
 ("000834","nasdaq","大成","A",0),("008971","nasdaq","大成","C",0),
 ("016452","nasdaq","南方","A",0),("016453","nasdaq","南方","C",0),
 ("018043","nasdaq","天弘","A",0),("018044","nasdaq","天弘","C",0),
 ("015299","nasdaq","华夏","A",0),("015300","nasdaq","华夏","C",0),
 ("019547","nasdaq","招商","A",0),("019548","nasdaq","招商","C",0),
 ("016532","nasdaq","嘉实","A",0),("016533","nasdaq","嘉实","C",0),
 ("018966","nasdaq","汇添富","A",0),("018967","nasdaq","汇添富","C",0),
 ("539001","nasdaq","建信","A",0),("012752","nasdaq","建信","C",0),
 ("019736","nasdaq","宝盈","A",0),("019737","nasdaq","宝盈","C",0),
 ("019441","nasdaq","万家","A",0),("019442","nasdaq","万家","C",0),
 ("019524","nasdaq","华泰柏瑞","A",0),("019525","nasdaq","华泰柏瑞","C",0),
 ("016055","nasdaq","博时","A",0),("016057","nasdaq","博时","C",0),
 ("160213","nasdaq","国泰","A",0),
 ("019172","nasdaq","摩根","A",0),("019173","nasdaq","摩根","C",0),
 ("050025","sp500","博时","A",0),("006075","sp500","博时","C",0),
 ("161125","sp500","易方达","A",0),("012860","sp500","易方达","C",0),
 ("017641","sp500","摩根","A",0),("019305","sp500","摩根","C",0),
 ("018064","sp500","华夏","A",0),("018065","sp500","华夏","C",0),
 ("017028","sp500","国泰","A",0),("017030","sp500","国泰","C",0),
 ("007721","sp500","天弘","A",0),("007722","sp500","天弘","C",0),
 ("021000","nasdaq","南方","I",1),("021778","nasdaq","广发","F",1),
 ("096001","sp500ew","大成","A",0),("008401","sp500ew","大成","C",0),
 ("519981","sp100ew","长信","RMB",0),
]
ETFS = [("513100","nasdaq"),("159941","nasdaq"),("513300","nasdaq"),
 ("159696","nasdaq"),("513110","nasdaq"),("159659","nasdaq"),
 ("159513","nasdaq"),("159501","nasdaq"),("159660","nasdaq"),
 ("513870","nasdaq"),("513390","nasdaq"),("159632","nasdaq"),
 ("513500","sp500"),("159612","sp500"),("513650","sp500"),("159655","sp500")]

def get(url, timeout=20, encoding="utf-8"):
    last = None
    for _ in range(3):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode(encoding, "ignore")
        except Exception as e:
            last = e
    raise last

def pct(s):
    if s in (None, "", "--"): return None
    return float(str(s).replace("%", ""))

def fetch_fund(code):
    info = json.loads(get(
        "https://fundmobapi.eastmoney.com/FundMNewApi/FundMNBaseInfo"
        f"?FCODE={code}&deviceid=qdii-site&plat=Android&product=EFund&version=1"))["Datas"]
    status = info.get("SGZT", "")
    limit = None
    try:
        html = get(f"https://fund.eastmoney.com/{code}.html")
        m = re.search(r"单日累计购买上限([\d.]+)元", html)
        if m: limit = float(m.group(1))
    except Exception:
        pass
    alipay = "unknown"
    try:
        page = get(f"https://www.fund123.cn/matiaria?fundCode={code}")
        m = re.search(r'"saleStatus":"([^"]+)"', page)
        if m:
            alipay = {"正常申购": "on_sale", "暂停销售": "paused"}.get(m.group(1), "not_sold")
    except Exception:
        pass
    available = "暂停" not in status
    return {
        "code": code, "name": info.get("SHORTNAME", code),
        "nav": float(info["DWJZ"]) if info.get("DWJZ") else None,
        "statusText": status, "available": available,
        "dailyLimit": limit if available else limit,
        "limitState": "capped" if limit else "unknown",
        "mgmtFee": pct(info.get("MGREXP")), "custodyFee": pct(info.get("TRUSTEXP")),
        "salesFee": pct(info.get("SALESEXP")), "subscriptionFee": pct(info.get("RATE")),
        "minSubscription": float(info["MINSG"]) if info.get("MINSG") else None,
        "alipayStatus": alipay,
    }

def fetch_etfs(old):
    """Tencent quote: fields[3]=price, fields[78]=IOPV (ETF), fields[30]=time.
    On any failure keep previous snapshot entries."""
    try:
        q = ",".join(("sh" if c.startswith("5") else "sz") + c for c, _ in ETFS)
        text = get(f"https://qt.gtimg.cn/q={q}", timeout=25, encoding="gbk")
        out = []
        for code, idx in ETFS:
            m = re.search(rf'v_(?:sh|sz){code}="([^"]+)"', text)
            if not m: continue
            f = m.group(1).split("~")
            price = float(f[3]); iopv = float(f[78]) if len(f) > 78 and f[78] else None
            if not iopv: continue
            out.append({"code": code, "index": idx, "name": f[1], "price": price,
                        "iopv": iopv, "premiumPct": round((price / iopv - 1) * 100, 2),
                        "quoteTime": f[30] if len(f) > 30 else ""})
        return out if len(out) >= 8 else old
    except Exception as e:
        print(f"ETF fetch failed, keeping old: {e}", file=sys.stderr)
        return old

def main():
    old = json.loads(DATA.read_text()) if DATA.exists() else {}
    old_funds = {f["code"]: f for f in old.get("funds", [])}
    funds, failed = [], 0
    def job(item):
        code, idx, company, share, direct_only = item
        try:
            f = fetch_fund(code)
        except Exception as e:
            print(f"{code} failed: {e}", file=sys.stderr)
            if code not in old_funds: return None
            f = dict(old_funds[code])
        f.update(index=idx, company=company, shareClass=share,
                 directOnly=bool(direct_only))
        if direct_only:
            f["available"] = True
        return f
    with ThreadPoolExecutor(max_workers=8) as ex:
        for f in ex.map(job, POOL):
            if f: funds.append(f)
            else: failed += 1
    direct = old.get("directLimits") or json.loads((ROOT/"scripts"/"direct_limits.json").read_text())
    by_code = {f["code"]: f for f in funds}
    for d in direct:
        cur = by_code.get(d["code"], {}).get("dailyLimit")
        d["needsReview"] = cur != d.get("agencyLimitAtVerify")
    data = {
        "fetchedAt": datetime.now(timezone.utc).isoformat(),
        "source": "天天基金/东方财富（代销口径）+ 蚂蚁基金在售标记 + 腾讯行情ETF溢价；直销限额为基金公司公告人工核验",
        "funds": funds, "etfs": fetch_etfs(old.get("etfs", [])),
        "directLimits": direct, "failedFunds": failed,
    }
    DATA.write_text(json.dumps(data, ensure_ascii=False, indent=1))
    print(f"OK funds={len(funds)} failed={failed} etfs={len(data['etfs'])}")

if __name__ == "__main__":
    main()
