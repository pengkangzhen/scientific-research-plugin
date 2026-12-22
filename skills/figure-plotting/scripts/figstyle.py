"""figure-plotting 共享样式模块。

唯一事实源是 publication.mplstyle；本模块负责样式定位与加载、
中文宋体模式切换，以及导出前后的强制验证（图例审计、图例越界/遮挡检查、
非空校验、字体嵌入校验）。图脚本禁止再复制 rcParams 块。

图脚本标准开头：

    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path.home() / ".agents/skills/figure-plotting/scripts"))
    from figstyle import load_style, save_fig

    load_style()            # 中文图：load_style(zh=True)
    # ... 绘图（每条序列带 label=，辅助元素显式 label="_nolegend_"，收尾 ax.legend()）...
    save_fig(fig, "fig5_convergence", outdir="figures")

说明：
- 论文仓库自包含拷贝时，可直接把 figstyle.py 与 publication.mplstyle 扁平放到
  同一目录（如 figures/），STYLE_FILE 会优先加载同目录副本。
- ~/.agents/skills/... 是 install.sh 软链安装路径；插件市场直装的机器上，
  改为插件缓存内对应 scripts 目录即可。
"""

from __future__ import annotations

import re
import shutil
import subprocess
import warnings
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
_SKILL_DIR = _HERE.parent


def _find_style_file() -> Path:
    """优先加载同目录的 publication.mplstyle（支持论文仓库扁平自包含拷贝），
    否则回退到技能目录 ../assets/publication.mplstyle。"""
    local = _HERE / "publication.mplstyle"
    if local.is_file():
        return local
    return _SKILL_DIR / "assets" / "publication.mplstyle"


STYLE_FILE = _find_style_file()

# 中文宋体候选（按平台优先级，尽量选用常规字重 TrueType 字体）：
# - Windows：SimSun
# - Linux：Noto Serif CJK SC
# - macOS：LiSong Pro（常规字重 TrueType），其次 SimSong；
#   Songti SC 在 macOS Songti.ttc face 0 是 Black (weight=900)，仅作最后兜底。
ZH_LATIN_CANDIDATES = ["Times New Roman", "Times", "Liberation Serif", "Nimbus Roman"]
ZH_CJK_CANDIDATES = ["SimSun", "Noto Serif CJK SC", "LiSong Pro", "SimSong", "Songti SC"]


def _resolve_zh_family() -> list[str]:
    """根据当前系统已安装字体生成中文回退链，避免重复 findfont 警告，
    并在只找到 Black/超粗宋体时给出提示。"""
    from matplotlib import font_manager as fm

    by_name: dict[str, list] = {}
    for entry in fm.fontManager.ttflist:
        by_name.setdefault(entry.name, []).append(entry)

    def _has_regular(name: str) -> bool:
        entries = by_name.get(name, [])
        return any(
            isinstance(e.weight, (int, float)) and 300 <= e.weight <= 550
            or e.weight in ("normal", "regular", "book")
            for e in entries
        )

    latin = [name for name in ZH_LATIN_CANDIDATES if name in by_name]
    if not latin:
        latin = ["serif"]

    cjk_regular = [name for name in ZH_CJK_CANDIDATES if name in by_name and _has_regular(name)]
    cjk_any = [name for name in ZH_CJK_CANDIDATES if name in by_name]

    if cjk_regular:
        chosen_cjk = cjk_regular
    elif cjk_any:
        chosen_cjk = cjk_any
        warnings.warn(
            f"未检测到常规字重宋体（仅找到 {cjk_any[0]}，matplotlib 可能索引到粗体/Black 字重）；"
            "macOS 可在字体册启用 LiSong Pro / SimSong，Linux 可安装 Noto Serif CJK SC。",
            stacklevel=2,
        )
    else:
        chosen_cjk = ["SimSun", "Noto Serif CJK SC", "Songti SC"]
        warnings.warn(
            "未检测到任何中文字体候选（SimSun / Noto Serif CJK SC / LiSong Pro / SimSong / Songti SC），"
            "中文字符可能显示为方框。",
            stacklevel=2,
        )

    return latin + chosen_cjk


