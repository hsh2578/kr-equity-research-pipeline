"""증권사 리포트 스타일 차트 — research_notes/chart_style_spec.md(20개 증권사 도표 394개 실측) 사양.

- 지면 크기 그대로 그린다: 본문폭 12.5×6.0cm, 2단 8.2×5.9cm, 300dpi. Word에도 같은 cm로 넣어 배율 1.0(build_docx).
- 글자 7pt 하나, 축선 0.25pt 검정, 격자 없음, 눈금 바깥 2.2pt, x눈금은 카테고리 사이.
- 색: 남색 P1 #004C94 · 연하늘 P2 #C9DCFF · 엑셀 회색. 적층은 엑셀 파랑 그라데이션+회색. 보색 쌍 금지.
- x라벨 '1Q25'·'2025', 회전 없음(많으면 건너뜀). 값 라벨: 10개 이하 전부, 11~16개 처음·끝, 17개 이상 없음.
- 이중축(막대+비율 선)은 증권사 관행대로 쓰되, 보조축은 0 근처부터 딱 떨어지는 눈금, 선은 위 40%에.
- 제목·출처는 그림 밖(Word 캡션 '도표 N.'과 출처 줄). 출처는 그림 옆 .json에 저장.

    python charts.py 290550      → data/{코드}/charts/*.png
"""
import json
import math
import re
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.ticker import FuncFormatter, MaxNLocator  # noqa: E402

CM = 1 / 2.54
from matplotlib import font_manager as _fm  # noqa: E402
_NOTO = Path(__import__("os").environ.get("LOCALAPPDATA", "")) / "Microsoft/Windows/Fonts"
for _w in ("Regular", "Medium", "Bold"):  # 정적 Noto Sans KR(굵기별). 없으면 맑은 고딕으로 대체
    if (_NOTO / f"NotoSansKR-{_w}.otf").exists():
        _fm.fontManager.addfont(str(_NOTO / f"NotoSansKR-{_w}.otf"))
FONT = "Noto Sans KR" if (_NOTO / "NotoSansKR-Medium.otf").exists() else "Malgun Gothic"
TXT = "#404040"                                                     # 글자: 짙은 회색(IBK·KB 지면)
plt.rcParams.update({
    "font.family": FONT, "font.weight": "medium", "font.size": 7, "axes.unicode_minus": False, "text.color": TXT,
    "axes.linewidth": 0.5, "axes.edgecolor": "#8C8C8C", "axes.grid": False, "axes.labelcolor": TXT,
    "axes.spines.top": False, "axes.spines.right": False,
    "xtick.labelsize": 6.5, "ytick.labelsize": 6.5, "xtick.color": TXT, "ytick.color": TXT,
    "xtick.direction": "out", "ytick.direction": "out",
    "xtick.major.size": 2.0, "ytick.major.size": 2.0, "xtick.minor.size": 2.0,
    "xtick.major.width": 0.5, "ytick.major.width": 0.5, "xtick.minor.width": 0.5,
    "xtick.major.pad": 2.5, "ytick.major.pad": 2,
    "legend.fontsize": 6.5, "legend.frameon": False, "legend.handlelength": 0.9, "legend.handleheight": 0.9,
    "legend.handletextpad": 0.4, "legend.columnspacing": 1.4, "legend.borderaxespad": 0.1,
    "lines.linewidth": 1.0, "lines.markersize": 3.0, "lines.markeredgewidth": 0.8,
    "patch.linewidth": 0, "figure.dpi": 300, "savefig.dpi": 300,
})
DATA = Path(__file__).resolve().parent / "data"
NAVY, BLUE, SKY = "#1F3864", "#2F5597", "#9DC3E6"
P1, P2, P1L = BLUE, SKY, "#8FAADC"
G1, G2, G3 = "#A6A6A6", "#BFBFBF", "#D9D9D9"
BARS = [BLUE, SKY, G1, NAVY, G3]                                    # 단일·묶음 막대: 파랑 → 옅은 하늘 → 회색
STACK = [G1, SKY, BLUE, G3, "#7F7F7F", "#F2F2F2"]                   # 적층: 기존 사업 회색, 성장 사업 하늘·파랑(IBK 그림6)
DARK = {BLUE, NAVY, "#7F7F7F"}                                      # 안쪽 글자를 흰색으로
LINES = [NAVY, "#7F7F7F", "#8FAADC"]                                # 선: 남색 → 회색 → 옅은 파랑
SIZE = {"body": (12.5, 6.0), "half": (8.2, 5.9), "full": (17.0, 7.0)}
BY = "자체 정리"


def qlabel(q):  # 2026Q3 -> 3Q26
    return f"{q[-1]}Q{q[2:4]}"


def _unit(title):
    m = re.search(r"\(([^)]*?(억원|조원|원|개|점|대|톤|명|장|배|달러|건|%)[^)]*)\)", title)  # '(천 개)', '(억원)', '(장)' 등 괄호 속 단위
    return f"({m.group(1)})" if m else ""


PCT = re.compile(r"률|율|비중|비율|대비|점유|마진|%")


def _line_unit(lines, given=None):
    """선 계열의 단위: 지정값 → 선 이름 괄호 속 단위 → 비율 이름(…률·비중·대비)이면 (%) → 없으면 빈칸.
    예전엔 무조건 (%)라 단가 선이 '21431.0%'로 찍혔다(피엠티)."""
    if given is not None:
        return given
    for lab, _ in lines:
        u = _unit(lab)
        if u:
            return "(%)" if "%" in u else u
    return "(%)" if any(PCT.search(lab) for lab, _ in lines) else ""


def _nice(x):
    """x 이상인 가장 작은 '딱 떨어지는' 값(1·2·2.5·5·10 × 10^e)."""
    if x <= 0:
        return 1
    e = 10 ** math.floor(math.log10(x))
    return next(s * e for s in (1, 2, 2.5, 5, 10) if s * e >= x - 1e-12)


def _shown(n, i):
    """값 라벨을 다는 위치: 10개 이하 전부, 11~16개 처음·끝, 그 이상 없음."""
    return n <= 12 or (n <= 20 and i in (0, n - 1))  # 12칸까지 전부(겹침은 _declutter가 정리)


