"""第 2 章练习 04：核对模拟 ROI 清单，比较双峰图的剖面，复算标准化值。"""
import argparse
import csv
import hashlib
import io
import json
import zipfile
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image

DATA = Path(__file__).resolve().parent / "roi_data"
ARCHIVE_SHA256 = "01dc2e34f7d3ff940c8ae1186844e5bb21a49dc3319d84f0822aef2dc4b857f1"
SAMPLE = "overlap_0125"
FIELDS = ("sample_id", "group_id", "label", "split")
SPLITS = ("train", "val", "test")
X, Y = 84, 96


def read_manifest(path):
    """一张图只能有一个编号，同组的图必须放在同一个集合。"""
    images, group_split = {}, {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if sorted(reader.fieldnames or []) != sorted(FIELDS):
            raise ValueError(f"{path.name} 需要四列 {', '.join(FIELDS)}")
        for row in reader:
            sample, group, label, split = (row[key] for key in FIELDS)
            where = f"{path.name} 第 {reader.line_num} 行，{sample}"
            if None in row or any(not key or key != key.strip() for key in (sample, group)):
                raise ValueError(f"{where} 列数或编号有误")
            if label not in ("0", "1") or split not in SPLITS:
                raise ValueError(f"{where} 标签或划分有误")
            if sample in images:
                raise ValueError(f"{where} 编号重复")
            if group in group_split and group_split[group] != split:
                raise ValueError(f"{where} 的组 {group} 跨越 {group_split[group]} 和 {split}")
            images[sample] = row
            group_split[group] = split
    if not images:
        raise ValueError(f"{path.name} 没有图像记录")
    return images


def check_subset(full, subset):
    for sample, row in subset.items():
        if sample not in full:
            raise ValueError(f"全量清单中找不到 {sample}")
        for field in ("split", "group_id", "label"):
            before, after = full[sample][field], row[field]
            if before != after:
                raise ValueError(f"{sample} 的 {field} 冲突，全量为 {before}，子集为 {after}")
    full_test = {s for s, row in full.items() if row["split"] == "test"}
    sub_test = {s for s, row in subset.items() if row["split"] == "test"}
    return len(full_test & sub_test)


def smooth(red, sigma):
    """对图像先逐行、再逐列做高斯平滑。边界作镜像延拓，边缘点不重复。"""
    if sigma == 0:
        return red
    radius = int(np.ceil(3 * sigma))
    offsets = np.arange(-radius, radius + 1)
    weights = np.exp(-0.5 * (offsets / sigma) ** 2)
    weights /= weights.sum()

    def filter_line(line):
        padded = np.pad(line, radius, mode="reflect")
        return np.convolve(padded, weights, mode="valid")

    horizontal = np.apply_along_axis(filter_line, 1, red)
    return np.apply_along_axis(filter_line, 0, horizontal)


def peak_metrics(profile):
    # 分界列只适用于这张双峰图的 y = 96 行。
    left = np.argmax(profile[:111])
    right = 111 + np.argmax(profile[111:])
    lower = min(profile[left], profile[right])
    valley = profile[left:right + 1].min()
    return lower, valley, lower - valley


def training_histogram(name, train_count):
    table = np.genfromtxt(DATA / "training_histograms.csv", delimiter=",",
                          names=True, dtype=np.int64, encoding="utf-8")
    counts = np.column_stack([table[f"{name}_{c}"] for c in "RGB"])
    if not np.array_equal(table["value"], np.arange(256)) or np.any(counts < 0):
        raise ValueError("直方图应覆盖 0 到 255，且频数非负")
    if not np.all(counts.sum(axis=0) == train_count * 224 * 224):
        raise ValueError(f"{name} 的训练图数量与直方图不符")
    return counts


def training_stats(name, train_count):
    """用每个像素值出现的次数加权，还原该训练集的通道均值和总体标准差。"""
    counts = training_histogram(name, train_count)
    # 原加载器先用 float32 缩放，再用 float64 统计。
    levels = (np.arange(256, dtype=np.float32) / 255).astype(np.float64)
    mean = (levels @ counts) / counts.sum(axis=0)
    variance = ((levels[:, None] - mean) ** 2 * counts).sum(axis=0) / counts.sum(axis=0)
    if np.any(variance == 0):
        raise ValueError(f"{name} 中有通道的标准差为零")
    return mean, np.sqrt(variance)


def archive_rows(archive, name, records):
    """核对七列原始清单、四列练习清单和按用途拆分的三份清单。"""
    def read_csv(stem):
        data = archive.read(f"manifests/{stem}.csv")
        return list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))

    rows = read_csv(name)
    if len(rows) != len(records) or {r["sample_id"] for r in rows} != records.keys():
        raise ValueError(f"{name} 图像编号或数量与练习清单不符")
    for row in rows:
        sample = row["sample_id"]
        if any(row[k] != records[sample][k] for k in FIELDS):
            raise ValueError(f"{name} 的 {sample} 与练习清单不符")
    prefix = "" if name == "all" else "subset600_"
    for split in SPLITS:
        if read_csv(prefix + split) != [r for r in rows if r["split"] == split]:
            raise ValueError(f"{name} 的 {split} 分表与总表不符")
    return {r["sample_id"]: r for r in rows}