def load_style(zh: bool = False):
    """加载出版样式；zh=True 时拉丁字符走 Times、中文走宋体（matplotlib>=3.6 按字形回退）。"""
    import matplotlib.pyplot as plt
    from matplotlib import rcParams

    plt.style.use(str(STYLE_FILE))
    if zh:
        # 按字形回退只在 font.family 收到显式列表时触发；经 'serif' 别名展开不生效
        # （实测会渲染成 LastResort 豆腐块），因此中文模式直接覆写 font.family。
        rcParams["font.family"] = _resolve_zh_family()
    return rcParams


def save_fig(
    fig,
    name: str,
    outdir="figures",
    check_fonts: bool = True,
    check_legends: bool = True,
    check_bounds: bool = True,
) -> Path:
    """导出 PDF 并强制验证（任一不过即报错，且不保留失败产物）：

    1. 图例审计：同一子图内 ≥2 组视觉可分的序列必须配图例且逐组完整
       （check_legends=False 豁免，仅限单序列或全部序列已就地标注的图）。
    2. 图例越界/遮挡检查：检查图例是否超出画布或压到其他子图坐标区
       （check_bounds=False 豁免）。
    3. 文件存在且非空。
    4. 字体全部嵌入（优先 pdffonts，缺失时回退 mutool info -F）。

    返回导出文件的绝对路径——在回复中报告该路径后再交给用户。
    """
    if check_legends:
        _audit_legends(fig)
    if check_bounds:
        check_legend_bounds(fig)

    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{name}.pdf"
    fig.savefig(path)
    try:
        size = path.stat().st_size
        if size == 0:
            raise RuntimeError(f"导出失败：{path} 为空文件")
        if check_fonts:
            _check_embedded_fonts(path)
    except Exception:
        if path.exists():
            path.unlink()
        raise

    print(f"[saved] {path.resolve()} ({size / 1024:.1f} KB)")
    return path


def check_legend_bounds(fig, pad_px: float = 0.0) -> None:
    """检查图例是否超出画布边界，或侵入其他子图绘图区。

    注意：允许单个图例通过 bbox_to_anchor 合理置于自身 axes 外侧（如共享图例），
    仅拦截「超出整张 fig 画布」或「压到其他 axes 内部」这两类明确错误。
    """
    legends = [(ax, ax.get_legend()) for ax in fig.axes if ax.get_legend() is not None]
    legends += [(None, leg) for leg in fig.legends]
    if not legends:
        return

    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    fig_bbox = fig.bbox
    axes_bboxes = [(ax, ax.get_window_extent(renderer=renderer)) for ax in fig.axes]

    issues: list[str] = []
    for owner_ax, leg in legends:
        if not leg.get_visible():
            continue
        lb = leg.get_window_extent(renderer=renderer)
        if lb.width <= 0 or lb.height <= 0:
            continue

        # 1. 是否超出画布四边
        clipped = []
        if lb.x0 < fig_bbox.x0 - pad_px:
            clipped.append(f"左越界 {fig_bbox.x0 - lb.x0:.1f}px")
        if lb.x1 > fig_bbox.x1 + pad_px:
            clipped.append(f"右越界 {lb.x1 - fig_bbox.x1:.1f}px")
        if lb.y0 < fig_bbox.y0 - pad_px:
            clipped.append(f"下越界 {fig_bbox.y0 - lb.y0:.1f}px")
        if lb.y1 > fig_bbox.y1 + pad_px:
            clipped.append(f"上越界 {lb.y1 - fig_bbox.y1:.1f}px")
        if clipped:
            issues.append(f"图例超出画布（{', '.join(clipped)}）")

        # 2. 是否压到其他子图绘图区
        for other_ax, ob in axes_bboxes:
            if other_ax is owner_ax or not other_ax.get_visible():
                continue
            overlap_x = min(lb.x1, ob.x1) - max(lb.x0, ob.x0)
            overlap_y = min(lb.y1, ob.y1) - max(lb.y0, ob.y0)
            if overlap_x > 1.0 and overlap_y > 1.0:
                issues.append(
                    f"图例压到相邻子图（重叠 {overlap_x:.1f}×{overlap_y:.1f}px）；"
                    "建议改 ncol/loc 或用 layout='constrained' 留出空间"
                )

    if issues:
        raise RuntimeError("图例边界检查未通过（save_fig）:\n  - " + "\n  - ".join(issues))