def _fmt(v, pct=False, decimals=None):
    d = decimals if decimals is not None else (1 if pct else 0)
    v = 0.0 if abs(v) < 0.5 * 10 ** -d else v  # '-0' 표시 방지
    if math.isfinite(v):  # 사사오입 — 표(facts_calc._half_up)와 같게: 8.25가 도표 8.2·표 8.3으로 갈렸다(2026-12-09 두산테스나)
        from decimal import ROUND_HALF_UP, Decimal
        v = float(Decimal(repr(float(v))).quantize(Decimal(1).scaleb(-d), rounding=ROUND_HALF_UP))
    return f"{v:,.{d}f}" if (decimals is not None or not pct) else f"{v:.1f}"


def _keep_inside(fig):
    """축 단위 글자('(원/달러)', '(백만달러)')가 그림 밖으로 나가면 안쪽으로 민다 — 저장할 때 잘렸다(동성화인텍 2026-12-19)."""
    r = fig.canvas.get_renderer()
    for t in (t for a in fig.axes for t in a.texts if t.get_gid() == "unit"):
        bb, (dx, dy), pad = t.get_window_extent(r), t.xyann, 0.05 * CM * fig.dpi
        shift = max(pad - bb.x0, 0) - max(bb.x1 - (fig.bbox.width - pad), 0)
        t.xyann = (dx + shift * 72 / fig.dpi, dy)


def _declutter(fig):
    """그린 뒤 라벨이 다른 라벨·선의 원·범례와 겹치는지 픽셀로 재서, 다른 자리로 옮긴다. 모든 자리가 막히면 그때만 숨긴다.
    우선순위: 선 라벨 > 막대 합계 > 칸 안 값, 같은 종류면 오른쪽(최근)부터."""
    from matplotlib.lines import Line2D
    from matplotlib.transforms import Bbox
    r = fig.canvas.get_renderer()
    order = {"lab_bar": 0, "lab_line": 1, "lab_seg": 2}
    labs = [t for a in fig.axes for t in a.texts if t.get_gid() in order and t.get_visible()]
    labs.sort(key=lambda t: (order[t.get_gid()], -t.xy[0]))
    bl = [t for t in labs if t.get_gid() == "lab_bar"]
    if bl and len(fig.axes[0].containers) > 1 and not any(t.get_gid() == "lab_seg" for t in labs):
        # 나란한 막대: 라벨이 막대보다 넓으면 옆 막대·라벨과 부딪쳐 막대 속으로 밀린다 — 막대 폭에 맞춰 글자를 함께 줄인다(최소 5.5pt)
        bw = min(p.get_window_extent(r).width for p in fig.axes[0].patches)
        ratio = bw / 1.12 / max(t.get_window_extent(r).width for t in bl)   # 겹침 판정 여유 1.1배
        for t in bl:
            t.set_fontsize(max(t.get_fontsize() * min(ratio, 1), 5.5))
    placed = [lg.get_window_extent(r) for lg in fig.legends]
    bars_bb = [p.get_window_extent(r) for a in fig.axes for p in a.patches if p.get_height() and p.get_width() < 1]
    rad = 3.4 * fig.dpi / 72  # 선 위 원의 반지름(픽셀)
    for a in fig.axes:
        for ln in a.get_lines():
            if isinstance(ln, Line2D) and ln.get_marker() not in (None, "", "None"):
                for px, py in a.transData.transform(list(zip(*ln.get_data()))):
                    placed.append(Bbox([[px - rad, py - rad], [px + rad, py + rad]]))
            pts = a.transData.transform([(x_, y_) for x_, y_ in zip(*ln.get_data()) if y_ == y_ and y_ is not None])
            for (x0, y0), (x1, y1) in zip(pts[:-1], pts[1:]):  # 선분도 장애물(라벨이 다른 선 위에 얹히지 않게)
                for k in range(1, 12):
                    px, py = x0 + (x1 - x0) * k / 12, y0 + (y1 - y0) * k / 12
                    placed.append(Bbox([[px - 1.5, py - 1.5], [px + 1.5, py + 1.5]]))
    area = fig.axes[0].get_window_extent(r)
    cands = {"lab_line": [((0, 3.5), "bottom"), ((0, -4.5), "top"), ((0, 10), "bottom"), ((0, -11), "top"), ((-6, 0), "center"), ((6, 0), "center")],
             "lab_bar": [((0, 2), "bottom"), ((0, -2), "top"), ((0, 8), "bottom")],  # 선의 원이 막대 끝을 가리면 한 칸 더 바깥  # 막대 끝 바깥 → 막혔으면 막대 끝 안쪽
             "lab_seg": [((0, 0), "center")]}
    def fits(t, dx, dy, va):
        t.xyann = (dx, dy)
        t.set_va(va)
        t.set_ha("left" if dx > 0 else "right" if dx < 0 else "center")
        bb = t.get_window_extent(r).expanded(1.1, 1.08)
        ok_area = bb.y0 >= area.y0 - 1 and bb.y1 <= area.y1 + 14 and bb.x0 >= area.x0 + 2 and bb.x1 <= area.x1 + 30
        return bb if ok_area and not any(bb.overlaps(p) for p in placed + bars_bb) else None

    # 한 선의 라벨은 되도록 같은 쪽(전부 위 또는 전부 아래)에 둔다 — 점마다 위아래로 오가면 읽기 어렵다
    done = set()
    groups = {}
    for t in labs:
        if t.get_gid() == "lab_line":
            groups.setdefault((id(t.axes), str(t.get_color())), []).append(t)
    for g in groups.values():
        for (dx, dy), va in cands["lab_line"][:2]:
            saved = list(placed)
            bbs = []
            for t in g:
                bb = fits(t, dx, dy, va)
                if bb is None:
                    break
                bbs.append(bb)
                placed.append(bb)
            if len(bbs) == len(g):
                done.update(id(t) for t in g)
                break
            placed[:] = saved
        else:  # for-else: 어느 쪽에도 다 못 놓았을 때
            if len(g) > 8:  # 점이 많으면 처음·끝·최고·최저만(증권사 방식, 라벨 과밀 방지)
                ys = [t.xy[1] for t in g]
                keep = {id(g[0]), id(g[-1]), id(g[ys.index(max(ys))]), id(g[ys.index(min(ys))])}
                for t in g:
                    if id(t) not in keep:
                        t.set_visible(False)
                        done.add(id(t))
    for t in labs:
        if id(t) in done:
            continue
        neg = t.get_gid() == "lab_bar" and t.get_va() == "top"  # 음수 막대: 아래가 기본
        tries = [((dx, -dy), {"bottom": "top", "top": "bottom"}.get(va, va)) for (dx, dy), va in cands[t.get_gid()]] if neg             else cands[t.get_gid()]
        ok = False
        for (dx, dy), va in tries:
            if t.get_gid() == "lab_bar":  # 안쪽 자리는 막대색에 맞춘 글자색
                inside = (dy < 0) != neg
                px = t.axes.transData.transform(t.xy)[0]
                bw = min((b.width for b in bars_bb if b.x0 <= px <= b.x1), default=0)
                wide = inside and t.get_window_extent(r).width > bw   # 막대보다 넓은 흰 글자는 앞뒤가 흰 바탕에 묻혀 잘려 보인다(한국카본 도표 27)
                t.set_color("white" if inside and not wide and getattr(t, "barcol", None) in DARK else TXT)
                t.set_bbox({"facecolor": "white", "edgecolor": "none", "pad": 0.6} if wide else None)
            if t.get_gid() != "lab_seg":
                t.xyann = (dx, dy)
                t.set_va(va)
                t.set_ha("left" if dx > 0 else "right" if dx < 0 else "center")
            bb = t.get_window_extent(r).expanded(1.1, 1.08)
            obst = placed + (bars_bb if t.get_gid() == "lab_line" else [])  # 선 라벨은 막대 위에 얹지 않는다
            inside_area = bb.y0 >= area.y0 - 1 and bb.y1 <= area.y1 + 14 and bb.x0 >= area.x0 + 2 and bb.x1 <= area.x1 + 30
            if inside_area and not any(bb.overlaps(p) for p in obst):
                placed.append(bb)
                ok = True
                break
        if not ok and t.get_gid() == "lab_line":   # 선의 점이 막대 안이면 위·아래가 다 막대다 — 값을 지우지 말고 막대 위에 흰 바탕으로 쓴다
            for (dx, dy), va in cands["lab_line"]:
                t.xyann = (dx, dy)
                t.set_va(va)
                t.set_ha("left" if dx > 0 else "right" if dx < 0 else "center")
                bb = t.get_window_extent(r).expanded(1.1, 1.08)
                if bb.y0 >= area.y0 - 1 and bb.y1 <= area.y1 + 14 and bb.x0 >= area.x0 + 2 and bb.x1 <= area.x1 + 30 \
                        and not any(bb.overlaps(p) for p in placed):
                    t.set_bbox({"facecolor": "white", "edgecolor": "none", "pad": 0.6})
                    placed.append(bb)
                    ok = True
                    break
        if not ok:
            if __import__("os").environ.get("DECL_DEBUG"):
                print("숨김", t.get_text(), [p for p in obst if bb.overlaps(p)][:3], inside_area)
            t.set_visible(False)