def verify_archive(full, subset):
    """只读 ZIP 中的文件，逐图检查，并从训练图重新统计直方图。"""
    path = DATA / "roi_2770.zip"
    payload = path.read_bytes()
    digest = hashlib.sha256(payload).hexdigest()
    if digest != ARCHIVE_SHA256:
        raise ValueError("完整图包的 SHA-256 与发布版本不符")
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        rows = archive_rows(archive, "all", full)
        sub_rows = archive_rows(archive, "subset600", subset)
        if len(rows) != 2770 or len(sub_rows) != 600:
            raise ValueError("清单数量应为 2770 和 600")
        check_subset(rows, sub_rows)
        for sample, row in sub_rows.items():
            if rows[sample] != row:
                raise ValueError(f"{sample} 在两份原始清单中不一致")

        params = {}
        with archive.open("metadata/sample_parameters.jsonl") as stream:
            for line in stream:
                item = json.loads(line)
                sample = item["sample_id"]
                if sample in params:
                    raise ValueError(f"参数表中的 {sample} 编号重复")
                params[sample] = item
        if params.keys() != rows.keys():
            raise ValueError("参数表中的图像编号与清单不符")
        paths = [r["relative_path"] for r in rows.values()]
        if sorted(paths) != sorted(p for p in archive.namelist() if p.endswith(".png")):
            raise ValueError("图包中的 PNG 文件与清单不符")
        totals = {name: np.zeros((256, 3), dtype=np.int64) for name in ("all", "subset600")}
        for sample, row in rows.items():
            kind = {"0": "single", "1": "overlap"}[row["label"]]
            if row["class_name"] != kind or row["relative_path"] != f"images/{kind}/{sample}.png":
                raise ValueError(f"{sample} 路径或类别有误")
            raw = archive.read(row["relative_path"])
            if hashlib.sha256(raw).hexdigest() != params[sample]["sha256"]:
                raise ValueError(f"{sample} 的 SHA-256 校验失败")
            if sample == SAMPLE and raw != (DATA / f"{SAMPLE}.png").read_bytes():
                raise ValueError(f"{sample} 与练习样图不一致")
            with Image.open(io.BytesIO(raw)) as image:
                if image.format != "PNG" or image.size != (224, 224) or image.mode != "RGB":
                    raise ValueError(f"{sample} 的图像格式、尺寸或通道有误")
                image.load()
                if row["split"] == "train":
                    pixels = np.array(image.histogram()).reshape(3, 256).T
                    totals["all"] += pixels
                    if sample in sub_rows:
                        totals["subset600"] += pixels
        for name, records in [("all", rows), ("subset600", sub_rows)]:
            count = sum(r["split"] == "train" for r in records.values())
            if not np.array_equal(totals[name], training_histogram(name, count)):
                raise ValueError(f"{name} 的训练像素频数与直方图不符")
    return digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--check-subset", type=Path, metavar="CSV",
                         help="只检查指定子集与全量清单是否一致")
    options.add_argument("--verify-archive", action="store_true",
                         help="从完整图包逐图核对清单和训练像素频数，无需解压")
    args = parser.parse_args()
    full = read_manifest(DATA / "all.csv")
    subset = read_manifest(args.check_subset or DATA / "subset600.csv")
    common = check_subset(full, subset)
    print(f"共有编号 {len(full.keys() & subset.keys())}，合并去重后 {len(full.keys() | subset.keys())} 张")
    print(f"两份清单共有 {common} 张测试图，子集中所有图像的分组、标签和划分都与全量一致。")
    if args.check_subset:
        return
    if args.verify_archive:
        digest = verify_archive(full, subset)
        print("完整图包核对通过，2770 张 224 × 224 RGB 图像，两套训练像素频数逐项一致。")
        print(f"ZIP SHA-256  {digest}")

    if SAMPLE not in subset or subset[SAMPLE]["split"] != "test":
        raise ValueError(f"{SAMPLE} 应在两套清单的测试集中")
    with Image.open(DATA / f"{SAMPLE}.png") as image:
        if image.size != (224, 224) or image.mode != "RGB":
            raise ValueError("示例图应为 224 × 224 的 RGB 图像")
        rgb = np.asarray(image, dtype=np.float64)
    pixel = rgb[Y, X]
    print(f"\n{SAMPLE}  (x, y) = ({X}, {Y})  RGB = {pixel.astype(int).tolist()}")
    print("σ(px)   R(84,96)   较低峰顶    谷底   峰谷差")
    for sigma in (0, 6, 24):
        profile = smooth(rgb[:, :, 0], sigma)[Y]
        lower, valley, depth = peak_metrics(profile)
        print(f"{sigma:5} {profile[X]:10.1f} {lower:9.1f} {valley:7.1f} {depth:8.1f}")

    for name, records in [("all", full), ("subset600", subset)]:
        counts = Counter(row["split"] for row in records.values())
        print(f"\n{name}  共 {len(records)} 张，每批 16 张，保留最后一批")
        for split in SPLITS:
            n = counts[split]
            if not n:
                raise ValueError(f"{name} 的 {split} 集合为空")
            batches = (n + 15) // 16
            print(f"{split:5} {n:4} 张，{batches:3} 批，最后一批 {n - 16 * (batches - 1)} 张")
        mean, std = training_stats(name, counts["train"])
        z = (pixel / 255 - mean) / std
        print(f"原图红通道  均值 {mean[0]:.8f}  标准差 {std[0]:.8f}  z = {z[0]:.4f}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as error:
        raise SystemExit(f"检查未通过，{error}") from error