# ---------------------------------------------------------------------------
# 图例审计：无图例 / 图例不完整 / 忘了调 legend() 的图在导出前拦下
# ---------------------------------------------------------------------------


def _audit_legends(fig) -> None:
    """同轴 ≥2 组视觉可分的序列无图例、图例缺 entry、或写了 label= 却忘了调 legend()，
    均抛出 RuntimeError。

    两阶段：先全图收集各轴序列分组，再从所有图例对象（ax.legend / fig.legend）的
    实际句柄集合提取 legend_explained 签名；多面板共享一个图例是合法设计——面板 B
    的序列只要与任一已出现在图例句柄中的签名视觉一致（含颜色、marker、填充实心/空心），
    即算已解释。

    分组按：
    - 线/点：('line', line_rgb, ls, marker, marker_state)
      其中 marker_state 区分实心 (mfc_rgb) 与空心 ('hollow', mec_rgb)
    - 面/散点：('fill', rgb_tuple, fill_state) 或 ('bar', rgb_tuple)

    跳过规则：
    - 显式 label="_nolegend_" 的 artist
    - 不可见或全透明 artist
    - 热力图/等值线（QuadMesh / QuadContourSet / ContourSet，走 colorbar）
    - 无 label 的浅色底纹（三通道均值 ≥0.85）
    - 无 label、无 marker 的 axvline/axhline 直线参考线
    - 无 label、无线型且无有效 marker 的误差棒帽/flier 短刻度线
    """
    from matplotlib.collections import FillBetweenPolyCollection, PolyCollection
    from matplotlib.container import BarContainer, ErrorbarContainer

    axes_list = list(fig.axes)
    legends = [a.get_legend() for a in axes_list if a.get_legend() is not None]
    legends += list(fig.legends)

    # 从图例句柄集合构建"已实际展示在图例中"的签名
    legend_explained: set[tuple] = set()
    for leg in legends:
        for h in getattr(leg, "legend_handles", None) or []:
            sig = _handle_sig(h)
            if sig is not None:
                legend_explained.add(sig)

    per_axes: list[tuple[int, object, dict]] = []

    for idx, ax in enumerate(axes_list):
        groups: dict[tuple, dict] = {}

        def _add(sig: tuple, labeled: bool, desc: str) -> None:
            g = groups.setdefault(sig, {"labeled": False, "desc": desc})
            g["labeled"] = g["labeled"] or labeled

        for ln in ax.lines:
            state = _label_state(ln)
            if state == "skip" or not _visible(ln):
                continue
            sig = _artist_sig(ln)
            if sig is None:
                continue
            labeled = state == "labeled"
            rgba = sig[1]
            ls, mk, mk_state = sig[2], sig[3], sig[4]
            if not labeled and _is_light(rgba):
                continue  # 无 label 的浅色线：底纹边界等装饰
            if not labeled and not ls and (not mk or mk in "+,._"):
                continue  # 无 label 的装饰性短刻度线（误差棒帽、fliers 等）
            if not labeled and not mk and _is_ref_line(ln):
                continue  # axvline / axhline 式无标记直线参考线
            _add(sig, labeled, _desc_line(rgba, ls, mk, mk_state))

        for coll in ax.collections:
            state = _label_state(coll)
            if state == "skip" or not _visible(coll):
                continue
            cname = type(coll).__name__
            if cname in ("QuadMesh", "QuadContourSet", "ContourSet"):
                continue  # 热力图 / 等值线走 colorbar，不走图例
            sig = _artist_sig(coll)
            if sig is None:
                continue
            labeled = state == "labeled"
            if not labeled and len(sig[1]) == 1 and _is_light(sig[1][0]):
                continue  # 无 label 的浅色底纹（场景分区背景带等）
            is_band = isinstance(coll, (PolyCollection, FillBetweenPolyCollection))
            groups.setdefault(sig, {"labeled": False, "desc": _desc_fill(sig[1], sig[2]), "is_band": is_band})
            groups[sig]["labeled"] = groups[sig]["labeled"] or labeled
            groups[sig]["is_band"] = groups[sig].get("is_band", False) or is_band

        for cont in ax.containers:
            if isinstance(cont, BarContainer):
                state = _label_state(cont)
                if state == "skip" or not cont.patches or not all(
                    _visible(p) for p in cont.patches
                ):
                    continue
                sig = _artist_sig(cont.patches[0])
                if sig is None:
                    continue
                labeled = state == "labeled"
                if not labeled and len(sig[1]) == 1 and _is_light(sig[1][0]):
                    continue
                _add(("bar", sig[1]), labeled, _desc_fill(sig[1], sig[2]))
            elif isinstance(cont, ErrorbarContainer):
                state = _label_state(cont)
                if state == "skip":
                    continue
                data_line = cont[0]  # fmt='none' 时可能为 None
                if data_line is not None and _visible(data_line):
                    sig = _artist_sig(data_line)
                    if sig is not None:
                        _add(sig, state == "labeled", _desc_line(sig[1], sig[2], sig[3], sig[4]))
                elif len(cont) > 2 and cont[2]:
                    # fmt='none' 时只有误差棒 LineCollection
                    bar_coll = cont[2][0]
                    if _visible(bar_coll):
                        sig = _artist_sig(bar_coll)
                        if sig is not None:
                            _add(sig, state == "labeled", _desc_fill(sig[1], sig[2]))

        # 仅把纯色带（fill_between / PolyCollection）与同色折线合并
        # （均值线+置信带属同一序列）；scatter（PathCollection）不合并，避免漏检同色趋势线。
        line_colors = {sig[1] for sig in groups if sig[0] == "line"}
        for sig in [s for s in groups if s[0] == "fill" and groups[s].get("is_band")]:
            if len(sig[1]) == 1 and sig[1][0] in line_colors:
                merged = groups.pop(sig)
                for s2 in groups:
                    if s2[0] == "line" and s2[1] == sig[1][0]:
                        groups[s2]["labeled"] = groups[s2]["labeled"] or merged["labeled"]
                        break

        per_axes.append((idx, ax, groups))

    # ---- 第二阶段：逐轴对照 legend_explained 判定 ----
    problems: list[str] = []
    for idx, ax, groups in per_axes:
        n = len(groups)
        if n < 2:
            continue
        name = f"axes[{idx}]" + (f"「{ax.get_title()}」" if ax.get_title() else "")
        if not legends:
            descs = "、".join(g["desc"] for g in groups.values())
            problems.append(
                f"{name}: 检出 {n} 组视觉可分的序列（{descs}），但整图没有任何图例。"
                f"给每条序列的绘图调用加 label= 并调用 ax.legend(loc=...)；"
                f"仅当全部序列已就地直接标注时，才可用 save_fig(..., check_legends=False) 豁免"
            )
            continue

        missing = [
            g
            for sig, g in groups.items()
            if not any(_compatible(sig, e) for e in legend_explained)
        ]
        if missing:
            labeled_but_unshown = [g["desc"] for g in missing if g["labeled"]]
            unlabeled = [g["desc"] for g in missing if not g["labeled"]]
            parts = []
            if labeled_but_unshown:
                parts.append(
                    "以下序列写了 label= 但未出现在任何图例中（可能忘了调用 ax.legend()）："
                    + "；".join(labeled_but_unshown)
                )
            if unlabeled:
                parts.append(
                    "以下序列没有 label=（任何图例都不会收录它们）："
                    + "；".join(unlabeled)
                )
            problems.append(
                f"{name}: 图例不完整——"
                + "；".join(parts)
                + "。补 label= 并确保调用 ax.legend()；辅助元素显式 label=\"_nolegend_\""
            )

    if problems:
        raise RuntimeError("图例审计未通过（save_fig）:\n  - " + "\n  - ".join(problems))