def chart(x, bars=(), lines=(), title="", src="", path=None, stacked=False, line_axis="right", pct_bars=False, colors=None,
          unit=None, size="body", decimals=None, line_unit=None, fcast=0):
    """bars/lines: [(라벨, Series)]. 제목은 그리지 않는다(Word 캡션). 출처는 path.json에 저장.
    unit = 왼쪽 축 단위(없으면 제목 괄호 속), line_unit = 선 단위(없으면 _line_unit 추정). 선만 있으면 왼쪽 축 = 선 단위.
    fcast = 끝의 추정(F) 칸 수: 막대는 옅은 색+빗금, 선은 점선(IR협의회 2026F 막대 방식)."""
    n = len(x)
    W, H = SIZE[size]
    dual = bool(lines and bars and line_axis == "right")
    k = len(bars)
    nleg = k + len(lines)
    ncol = min(max(nleg, 1), 4)  # 범례는 가운데 한 줄, 4개 넘으면 줄바꿈
    rows = -(-nleg // ncol)
    H = H + 0.38 * max(rows - 1, 0)                      # 범례 줄이 늘면 그림을 키운다(플롯 높이 유지)
    lu = _line_unit(lines, line_unit) if lines else ""
    u = unit if unit is not None else (_unit(title) if bars else (_unit(title) or lu))
    line_pct = (lu if dual else u) == "(%)"              # 선 라벨을 % 형식(소수 1자리, 이중축이면 '%' 붙임)으로 쓸지
    allv = [abs(float(a)) for _, s_ in list(bars) + list(lines) for a in s_ if a is not None and not pd.isna(a)]
    ytxt = len(f"{max(allv) * 1.6:,.0f}") if allv else 3
    left = max(0.95, 0.15 + 0.16 * ytxt)                 # 축 숫자 폭만 기준(긴 단위 글자는 왼쪽 끝에 붙인다)
    top_m = 0.45 + 0.42 * rows                           # 범례 띠는 플롯 바깥 위
    fig = plt.figure(figsize=(W * CM, H * CM))
    ax = fig.add_axes([left / W, 0.55 / H, 1 - (left + (0.85 if dual else 0.3)) / W, 1 - (0.55 + top_m) / H])
    idx = list(range(n))
    vals = []
    bar_labels = []                                      # (x, y, text) — 선 라벨과 충돌 검사 후 그림
    segs = []                                            # 적층 칸: (x, 바닥, 높이, 색)
    if bars:
        if stacked:
            w = 0.5
        elif k == 1:
            w = 0.5 if n < 15 else 0.6
        else:
            w = min(0.28, 0.6 / k)
        pos_b, neg_b = [0.0] * n, [0.0] * n
        for i, (lab, s) in enumerate(bars):
            v = [0.0 if pd.isna(a) else float(a) for a in s]
            vals += v
            if stacked:
                col = STACK[i % len(STACK)]
                bot = [pos_b[j] if v[j] >= 0 else neg_b[j] for j in idx]
                ax.bar(idx, v, w, bottom=bot, color=col, label=lab, edgecolor="white", linewidth=0.5)
                segs += [(j, bot[j], v[j], col) for j in idx if v[j] and _shown(n, j)]  # 칸 안 값(IBK·KB 방식)
                # 칸이 하나뿐인 막대는 합계와 같은 숫자가 두 번 찍히므로 아래에서 거른다
                for j in idx:
                    (pos_b if v[j] >= 0 else neg_b)[j] += v[j]
            else:
                col = colors[i] if colors else BARS[i % len(BARS)]
                xs = [j + (i - (k - 1) / 2) * w for j in idx]
                ax.bar(xs, v, w, color=col, label=lab)
                # 묶음 막대(2개 이상)에 선까지 있으면 막대 값은 생략(나란한 라벨끼리·선 라벨과 겹침) — 값은 본문·선 라벨로
                for j in idx:
                    if pd.isna(s.iloc[j]) or s.iloc[j] == 0 or not _shown(n, j) or (k >= 2 and lines) or (k >= 3 and n > 6):  # 0 막대(그 분기 없음)에 '0' 라벨 안 단다
                        continue
                    bar_labels.append((xs[j], v[j], _fmt(s.iloc[j], pct_bars, decimals), col))
        if stacked:
            vals += pos_b + neg_b
            for j in idx:  # 적층 합계(IBK식). 맨 위 조각 색을 기억(안쪽으로 옮길 때 글자색)
                if _shown(n, j) and neg_b[j] < 0 and pos_b[j] == 0:
                    bar_labels.append((j, neg_b[j], _fmt(neg_b[j], decimals=decimals), G1))
                if _shown(n, j) and pos_b[j] > 0:
                    topc = next((STACK[i % len(STACK)] for i, (_, s_) in reversed(list(enumerate(bars)))
                                 if not pd.isna(s_.iloc[j]) and s_.iloc[j] > 0), G1)
                    bar_labels.append((j, pos_b[j], _fmt(pos_b[j], decimals=decimals), topc))
    lax = ax.twinx() if dual else ax
    lvals = []
    for i, (lab, s) in enumerate(lines):
        col = LINES[i % len(LINES)]
        lv = [None if pd.isna(a) or not math.isfinite(float(a)) else float(a) for a in s]  # 0으로 나눈 비율(inf)은 빈칸
        lvals += [a for a in lv if a is not None]
        ys = [float("nan") if a is None else a for a in lv]
        k0 = n - fcast if 0 < fcast < n else n               # 확정 구간은 실선, 마지막 확정 점부터 추정 구간은 점선
        lax.plot(idx[:k0], ys[:k0], color=col, marker="o", mfc="white", mec=col, label=lab, zorder=3)
        if k0 < n:
            lax.plot(idx[k0 - 1:], ys[k0 - 1:], color=col, ls=(0, (2, 1.5)), marker="o", mfc="white", mec=col, zorder=3)
    if fcast:
        for p_ in ax.patches:                                # 추정 막대: 옅은 색 + 원래 색 빗금
            if p_.get_x() + p_.get_width() / 2 > n - fcast - 0.5:
                c_ = p_.get_facecolor()
                p_.set_facecolor(tuple(0.6 + 0.4 * v for v in c_[:3]))
                p_.set_edgecolor(c_)
                p_.set_hatch("//////")
    if not dual:
        vals += lvals
    # 주축: 0 포함, 이중축이면 막대가 아래 ~60%
    lo, hi = min(vals + [0]), max(vals + [0])
    top = hi * (1.6 if dual else 1.12) if hi > 0 else 1
    bottom = lo * 1.12 if lo < 0 else 0
    step = _nice((top - bottom) / 5)
    ylo, yhi = math.floor(bottom / step) * step, math.ceil(top / step) * step
    ax.set_ylim(ylo, yhi)
    ax.set_yticks([ylo + step * i for i in range(int(round((yhi - ylo) / step)) + 1)])
    kint = len(ax.get_yticks()) - 1
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}" if step >= 1 else f"{v:,.1f}"))
    if dual:  # 보조축(증권사 방식): 왼쪽에 음수가 있으면 두 축의 0선을 맞추고, 없으면 선을 막대 위쪽 띠로 띄운다
        lmin, lmax = min(lvals + [0]), max(lvals + [0])
        z = int(round(-ylo / step))                      # 왼쪽 축에서 0선이 있는 눈금 위치
        if z > 0:
            need = max(lmax / (kint - z) if lmax > 0 else 0, -lmin / z if lmin < 0 else 0)
            s2 = _nice(max(need, 1e-9) * 1.08)
            lo2, hi2 = -z * s2, (kint - z) * s2
        elif lmin >= 0:  # 막대·선 모두 0 이상: 두 축 모두 0에서 시작, 선 최고점이 오른쪽 축 높이의 90~100% 근처
            s2 = _nice(max(lmax, 1e-9) / 0.92 / kint)
            lo2, hi2 = 0, s2 * kint
        else:  # 선을 [막대 최고점 위 8% ~ 92%] 띠에 넣는다
            b0, b1 = min(hi / yhi + 0.08, 0.62), 0.92  # 띠를 너무 좁히면 선 변화가 납작해진다(가동률 반토막이 평평해 보였음)
            need_rng = max(lmax - lmin, abs(lmax) * 0.2, 1e-9) / (b1 - b0)
            s2 = next(m * 10 ** e for e in range(-3, 8) for m in (1, 2, 2.5, 5) if m * 10 ** e * kint >= need_rng)
            hi2 = math.ceil((lmax + (1 - b1) * s2 * kint) / s2) * s2
            lo2 = hi2 - s2 * kint
            while (lmin - lo2) / (s2 * kint) < b0 and (lmax - (lo2 - s2)) / (s2 * kint) <= 0.97:
                hi2, lo2 = hi2 - s2, lo2 - s2               # 아래로 한 칸씩 밀어 선을 위로
            if lmin < lo2:                               # 띠에 안 들어가면 0부터
                lo2 = math.floor(min(lmin, 0) / s2) * s2
                hi2 = lo2 + s2 * kint
        lax.set_ylim(lo2, hi2)
        hide_neg = min(lvals + [0]) >= 0                 # 값이 모두 양수면 띄우기용 음수 구간에는 눈금 자체를 두지 않는다
        lax.set_yticks([lo2 + s2 * i for i in range(kint + 1) if not (hide_neg and lo2 + s2 * i < -1e-9)])
        lax.yaxis.set_major_formatter(FuncFormatter(
            lambda v, _: "" if (hide_neg and v < -1e-9) else (f"{v:,.0f}" if s2 >= 1 else f"{v:,.1f}")))
        lax.spines["right"].set_visible(True)
        lax.spines["right"].set_linewidth(0.25)
        if lu:
            lax.annotate(lu, (1, 1), xycoords="axes fraction", xytext=(2, 4), textcoords="offset points", ha="left", va="bottom", gid="unit")

    # 선 라벨(위)과 막대 라벨(위) — 같은 x에서 화면 위치가 가까우면 막대 라벨은 막대 안쪽으로
    to_px = ax.transData.transform
    line_pts = []
    for i, (lab, s) in enumerate(lines):
        col = LINES[i % len(LINES)]
        for j in idx:
            v = s.iloc[j]
            flat = s.dropna().nunique() == 1
            multi = not bars and len(lines) >= 2  # 선만 여러 개면 처음·끝 값만(증권사 방식, 선끼리 라벨 엉킴 방지)
            show = (j == n - 1) if flat else ((j in (0, n - 1)) if multi else _shown(n, j))
            if show and not pd.isna(v) and math.isfinite(float(v)):
                # 선 라벨은 흰 바탕 상자(막대 위에 걸쳐도 읽히게)
                lax.annotate(_fmt(v, line_pct, decimals) + ("%" if dual and line_pct else ""), (j, v), xytext=(0, 3.5),
                             textcoords="offset points", ha="center", va="bottom", color=col, zorder=4, gid="lab_line")
                line_pts.append((j, lax.transData.transform((j, v))[1]))
    from collections import Counter
    nseg = Counter(sx for sx, *_ in segs)
    segs = [s_ for s_ in segs if nseg[s_[0]] > 1]  # 칸이 하나면 합계 라벨만
    for sx, sb, sv, scol in segs:  # 칸 높이가 글자보다 크면 칸 가운데에 값. 진한 칸은 흰 글자
        hpx = abs(to_px((sx, sb + sv))[1] - to_px((sx, sb))[1])
        if hpx >= 7 * fig.dpi / 72 * 1.3:
            ax.annotate(_fmt(sv), (sx, sb + sv / 2), ha="center", va="center", gid="lab_seg", fontsize=6,
                        color="white" if scol in DARK else TXT)
    for bx, by, txt, bcol in bar_labels:  # 막대 값은 항상 막대 끝 바깥. 겹치면 _declutter가 낮은 우선순위를 숨긴다
        lb = ax.annotate(txt, (bx, by), xytext=(0, 2 if by >= 0 else -2), textcoords="offset points", gid="lab_bar",
                         ha="center", va="bottom" if by >= 0 else "top", fontsize=6 if (not stacked and len(bars) >= 4) else None)
        lb.barcol = None if fcast and bx > n - fcast - 0.5 else bcol   # 추정 막대는 옅은 빗금이라 안쪽 라벨도 검은 글자
    if ylo < 0:
        ax.axhline(0, color="#7F7F7F", lw=0.25)
    stepx = 1 if n <= 12 else (2 if n <= 24 else 4)
    ax.set_xticks(idx)
    ax.set_xticklabels([lab if (n - 1 - i) % stepx == 0 else "" for i, lab in enumerate(x)])
    ax.tick_params(axis="x", length=0)
    ax.set_xticks([i - 0.5 for i in range(n + 1)], minor=True)
    ax.set_xlim(-0.5, n - 0.5)
    if len(u) <= 6:
        ax.annotate(u, (0, 1), xycoords="axes fraction", xytext=(-2, 4), textcoords="offset points", ha="right", va="bottom", gid="unit")
    else:  # 긴 단위는 그림 왼쪽 끝부터
        ax.annotate(u, (0.15 / W, 1), xycoords=("figure fraction", "axes fraction"), xytext=(0, 4), textcoords="offset points",
                    ha="left", va="bottom")
    hb, lb = ax.get_legend_handles_labels()
    # 막대(Patch) 먼저, 선 나중
    from matplotlib.container import BarContainer  # noqa: F401
    pairs = sorted(zip(hb, lb), key=lambda t: 0 if hasattr(t[0], "patches") else 1)
    hb, lb = [p[0] for p in pairs], [p[1] for p in pairs]
    if dual:
        h2, l2 = lax.get_legend_handles_labels()
        hb, lb = hb + h2, lb + l2  # 오른쪽 축 단위는 축 위 lu로 표시
    fig.legend(hb, lb, loc="upper center", bbox_to_anchor=(0.5, 1 - 0.06 / H), ncol=min(len(lb), 4), frameon=False)
    _keep_inside(fig)
    _declutter(fig)
    fig.savefig(path, facecolor="white")
    plt.close(fig)
    end = next((str(x[j]) for j in range(n - 1, -1, -1) if any(not pd.isna(s_.iloc[j]) for _, s_ in list(bars) + list(lines))), "")
    Path(path).with_suffix(".json").write_text(json.dumps({"src": src, "size": [W, H], "end": end}, ensure_ascii=False),
                                              encoding="utf-8")
    return path


