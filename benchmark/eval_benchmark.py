"""轨迹热点聚类基准评测脚本

对 KMeans / DBSCAN / HDBSCAN / ST-DBSCAN 四种算法做参数网格实验，统一记录
簇数、噪声比例、轮廓系数、DBI、运行耗时，输出 CSV、Markdown 小结与图表。

数据说明：使用合成轨迹数据（多个高斯热点 + 均匀噪声 + 通勤时段分布），
仅用于验证算法选型流程与参数敏感性，不代表真实业务数据规模。

运行：.\.venv\Scripts\python.exe benchmark\eval_benchmark.py
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import hdbscan
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager

for _name in ("Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "Source Han Sans SC"):
    if any(f.name == _name for f in font_manager.fontManager.ttflist):
        plt.rcParams["font.family"] = _name
        break
plt.rcParams["axes.unicode_minus"] = False
import numpy as np
import pandas as pd
from sklearn.cluster import DBSCAN, KMeans
from sklearn.metrics import davies_bouldin_score, silhouette_score
from sklearn.neighbors import BallTree

RNG = np.random.default_rng(42)
OUT = Path(__file__).resolve().parent

# ---------------------------------------------------------------- 数据生成
LAT0, LON0 = 22.27, 113.57          # 珠海附近
M_PER_LAT, M_PER_LON = 111_000.0, 102_000.0

# (lat_off, lon_off, sigma_m, weight, 时段峰值)
HOTSPOTS = [
    (0.010, 0.012, 220, 0.24, (8, 18)),
    (-0.014, 0.018, 260, 0.21, (9, 17)),
    (0.022, -0.020, 320, 0.19, (7, 19)),
    (-0.026, -0.008, 180, 0.18, (8, 20)),
    (0.004, 0.034, 400, 0.18, (10, 16)),
]
N_HOTSPOT, N_NOISE = 18_000, 2_000


def build_dataset() -> pd.DataFrame:
    rows = []
    for lat_off, lon_off, sigma, weight, peaks in HOTSPOTS:
        n = int(N_HOTSPOT * weight)
        lat = LAT0 + lat_off + RNG.normal(0, sigma / M_PER_LAT, n)
        lon = LON0 + lon_off + RNG.normal(0, sigma / M_PER_LON, n)
        # 双峰通勤时段
        hours = np.where(
            RNG.random(n) < 0.5,
            RNG.normal(peaks[0], 0.8, n),
            RNG.normal(peaks[1], 1.2, n),
        )
        rows.append(pd.DataFrame({"lat": lat, "lon": lon, "hour": np.clip(hours, 0, 23.99)}))
    lat = LAT0 + RNG.uniform(-0.035, 0.035, N_NOISE)
    lon = LON0 + RNG.uniform(-0.045, 0.045, N_NOISE)
    rows.append(pd.DataFrame({"lat": lat, "lon": lon, "hour": RNG.uniform(0, 24, N_NOISE)}))

    df = pd.concat(rows, ignore_index=True)
    df["timestamp"] = pd.Timestamp("2026-04-01") + pd.to_timedelta(df["hour"], unit="h")
    # 投影到米制平面，保证距离与网格单位一致
    df["x"] = (df["lon"] - LON0) * M_PER_LON
    df["y"] = (df["lat"] - LAT0) * M_PER_LAT
    df["t"] = df["hour"]
    return df


# ---------------------------------------------------------------- 评测工具
def safe_write_csv(df: pd.DataFrame, path: Path) -> None:
    """写入 CSV；若目标文件被 Excel/WPS 占用则改名保存，避免整轮实验白跑。"""
    try:
        df.to_csv(path, index=False, encoding="utf-8-sig")
    except PermissionError:
        alt = path.with_name(f"{path.stem}_new{path.suffix}")
        df.to_csv(alt, index=False, encoding="utf-8-sig")
        print(f"{path.name} 被占用，已改写入 {alt.name}")


def evaluate(labels: np.ndarray, coords: np.ndarray, elapsed: float, name: str, params: dict) -> dict:
    labels = np.asarray(labels)
    mask = labels != -1
    uniq = np.unique(labels[mask])
    n_clusters = int(uniq.size)
    noise_ratio = float(1 - mask.mean())

    sil, dbi = None, None
    if n_clusters >= 2 and mask.sum() > 20:
        c, lb = coords[mask], labels[mask]
        if len(c) > 5000:  # 轮廓系数抽样，控制耗时
            idx = RNG.choice(len(c), 5000, replace=False)
            c, lb = c[idx], lb[idx]
        try:
            sil = float(silhouette_score(c, lb))
            dbi = float(davies_bouldin_score(c, lb))
        except ValueError:
            sil = dbi = None

    return {
        "algorithm": name,
        "params": json.dumps(params, ensure_ascii=False),
        "n_clusters": n_clusters,
        "noise_ratio": round(noise_ratio, 4),
        "silhouette": None if sil is None else round(sil, 4),
        "dbi": None if dbi is None else round(dbi, 4),
        "seconds": round(elapsed, 3),
    }


def run_st_two_stage(
    coords: np.ndarray,
    times: np.ndarray,
    eps1: float,
    eps2: float,
    min_pts: int,
) -> np.ndarray:
    """两阶段时空聚类：先做空间 DBSCAN 得到热点，再在每个热点内按时间切段。

    直接对 (空间, 时间) 做密度连通容易出现链式合并——相邻时段的热点经由时间边
    串成一个巨型簇。先空间后时间的两阶段做法保证每个簇都落在单个空间热点内，
    并且只覆盖局部时段，避免跨时段合并。
    """
    spatial = DBSCAN(eps=eps1, min_samples=min_pts).fit_predict(coords)
    labels = np.full(len(coords), -1, dtype=int)
    next_id = 0
    for cid in np.unique(spatial):
        if cid == -1:
            continue
        idx = np.flatnonzero(spatial == cid)
        seg = DBSCAN(eps=eps2, min_samples=max(3, min_pts // 2)).fit_predict(times[idx].reshape(-1, 1))
        for s in np.unique(seg):
            if s == -1:
                continue
            labels[idx[seg == s]] = next_id
            next_id += 1
    return labels



def run_st_dbscan(coords: np.ndarray, times: np.ndarray, eps1: float, eps2: float, min_pts: int) -> np.ndarray:
    """原始实现（对照基线）：空间 eps1(米) + 时间 eps2(小时) 双阈值密度连通。"""
    tree = BallTree(coords)
    neighbors = tree.query_radius(coords, r=eps1)
    n = len(coords)
    is_core = np.zeros(n, dtype=bool)
    for i, nb in enumerate(neighbors):
        if len(nb) < min_pts:
            continue
        keep = nb[np.abs(times[nb] - times[i]) <= eps2]
        if len(keep) >= min_pts:
            is_core[i] = True

    parent = np.arange(n)

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for i in np.flatnonzero(is_core):
        keep = neighbors[i][np.abs(times[neighbors[i]] - times[i]) <= eps2]
        keep = keep[is_core[keep]]
        for j in keep:
            union(i, j)

    labels = np.full(n, -1, dtype=int)
    roots = {}
    for i in np.flatnonzero(is_core):
        r = find(i)
        labels[i] = roots.setdefault(r, len(roots))
    return labels


# ---------------------------------------------------------------- 主流程
def main() -> None:
    df = build_dataset()
    df.to_csv(OUT / "synthetic_trajectory.csv", index=False, encoding="utf-8")
    coords = df[["x", "y"]].to_numpy()
    times = df["t"].to_numpy()
    print(f"数据集：{len(df)} 条记录，{len(HOTSPOTS)} 个植入热点 + 均匀噪声")

    rows = []

    for k in range(3, 11):
        t0 = time.perf_counter()
        labels = KMeans(n_clusters=k, random_state=42, n_init=10).fit_predict(coords)
        rows.append(evaluate(labels, coords, time.perf_counter() - t0, "kmeans", {"k": k}))

    for eps in (100, 250, 500, 1000):
        for ms in (5, 10, 20):
            t0 = time.perf_counter()
            labels = DBSCAN(eps=eps, min_samples=ms).fit_predict(coords)
            rows.append(evaluate(labels, coords, time.perf_counter() - t0, "dbscan", {"eps_m": eps, "min_samples": ms}))

    for mcs in (20, 50, 100):
        for ms in (5, 10):
            t0 = time.perf_counter()
            labels = hdbscan.HDBSCAN(min_cluster_size=mcs, min_samples=ms).fit_predict(coords)
            rows.append(evaluate(labels, coords, time.perf_counter() - t0, "hdbscan", {"min_cluster_size": mcs, "min_samples": ms}))

    for eps1 in (150, 300):
        for eps2 in (1.0, 2.0):
            for ms in (5, 10):
                t0 = time.perf_counter()
                labels = run_st_dbscan(coords, times, eps1, eps2, ms)
                rows.append(evaluate(labels, coords, time.perf_counter() - t0, "st_dbscan",
                                     {"eps1_m": eps1, "eps2_h": eps2, "min_pts": ms}))

    # 改进版：两阶段（先空间热点，再簇内时间切段），抑制时间边链式合并
    for eps1 in (100, 150, 300):
        for eps2 in (1.0, 2.0, 3.0):
            t0 = time.perf_counter()
            labels = run_st_two_stage(coords, times, eps1, eps2, 20)
            rows.append(evaluate(labels, coords, time.perf_counter() - t0, "st_two_stage",
                                 {"eps1_m": eps1, "eps2_h": eps2, "min_pts": 20}))

    res = pd.DataFrame(rows)
    safe_write_csv(res, OUT / "benchmark_results.csv")

    # 每个算法的最优组合（轮廓系数优先，DBI 次之）
    best = (
        res.sort_values(["silhouette", "dbi"], ascending=[False, True], na_position="last")
        .groupby("algorithm", as_index=False)
        .first()
    )
    best.to_csv(OUT / "benchmark_best_by_algorithm.csv", index=False, encoding="utf-8-sig")
    # ---------------- 图表
    km = res[res.algorithm == "kmeans"].copy()
    km["k"] = [json.loads(p)["k"] for p in km["params"]]
    km = km.sort_values("k")
    ks = km["k"].tolist()
    fig, ax1 = plt.subplots(figsize=(7, 4))
    ax1.plot(ks, km["silhouette"], "o-", color="#2b6cb0", label="轮廓系数")
    ax1.set_xlabel("KMeans 簇数 k")
    ax1.set_ylabel("轮廓系数", color="#2b6cb0")
    ax2 = ax1.twinx()
    ax2.plot(ks, km["dbi"], "s--", color="#c05621", label="DBI")
    ax2.set_ylabel("DBI（越低越好）", color="#c05621")
    ax1.set_title("KMeans：簇数对聚类质量的影响")
    fig.tight_layout()
    fig.savefig(OUT / "fig_kmeans_k.png", dpi=160)
    plt.close(fig)

    db = res[res.algorithm == "dbscan"].copy()
    db["eps"] = [json.loads(p)["eps_m"] for p in db["params"]]
    db["ms"] = [json.loads(p)["min_samples"] for p in db["params"]]
    fig, ax = plt.subplots(figsize=(7, 4))
    for ms, g in db.groupby("ms"):
        g = g.sort_values("eps")
        ax.plot(g["eps"], g["n_clusters"], "o-", label=f"min_samples={ms}")
    ax.set_xscale("log")
    ax.set_xlabel("DBSCAN eps（米，对数轴）")
    ax.set_ylabel("识别出的簇数")
    ax.set_title("DBSCAN：eps 与 min_samples 对簇数的影响")
    ax.legend()
    fig.tight_layout()
    fig.savefig(OUT / "fig_dbscan_sensitivity.png", dpi=160)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(7, 4))
    piv = db.pivot_table(index="eps", columns="ms", values="noise_ratio")
    im = ax.imshow(piv.to_numpy(), cmap="YlOrRd", aspect="auto")
    ax.set_xticks(range(len(piv.columns)), piv.columns)
    ax.set_yticks(range(len(piv.index)), piv.index)
    ax.set_xlabel("min_samples")
    ax.set_ylabel("eps（米）")
    ax.set_title("DBSCAN 噪声比例热力图")
    fig.colorbar(im, ax=ax, label="噪声比例")
    fig.tight_layout()
    fig.savefig(OUT / "fig_dbscan_noise_heatmap.png", dpi=160)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(7, 4))
    order = best.sort_values("seconds")
    ax.barh(order["algorithm"], order["seconds"], color="#4a5568")
    ax.set_xscale("log")
    ax.set_xlabel("最优参数下耗时（秒，对数轴）")
    ax.set_title("各算法最优参数下的运行耗时（2 万条记录）")
    fig.tight_layout()
    fig.savefig(OUT / "fig_runtime.png", dpi=160)
    plt.close(fig)

    # ST-DBSCAN 与两阶段改进版的对比
    st_all = res[res.algorithm.isin(["st_dbscan", "st_two_stage"])].copy()
    if not st_all.empty:
        grp = st_all.loc[st_all.groupby("algorithm")["silhouette"].idxmax()].set_index("algorithm")
        fig, axes = plt.subplots(1, 2, figsize=(9, 3.6))
        for ax, col, title, color in (
            (axes[0], "silhouette", "轮廓系数（越高越好）", "#2b6cb0"),
            (axes[1], "dbi", "DBI（越低越好）", "#c05621"),
        ):
            vals = grp[col].to_numpy()
            ax.bar(["原实现（链式）", "两阶段改进"], vals, color=[color, "#2f855a"])
            ax.set_title(title)
            for i, v in enumerate(vals):
                ax.text(i, v, f"{v:.2f}", ha="center", va="bottom", fontsize=9)
        fig.suptitle("ST-DBSCAN：链式合并修复前后对比（各自最优参数）")
        fig.tight_layout()
        fig.savefig(OUT / "fig_st_dbscan_fix.png", dpi=160)
        plt.close(fig)

    # ---------------- Markdown 表格（结论由 benchmark_summary.md 维护）
    lines = [
        "# 轨迹热点聚类评测：数据与最优组合表",
        "",
        f"- 数据：合成轨迹 {len(df)} 条（{len(HOTSPOTS)} 个高斯热点 + {N_NOISE} 条均匀噪声，双峰通勤时段）",
        f"- 参数组合：{len(res)} 组（KMeans {len(km)} / DBSCAN {len(db)} / "
        f"HDBSCAN {(res.algorithm == 'hdbscan').sum()} / ST-DBSCAN {(res.algorithm == 'st_dbscan').sum()} / "
        f"ST-DBSCAN 两阶段改进 {(res.algorithm == 'st_two_stage').sum()}）",
        "- 指标：簇数、噪声比例、轮廓系数（抽样 5000 点）、DBI、运行耗时",
        "",
        "## 各算法最优组合",
        "",
        "| 算法 | 参数 | 簇数 | 噪声比例 | 轮廓系数 | DBI | 耗时(s) |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]

    def fmt(value, digits: int = 4) -> str:
        return "" if pd.isna(value) else f"{value:.{digits}f}"

    for _, r in best.iterrows():
        lines.append(
            f"| {r['algorithm']} | {r['params']} | {r['n_clusters']} | {r['noise_ratio']:.2%} | "
            f"{fmt(r['silhouette'])} | {fmt(r['dbi'])} | {r['seconds']:.3f} |"
        )
    (OUT / "benchmark_tables.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(best.to_string(index=False))
    print(f"\n输出已写入：{OUT}")


if __name__ == "__main__":
    main()