def _line_marker_state(art) -> tuple:
    """提取 Line2D 的 marker 填充身份，区分实心与空心。"""
    mk = _marker(art)
    if not mk:
        return ("nomarker",)
    mfc = _valid_rgb(art.get_markerfacecolor())
    if mfc is not None:
        return ("solid", mfc)
    mec = _valid_rgb(art.get_markeredgecolor())
    if mec is not None:
        return ("hollow", mec)
    line_rgb = _valid_rgb(art.get_color())
    if line_rgb is not None:
        return ("solid", line_rgb)
    return ("solid", None)


def _artist_sig(art):
    """把 artist 归一成序列签名；不构成序列时返回 None。"""
    import matplotlib.lines as mlines

    if isinstance(art, mlines.Line2D):
        rgba = _rgba(art.get_color())
        if _transparent(rgba):
            return None
        mk = _marker(art)
        ls = _ls(art)
        mk_state = _line_marker_state(art)
        # 无连线时以 marker 主色作为视觉身份色（兼容空心/异色 marker）
        primary_rgb = rgba[:3]
        if not ls and mk and len(mk_state) == 2 and mk_state[1] is not None:
            primary_rgb = mk_state[1]
        return ("line", primary_rgb, ls, mk, mk_state)
    try:
        fc_key = _faces_key(art.get_facecolor)
        if not _all_transparent(fc_key):
            return ("fill", _rgb_only(fc_key), "solid")
        ec_key = _faces_key(art.get_edgecolor)  # 空心散点：描边色才是身份
        if not _all_transparent(ec_key):
            return ("fill", _rgb_only(ec_key), "hollow")
    except AttributeError:
        return None
    return None