def waterfall(steps, path, src="", unit="(억원)", total="순증감", size="body"):
    """현금·이익 브리지: 증가는 하늘색, 감소는 회색, 합계는 남색. 단계 사이 점선 연결."""
    W, H = SIZE[size]
    names, vals = list(steps), [float(v) for v in steps.values()]
    cum, bottoms = 0.0, []
    for v in vals:
        bottoms.append(cum if v >= 0 else cum + v)
        cum += v
    names.append(total)
    fig, ax = plt.subplots(figsize=(W / 2.54, H / 2.54))
    fig.subplots_adjust(left=0.95 / W * 1.4, right=1 - 0.4 / W, top=1 - 0.9 / H, bottom=0.6 / H)
    hs = [abs(v) for v in vals] + [abs(cum)]
    bs = bottoms + [min(cum, 0)]
    cols = [P2 if v >= 0 else G1 for v in vals] + [NAVY]
    ax.bar(range(len(names)), hs, 0.5, bottom=bs, color=cols)
    top = [b + h for b, h in zip(bs, hs)]
    for i in range(len(vals)):  # 연결 점선: 이 막대 끝 → 다음 막대 시작
        y = bottoms[i] + (abs(vals[i]) if vals[i] >= 0 else 0)
        ax.plot([i + 0.25, i + 0.75], [y, y], color="#7F7F7F", lw=0.4, ls=(0, (2, 2)))
    for i, v in enumerate(vals + [cum]):  # 감소는 막대 아래, 증가·합계는 위
        down = v < 0
        ax.annotate(f"{v:+,.0f}" if i < len(vals) else f"{v:,.0f}", (i, bs[i] if down else top[i]),
                    xytext=(0, -2 if down else 2), textcoords="offset points", ha="center", va="top" if down else "bottom")
    lo, hi = min(bs + [0]), max(top)
    s = _nice((hi - lo) / 5)
    ax.set_ylim(math.floor((lo - (hi - lo) * 0.08) / s) * s, math.ceil(hi * 1.12 / s) * s)
    ax.axhline(0, color="#7F7F7F", lw=0.25)
    ax.set_xticks(range(len(names)))
    ax.set_xticklabels(names)
    ax.tick_params(axis="x", length=0)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax.annotate(unit, (0.15 / W, 1), xycoords=("figure fraction", "axes fraction"), xytext=(0, 4), textcoords="offset points",
                ha="left", va="bottom")
    fig.savefig(path, facecolor="white")
    plt.close(fig)
    Path(path).with_suffix(".json").write_text(json.dumps({"src": src, "size": [W, H]}, ensure_ascii=False), encoding="utf-8")
    return path


