"""入れ替え戦の結果を日本ラクロス協会の日程表から読み取り、data/results.json に反映する。

最新シーズン（seasons[0]）にまだ up / down / stay の記録がなければ、
その年の関東学生リーグ（男子）日程表から帝京大学の入れ替え戦を探し、
スコアが入っていれば昇格・降格・残留を書き込む。サイトの「○部所属」はこの記録から自動で変わる。
日程表の列の並びは年によって違うので、列の位置ではなく中身で読み取る。

使い方: python check_playoff.py [results.json のパス]
"""
import csv
import io
import json
import re
import sys
import urllib.request

TEAM = "帝京"
RESULTS = sys.argv[1] if len(sys.argv) > 1 else "data/results.json"
UA = {"User-Agent": "Mozilla/5.0 (cavaliers-site results checker)"}


def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8")


def kanto_sheet_csv(year):
    page = get(f"https://www.lacrosse.gr.jp/event/{year}-collegiate-leagues/")
    i = page.find("関東学生ラクロスリーグ")
    if i < 0:
        raise SystemExit(f"{year}年のページに関東学生リーグが見つかりません")
    # 関東の見出しの直後にある最初の表が「男子・日程表＆結果」
    m = re.search(r'docs\.google\.com/spreadsheets/d/([\w-]+)([^"]*)"', page[i:])
    if not m:
        raise SystemExit("関東男子の日程表リンクが見つかりません")
    sheet, rest = m.groups()
    g = re.search(r"gid=(\d+)", rest)
    return get(f"https://docs.google.com/spreadsheets/d/{sheet}/export?format=csv&gid={g.group(1) if g else 0}")


def is_team(c):
    c = c.strip()
    return bool(c) and not re.fullmatch(r"[\d:：/\-－—（）()月火水木金土日祝 ]*", c)


def main():
    with open(RESULTS, encoding="utf-8") as f:
        data = json.load(f)
    s = data["seasons"][0]
    if any(k in s for k in ("up", "down", "stay")):
        print(f"{s['y']}年はすでに結果が記録済みです。何もしません。")
        return
    dm = re.match(r"(\d)部\s*([A-ZＡ-Ｚ])?", s.get("div", ""))
    if not dm:
        raise SystemExit(f"所属の部が読み取れません: {s.get('div')!r}")
    n = int(dm.group(1))
    rank = int(re.match(r"\d+", s.get("rank", "0位")).group())
    # 例: 2部A6位（対戦相手が決まる前の日程表での書き方）
    placeholder = f"{n}部{dm.group(2) or ''}{rank}位" if rank else None

    def ours(c):
        c = c.replace(" ", "").replace("　", "")
        return TEAM in c or (placeholder is not None and c == placeholder)

    month = ""
    last_date = ""
    found = None
    for row in csv.reader(io.StringIO(kanto_sheet_csv(s["y"]))):
        cells = [c.strip() for c in row]
        # 日付: 「12/19（土）」の形か、「月」「日」が別の列（月は空欄なら前の行と同じ）
        tcol = next((i for i, c in enumerate(cells) if re.fullmatch(r"\d{1,2}[:：]\d{2}", c)), None)
        date = None
        for c in cells[: tcol if tcol is not None else len(cells)]:
            dmm = re.match(r"(\d{1,2})/(\d{1,2})", c)
            if dmm:
                month, date = dmm.group(1), f"{dmm.group(1)}/{dmm.group(2)}"
                break
        if date is None and tcol is not None:
            nums = [c for c in cells[:tcol] if re.fullmatch(r"\d{1,2}", c)]
            if len(nums) >= 2:
                month = nums[-2]
            if nums:
                date = f"{month}/{nums[-1]}" if month else nums[-1]
        if date:
            last_date = date
        else:
            date = last_date  # 日付が空欄の行は前の行と同じ日

        if not any("入れ替え" in c or "入替" in c for c in cells):
            continue
        idx = next((i for i, c in enumerate(cells) if ours(c)), None)
        if idx is None:
            continue
        if idx > 0 and is_team(cells[idx - 1]) and "入れ替え" not in cells[idx - 1] and not re.search(r"\d部", cells[idx - 1]):
            home_i, away_i = idx - 1, idx
        else:
            home_i, away_i = idx, idx + 1
        tail = "|".join(cells[away_i + 1:])
        sc = re.search(r"(?:^|\|)\s*(\d+)\s*(?:\|\s*)?[-－]\s*(?:\|\s*)?(\d+)\s*(?:\||$)", tail)
        venue = cells[away_i + 1] if away_i + 1 < len(cells) else ""
        found = (date or "", cells[home_i], cells[away_i], venue, sc, home_i == idx)

    if not found:
        print(f"{s['y']}年の帝京大学の入れ替え戦は日程表にありません。何もしません。")
        return
    date, home, away, venue, sc, we_home = found
    if not sc:
        print(f"入れ替え戦（{date}）のスコアはまだ入っていません。")
        return
    a, b = int(sc.group(1)), int(sc.group(2))
    gf, ga = (a, b) if we_home else (b, a)
    opp = away if we_home else home
    if gf == ga:
        raise SystemExit(f"同点（{a}-{b}）で勝敗が判断できません。手で記録してください。")
    win = gf > ga

    # 部の上位（1〜3位）なら昇格をかけた側、下位なら残留をかけた側
    challenger = rank <= 3 and n > 1
    if challenger:
        key, new = ("up", n - 1) if win else ("stay", n)
        upper, lower = n - 1, n
    else:
        key, new = ("stay", n) if win else ("down", n + 1)
        upper, lower = n, n + 1

    s[key] = True
    s["outcome"] = {
        "up": f"入れ替え戦に勝って{new}部昇格",
        "down": f"入れ替え戦に敗れて{new}部へ",
        "stay": f"入れ替え戦に{'勝って' if win else '敗れて'}{new}部残留",
    }[key]
    if not any(g[1] for g in s["g"] if g[0] == date):
        s["g"].append([date, f"{upper}部・{lower}部入れ替え戦", opp, gf, ga, venue,
                       {"up": f"{new}部昇格", "down": f"{new}部降格", "stay": f"{new}部残留"}[key]])

    with open(RESULTS, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(f"記録しました: {s['y']}年 {s['outcome']}（{gf}-{ga} vs {opp}）")


if __name__ == "__main__":
    main()