def _handle_sig(h):
    """图例句柄签名。Line2D 代理以 marker 展示序列，marker 色与实心/空心状态
    优先于线色——空心 marker 代理的线色可能是默认周期色，不代表序列身份。"""
    import matplotlib.lines as mlines
    from matplotlib.patches import Patch

    if isinstance(h, mlines.Line2D):
        mk = _marker(h)
        ls = _ls(h)
        mk_state = _line_marker_state(h)
        if mk and len(mk_state) == 2 and mk_state[1] is not None:
            primary_rgb = mk_state[1]
            return ("line", primary_rgb, ls, mk, mk_state)
        return _artist_sig(h)
    if isinstance(h, Patch):
        return _artist_sig(h)
    # 误差棒句柄（ErrorbarContainer 本身可能直接出现在 legend_handles 中）
    from matplotlib.container import ErrorbarContainer

    if isinstance(h, ErrorbarContainer):
        if h[0] is not None:
            return _artist_sig(h[0])
        if len(h) > 2 and h[2]:
            return _artist_sig(h[2][0])
        return None
    return _artist_sig(h)


def _valid_rgb(color):
    """解析出有效非透明 RGB；'auto'/'none'/非法色返回 None。"""
    rgba = _rgba(color)
    if len(rgba) == 4 and not _transparent(rgba):
        return rgba[:3]
    return None