def fin_src(base, name, kind):
    """재무 그림의 자료 줄. 최근 기간에 FnGuide 값을 깐 종목(fnguide_first.py)이면 함께 적는다."""
    return f"자료: {name} {kind}(DART)" + (", FnGuide" if (base / "fnguide.json").exists() else "")


def financial_set(code, since="2022Q1"):
    """dart_q.py 결과로 재무 차트 세트. 매출과 영업이익(크기 10배 이상 차이)은 같은 축에 묶지 않는다."""
    base = DATA / code
    meta = json.loads((base / "meta.json").read_text(encoding="utf-8"))
    d = pd.read_csv(base / "quarterly.csv", index_col=0)
    d["capex"], d["capex_r"] = d.capex.abs(), d.capex_r.abs()  # 옛 CSV는 출처(OFS/CFS)별 부호가 섞여 있다. 양의 유출액으로 통일
    out = base / "charts"
    out.mkdir(exist_ok=True)
    src = f"{fin_src(base, meta['name'], '분기·사업보고서')}, {BY}"
    q = d.loc[since:].dropna(subset=["rev"])  # 매출 없는 행(연간만 있는 해의 4분기 등)은 분기 도표에서 뺀다
    x = [qlabel(i) for i in q.index]
    made = []

    def add(name, cap, **kw):
        made.append((chart(path=out / f"{name}.png", src=src, **kw), cap))

    add("01_quarterly", "분기 영업이익과 영업이익률", x=x, title="(억원)",
        bars=[("영업이익", q.op)], lines=[("영업이익률", q.opm)])
    made += annual_set(code)
    t = q.dropna(subset=["rev_ttm"])
    add("03_ttm", "TTM 영업이익과 영업이익률", x=[qlabel(i) for i in t.index], title="(억원)",
        bars=[("TTM 영업이익", t.op_ttm)], lines=[("TTM 영업이익률", t.opm_ttm)])
    add("04_margin", "매출원가율·GPM·판관비율·영업이익률", x=x, title="",
        lines=[("매출총이익률(GPM)", q.gpm), ("판관비율", q.sga_r), ("영업이익률", q.opm)], unit="(%)")
    add("05_capex", "CAPEX와 매출 대비 비율", x=x, title="(억원)", bars=[("CAPEX", q.capex)], lines=[("매출 대비", q.capex_r)])
    add("06_debt", "차입금과 순차입금", x=x, title="(억원)", stacked=True, line_axis="left",
        bars=[(n_, q[c]) for n_, c in [("단기차입금", "st_debt"), ("유동성장기", "cur_ltd"), ("장기차입금", "lt_debt"), ("사채", "bonds")]
              if q[c].notna().any()], lines=[("순차입금", q.net_debt)])
    add("07_nwc", "운전자본", x=x, title="(억원)", line_axis="left",
        bars=[("매출채권", q.ar), ("재고자산", q.inv), ("매입채무", q.ap)], lines=[("순운전자본", q.nwc)])
    add("08_cashflow", "분기 현금흐름", x=x, title="(억원)",
        bars=[("영업활동", q.cfo), ("투자활동", q.cfi), ("재무활동", q.cff)])
    return made