def _compatible(sig_a: tuple, sig_b: tuple) -> bool:
    """判断两个序列签名是否指同一视觉序列：
    - 精确相等
    - bar 对应图例里的 Patch/fill 句柄（同色且同实心/空心）
    - 点状序列（scatter PathCollection 与纯 marker Line2D）要求同色且同实心/空心；
      若双方都带 marker 形状信息，还必须 marker 形状一致。
    """
    if sig_a == sig_b:
        return True

    # bar container vs legend Patch handle
    if {sig_a[0], sig_b[0]} == {"bar", "fill"}:
        bar_sig = sig_a if sig_a[0] == "bar" else sig_b
        fill_sig = sig_b if sig_a[0] == "bar" else sig_a
        return len(fill_sig[1]) == 1 and bar_sig[1] == fill_sig[1]

    # fill_between band vs legend Patch handle (ignoring fill state mismatch if Patch is solid)
    if sig_a[0] == "fill" and sig_b[0] == "fill":
        return sig_a[1] == sig_b[1] and sig_a[2] == sig_b[2]

    # line vs fill (scatter <-> Line2D proxy handle)
    def _is_point_line(s: tuple) -> bool:
        return s[0] == "line" and s[2] == "" and bool(s[3])

    if (_is_point_line(sig_a) and sig_b[0] == "fill") or (
        _is_point_line(sig_b) and sig_a[0] == "fill"
    ):
        ln_sig = sig_a if sig_a[0] == "line" else sig_b
        fl_sig = sig_b if sig_a[0] == "line" else sig_a
        if len(fl_sig[1]) != 1:
            return False
        ln_state = ln_sig[4][0]  # "solid" or "hollow"
        fl_state = fl_sig[2]     # "solid" or "hollow"
        return ln_sig[1] == fl_sig[1][0] and ln_state == fl_state

    # 两条纯 marker Line2D：必须同色、同 marker、同实心/空心
    if _is_point_line(sig_a) and _is_point_line(sig_b):
        return sig_a[1] == sig_b[1] and sig_a[3] == sig_b[3] and sig_a[4][0] == sig_b[4][0]

    # 折线匹配图例中 Line2D 句柄（仅忽略线宽等无关差异时已在 == 命中；
    # 若一条为纯色 fill_between 并入折线、图例句柄是 Patch，也已在上方匹配）
    return False


def _label_state(art) -> str:
    """labeled=有有效 label；skip=显式 _nolegend_；unlabeled=空或自动生成的 _lineN/_childN。"""
    lbl = str(art.get_label())
    if lbl == "_nolegend_":
        return "skip"
    return "labeled" if lbl and not lbl.startswith("_") else "unlabeled"


def _visible(art) -> bool:
    if art is None or not art.get_visible():
        return False
    alpha = art.get_alpha()
    return alpha is None or alpha > 0


def _rgba(color) -> tuple:
    import matplotlib.colors as mcolors

    try:
        return tuple(round(float(v), 3) for v in mcolors.to_rgba(color))
    except (ValueError, TypeError):
        return ("unparsed", str(color))


def _transparent(rgba) -> bool:
    return len(rgba) == 4 and rgba[3] == 0


def _is_light(rgb) -> bool:
    """近白浅色（三通道均值 ≥0.85）在白底图上不可作数据序列，视为底纹装饰。"""
    return len(rgb) == 3 and sum(rgb) / 3 >= 0.85


def _ls(art) -> str:
    ls = art.get_linestyle()
    return "" if ls in ("None", "none", " ", "") else str(ls)


def _marker(art) -> str:
    m = art.get_marker()
    return "" if m in (None, "None", "none", "") else str(m)


def _is_ref_line(ln) -> bool:
    """axvline / axhline 式直线参考线：恰两个数据点且 x 恒定或 y 恒定。"""
    try:
        xd = np.asarray(ln.get_xdata(orig=False), dtype=float)
        yd = np.asarray(ln.get_ydata(orig=False), dtype=float)
    except (Exception, ValueError):
        return False
    return (xd.size == 2 and xd[0] == xd[1]) or (yd.size == 2 and yd[0] == yd[1])