def annual_actual(base):
    """확정 연도 매출·영업이익: 사업보고서 연간값(annual.csv) → 4개 분기 합 → 상장 전 연도(annual_extra.csv).
    앞의 둘은 facts_calc.annual_flow 한 규칙(부록 재무표·numbers.json과 같은 숫자)."""
    from facts_calc import annual_flow
    ann = annual_flow(base, ["rev", "op"])
    extra = base / "annual_extra.csv"  # 상장 전 연도: IR·증권신고서 값(정독 때 채움, 출처 열 포함)
    if extra.exists():
        a3 = pd.read_csv(extra, index_col=0, dtype={"year": str})[["rev", "op"]]
        a3.index = a3.index.astype(str)
        ann = ann.combine_first(a3)
    ann["opm"] = ann.op / ann.rev * 100
    return ann


def forecast_years(base, n=2):
    """model.json 연간 추정 앞 n개 연도. facts_calc와 같은 조건: model_plan.json을 지웠으면 옛 model.json은 쓰지 않는다."""
    mj = base / "model.json"
    if not (mj.exists() and (base / "model_plan.json").exists()):
        return {}
    return dict(list(json.loads(mj.read_text(encoding="utf-8")).get("annual", {}).items())[:n])


def annual_set(code):
    """연간 매출액·영업이익률(확정 + 자체 추정 F 2개 연도)과 EPS·ROE(numbers.json). charts.py(수집 직후)와
    facts_calc.py(모델·numbers.json 뒤)가 부른다 — 수집 때는 모델이 없어 F가 빠진다."""
    base = DATA / code
    meta = json.loads((base / "meta.json").read_text(encoding="utf-8"))
    out = base / "charts"
    out.mkdir(exist_ok=True)
    ann = annual_actual(base)
    F = {y: a for y, a in forecast_years(base, 3).items() if y not in ann.index}   # 요약 Forecast 표와 같은 추정 3개 연도
    src = f"{fin_src(base, meta['name'], '사업보고서')}{', 자체 추정(F)' if F else ''}, {BY}"
    made = [(chart(path=out / "02_annual.png", src=src, x=list(ann.index) + [f"{y}F" for y in F], title="(억원)",
                   bars=[("매출액", pd.Series(list(ann.rev) + [a["rev"] for a in F.values()]))],
                   lines=[("영업이익률", pd.Series(list(ann.opm) + [a["opm"] for a in F.values()]))], fcast=len(F)),
             "연간 매출액과 영업이익률")]
    nj = base / "numbers.json"
    N = json.loads(nj.read_text(encoding="utf-8")) if nj.exists() else {}
    ys = sorted({k.split(".")[1] for k in N if re.fullmatch(r"eps\.\d{4}A", k)})[-5:] \
        + sorted({k.split(".")[1] for k in N if re.fullmatch(r"eps\.\d{4}F", k)})[:2]
    if len(ys) >= 3:  # EPS는 유상증자 소급 조정값(eps_adj) 우선 — Forecast 표와 같다
        v = lambda m, y: (N.get(f"{m}_adj.{y}") or N.get(f"{m}.{y}") or {}).get("v")  # noqa: E731
        nf = sum(y.endswith("F") for y in ys)
        roe = pd.Series([v("roe", y) for y in ys], dtype=float)
        made.append((chart(path=out / "18_eps_roe.png", x=[y if y.endswith("F") else y[:4] for y in ys], title="(원)",
                           src=f"{fin_src(base, meta['name'], '사업보고서')}{', 자체 추정(F)' if nf else ''}, {BY}",
                           bars=[("EPS", pd.Series([v("eps", y) for y in ys], dtype=float))],
                           lines=[("ROE", roe)] if roe.notna().any() else [], line_unit="(%)", fcast=nf), "연간 EPS와 ROE"))
    return made


IDX = {"KOSPI": "1001", "KOSDAQ": "2001"}


def index_daily(code, start, end):
    """종목이 속한 시장 지수 일봉 종가 → data/{코드}/index.csv(받은 기간을 덮으면 다시 받지 않는다).
    stockkit에는 지수 창구가 없어 market_data.prices와 같은 pykrx(KRX 로그인 = .env)로 받는다."""
    f = DATA / code / "index.csv"
    start, end = pd.Timestamp(start), pd.Timestamp(end)
    if f.exists():
        d = pd.read_csv(f, index_col=0, parse_dates=True)
        if len(d) and d.index[0] <= start + pd.Timedelta(days=7) and d.index[-1] >= end:
            return d
    import contextlib
    import io
    from env_loader import load_env
    load_env()
    from pykrx import stock
    with contextlib.redirect_stdout(io.StringIO()):
        mk = "KOSDAQ" if code in stock.get_market_ticker_list(end.strftime("%Y%m%d"), market="KOSDAQ") else "KOSPI"
        o = stock.get_index_ohlcv_by_date(start.strftime("%Y%m%d"), end.strftime("%Y%m%d"), IDX[mk])
    if o is None or not len(o) or "종가" not in o:
        raise RuntimeError(f"{mk} 지수 일봉을 못 받았다(KRX 로그인 KRX_ID·KRX_PW 확인)")
    d = pd.DataFrame({"지수": mk, "종가": o["종가"].astype(float)})
    d.index.name = "날짜"
    d.to_csv(f, encoding="utf-8-sig")
    return d


def price_relative(code, fetch=None):
    """표지 'Price & Relative Performance': 종가(왼쪽 축)와 시장 지수 대비 상대지수(오른쪽 축, 첫날 = 100)."""
    import matplotlib.dates as mdates
    base = DATA / code
    pr = pd.read_csv(base / "prices.csv", index_col=0, parse_dates=True)["종가"].astype(float)
    ix = (fetch or index_daily)(code, pr.index[0], pr.index[-1])
    mk = str(ix["지수"].iloc[0])
    j = pd.concat([pr.rename("px"), ix["종가"].rename("idx")], axis=1, join="inner").dropna()
    rel = j.px / j.px.iloc[0] / (j.idx / j.idx.iloc[0]) * 100
    W, H = SIZE["half"]
    fig, ax = plt.subplots(figsize=(W * CM, H * CM))
    fig.subplots_adjust(left=0.16, right=0.86, top=0.84, bottom=0.12)
    ax2 = ax.twinx()
    ax.plot(j.index, j.px, color=NAVY, lw=1.0, label="주가(좌)")
    ax2.plot(rel.index, rel.values, color=G1, lw=1.0, label=f"{mk} 대비 상대지수(우)")
    ax2.axhline(100, color=G3, lw=0.4, ls=(0, (2, 2)))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax2.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax2.spines["right"].set_visible(True)
    ax.xaxis.set_major_locator(mdates.MonthLocator(interval=3))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%y.%m"))
    ax.annotate("(원)", (0, 1), xycoords="axes fraction", xytext=(-2, 4), textcoords="offset points", ha="right", va="bottom")
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    fig.legend(h1 + h2, l1 + l2, loc="upper center", bbox_to_anchor=(0.5, 1 - 0.06 / H), ncol=2, frameon=False)
    path = base / "charts" / "10_price_rel.png"
    path.parent.mkdir(exist_ok=True)
    fig.savefig(path, facecolor="white")
    plt.close(fig)
    path.with_suffix(".json").write_text(json.dumps({"src": f"자료: KRX({mk} 지수), 자체 계산", "size": [W, H]}, ensure_ascii=False),
                                         encoding="utf-8")
    return path