def _faces_key(getter) -> tuple:
    try:
        fc = np.asarray(getter(), dtype=float)
    except Exception:
        return ("?",)
    if fc.size == 0:
        return ("none",)
    if fc.ndim == 1:
        fc = fc.reshape(1, -1)
    return tuple(sorted({tuple(round(float(v), 3) for v in row) for row in fc}))


def _all_transparent(key) -> bool:
    if key in ("?", ("none",)):
        return True
    rows = [row for row in key if isinstance(row, tuple)]
    if not rows:
        return True
    return all(len(row) >= 4 and row[3] == 0 for row in rows)


def _rgb_only(key) -> tuple:
    """去掉 alpha 通道，只留 RGB 作为分组身份。"""
    return tuple(sorted({row[:3] for row in key if isinstance(row, tuple) and len(row) >= 3}))


def _hex(rgb) -> str:
    import matplotlib.colors as mcolors

    try:
        return mcolors.to_hex(tuple(rgb[:3])).upper()
    except (ValueError, TypeError):
        return str(rgb)


def _desc_line(rgb, ls: str, mk: str, mk_state: tuple = ("nomarker",)) -> str:
    parts = ["折线"]
    if mk:
        fill_tag = "空心" if mk_state[0] == "hollow" else "实心"
        parts.append(f"marker={mk}({fill_tag})")
    if ls:
        parts.append(f"线型={ls}")
    return f"{'/'.join(parts)} 颜色 {_hex(rgb)}"


def _desc_fill(rgb_rows, fill_state: str = "solid") -> str:
    tag = "空心" if fill_state == "hollow" else "填充"
    if len(rgb_rows) == 1:
        return f"{tag}/散点/柱 颜色 {_hex(rgb_rows[0])}"
    return f"{tag}/散点/柱 共 {len(rgb_rows)} 种颜色"


def _check_embedded_fonts(pdf: Path) -> None:
    pdffonts = shutil.which("pdffonts")
    if pdffonts:
        result = subprocess.run(
            [pdffonts, str(pdf)], capture_output=True, text=True, check=False
        )
        unembedded = []
        for line in result.stdout.splitlines()[2:]:  # 跳过两行表头
            flags = re.findall(r"\b(yes|no)\b", line)
            if flags and flags[0] == "no":  # 每行第一个 yes/no 是 emb 列
                unembedded.append(line.split()[0])
        if unembedded:
            raise RuntimeError(
                f"字体未嵌入（pdf.fonttype 应为 42）: {', '.join(unembedded)}"
            )
        print("[fonts] 全部字体已嵌入 (pdffonts emb=yes)")
        return

    mutool = shutil.which("mutool")
    if mutool:
        result = subprocess.run(
            [mutool, "info", "-F", str(pdf)], capture_output=True, text=True, check=False
        )
        if result.returncode != 0:
            raise RuntimeError(f"mutool 字体检查失败: {result.stderr.strip()}")
        # 仅在输出中存在字体行时提示检查完成；未嵌入常见表现为无 subset/embedded 标记或 Type1 标准 14 字体
        font_lines = [
            ln.strip()
            for ln in result.stdout.splitlines()
            if ln.strip() and not ln.strip().startswith(("Fonts", str(pdf), "PDF-"))
        ]
        print(f"[fonts] 已通过 mutool info -F 核对字体（检出 {len(font_lines)} 项，无 pdffonts 时请人工复核嵌入状态）")
        return

    warnings.warn(
        "未找到 pdffonts 或 mutool，跳过 PDF 字体嵌入核验；请确认环境中已安装 poppler-utils 或 mupdf-tools。",
        stacklevel=2,
    )