def notes_set(code, since="2022Q1"):
    """notes_extract.py 결과: 주요 종속법인 매출·순이익, 유형자산 구성(기말)."""
    base = DATA / code
    meta = json.loads((base / "meta.json").read_text(encoding="utf-8"))
    out = base / "charts"
    out.mkdir(exist_ok=True)
    src = f"자료: {meta['name']} 분기·사업보고서(DART) 연결 주석, {BY}"
    made = []
    f = base / "sub_quarterly.csv"
    if f.exists():
        s = pd.read_csv(f, index_col=0).loc[since:].dropna(subset=["매출"])
        if len(s):  # 매출(막대)+순이익률(선): 크기 차이가 큰 두 금액을 한 축에 묶지 않는다
            name = re.sub(r"\(.*?\)|CO\.,?|LTD\.?|INC\.?|㈜|\(주\)|,", "", str(s["법인"].iloc[-1])).strip()
            made.append((chart(path=out / "14_subsidiary.png", src=src, x=[qlabel(i) for i in s.index], title="(억원)",
                               bars=[(f"{name} 매출", s["매출"])],
                               lines=[(f"{name} 순이익률", s["순이익"] / s["매출"] * 100)]), f"{name} 분기 실적"))
    f = base / "ppe_quarterly.csv"
    if f.exists():
        p = pd.read_csv(f, index_col=0).loc[since:]
        cols = [c for c in ["토지", "건물", "건물및구축물", "기계장치", "건설중인자산"] if c in p and p[c].iloc[-4:].notna().any()]  # 최근 1년이 비면 옛 조각뿐이라 그리지 않는다
        if cols:
            made.append((chart(path=out / "15_ppe.png", src=src, x=[qlabel(i) for i in p.index], title="(억원)",
                               stacked=True, bars=[(c, p[c]) for c in cols]), "유형자산 구성"))
    f = base / "tables" / "판관비.csv"  # note_tables.py 결과(행 = 항목, 열 = 분기)
    if f.exists() and "합계" not in pd.read_csv(f, index_col=0).index:
        print(f"[도표] 판관비.csv에 '합계' 행 없음 — 16_sga 건너뜀")
    elif f.exists():
        g = pd.read_csv(f, index_col=0).T.loc[since:].dropna(subset=["합계"])
        if len(g):  # 큰 항목 4개 + 나머지
            items = [k for k in g.columns if k not in ("합계", "기타")]  # 원래 "기타"는 "그 외"에 합친다
            top = sorted(items, key=lambda k: -g[k].iloc[-4:].abs().sum())[:4]
            g["그 외"] = g["합계"] - g[top].sum(axis=1)
            made.append((chart(path=out / "16_sga.png", src=src, x=[qlabel(i) for i in g.index], title="(억원)", stacked=True,
                               bars=[(k.replace("비용", ""), g[k]) for k in top + ["그 외"]]), "판관비 구성"))
    f = base / "tables" / "재고자산.csv"
    if f.exists() and "합계" not in pd.read_csv(f, index_col=0).index:
        print(f"[도표] 재고자산.csv에 '합계' 행 없음 — 17_inventory 건너뜀")
    elif f.exists():
        v = pd.read_csv(f, index_col=0).T.loc[since:].dropna(subset=["합계"])
        cols = [k for k in ["원재료", "재공품", "제품", "상품"] if k in v and v[k].fillna(0).abs().sum() > v["합계"].sum() * 0.02]
        if len(v) and cols:
            made.append((chart(path=out / "17_inventory.png", src=src, x=[qlabel(i) for i in v.index], title="(억원)", stacked=True,
                               bars=[(k, v[k]) for k in cols]), "재고자산 구성(기말)"))
    return made


def clip_residual(q, names, tol=0.02):
    """누적 막대의 작은 음수 잔차(반올림·정의 차이, |값| < 합계의 2%)를 0으로. 그림용 복사본만 고친다."""
    q = q.copy()
    tot = q[names].clip(lower=0).sum(axis=1)
    for n in names:
        q[n] = q[n].mask((q[n] < 0) & (q[n].abs() < tol * tot), 0.0)
    return q


def biz_set(code, since="2022Q1"):
    """biz_series.py 결과(사업의 내용)로 recipe.json의 charts 설정대로."""
    base = DATA / code
    f = base / "biz_quarterly.csv"
    if not f.exists():
        return []
    meta = json.loads((base / "meta.json").read_text(encoding="utf-8"))
    cfg = json.loads((base / "recipe.json").read_text(encoding="utf-8")).get("charts", {})
    b = pd.read_csv(f, index_col=0).loc[since:]
    flag = b.pop("기준변경").fillna("").str.split(";") if "기준변경" in b else pd.Series([[]] * len(b), index=b.index)
    out = base / "charts"
    out.mkdir(exist_ok=True)
    src = f"자료: {meta['name']} 분기·사업보고서(DART), {BY}"
    made = []
    for i, c in enumerate(cfg.get("list", []), start=11):
        q = b.loc[c.get("since", since):].copy()
        cols = c.get("bars", []) + c.get("lines", [])
        # 기준 변경 분기(biz_series가 음수 환산값을 비운 분기): 도표에 쓰는 계열 중 하나라도 걸리면 그 분기 값을 전부 비운다
        # — 같은 표의 다른 계열(예: 수출이 음수인 분기의 내수)도 분류 변경분을 떠안아 틀리기 때문. x칸은 남겨 시간 간격을 지킨다
        bad = [k for k in q.index if set(flag.get(k, [])) & set(cols)]
        q.loc[bad, cols] = float("nan")
        note = f". 주: 기준 변경 분기 제외({', '.join(qlabel(k) for k in bad)} — 공시가 연누적 값을 소급 수정해 분기 환산 불가)" if bad else ""
        q = q.dropna(subset=[c["bars"][0]]) if c.get("dropna") else q
        if c.get("stacked", False):
            q = clip_residual(q, c.get("bars", []))
        p = chart(x=[qlabel(k) for k in q.index], title=c["title"], src=src + note, path=out / f"{i}_{c['id']}.png",
                  stacked=c.get("stacked", False), bars=[(n_, q[n_]) for n_ in c.get("bars", [])],
                  lines=[(n_, q[n_]) for n_ in c.get("lines", [])], line_unit=c.get("line_unit"))
        made.append((p, c["caption"]))
    return made


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    for p, cap in financial_set(sys.argv[1]) + biz_set(sys.argv[1]) + notes_set(sys.argv[1]):
        print(p.name, cap)
    if (DATA / sys.argv[1] / "prices.csv").exists():
        try:  # 표지 상대지수 도표는 지수 수집이 실패해도 나머지 도표를 막지 않는다(표지는 10_price.png로 대신)
            print(price_relative(sys.argv[1]).name, "주가와 시장 대비 상대지수")
        except Exception as e:  # noqa: BLE001
            print(f"[경고] 10_price_rel 건너뜀: {e}")
