import os
import re
import pandas as pd

# 器件类型排序：6 < 7 < 8
_TYPE_SORT_KEY = {6: 0, 7: 1, 8: 2}

# 在整个文件名里寻找 x-x-xxxx(+) 片段；第三段至少4位
_ID_PATTERN = re.compile(r"(\d+)-(\d+)-(\d{4,})")

_NUM_LINE = re.compile(r'^\s*[-+]?\d+(?:\.\d+)?\s*,\s*[-+]?\d+(?:\.\d+)?\s*$')

def _extract_device_id(file_name: str):
    """取文件名中“最后一个” x-x-xxxx(+) 作为 Device ID；无则返回 None。"""
    stem = os.path.splitext(os.path.basename(file_name))[0]
    matches = list(_ID_PATTERN.finditer(stem))
    if not matches:
        return None
    m = matches[-1]
    return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"

def _device_type_from_id(device_id: str):
    """从 Device ID 取中段为器件类型（6/7/8），并给排序键。"""
    m = _ID_PATTERN.fullmatch(device_id)
    if not m:
        return None, 9999
    mid = int(m.group(2))
    return mid, _TYPE_SORT_KEY.get(mid, 9999)

def _read_second_col_after_row32(csv_path: str) -> pd.Series | None:
    """
    扫描文件定位“第一行真正的数据(数字,数字)”；从 max(32, 数据起始行) 开始，
    取第二列，解析成 float Series（去除 NaN）。失败返回 None。
    """
    try:
        lines = open(csv_path, "r", encoding="ascii", errors="ignore").read().splitlines()
    except Exception:
        # 兜底尝试其他编码
        try:
            lines = open(csv_path, "r", encoding="latin1", errors="ignore").read().splitlines()
        except Exception:
            return None

    # 找到第一行像 "1300.9360, -52.444" 这样的数据行
    first_data_idx = None
    for i, line in enumerate(lines):
        if _NUM_LINE.match(line):
            first_data_idx = i
            break
    if first_data_idx is None:
        return None

    # 保留你“33行后”的约束：从 max(32, 数据起始行) 开始
    start = max(32, first_data_idx)

    vals = []
    for line in lines[start:]:
        if not _NUM_LINE.match(line):
            # 出现非数据行可以跳过（不立即停止，兼容文件尾巴有空行）
            continue
        parts = [p.strip() for p in line.split(",")]
        try:
            vals.append(float(parts[1]))
        except Exception:
            pass

    return pd.Series(vals, dtype=float) if len(vals) else pd.Series(dtype=float)

def run_osa_fine(folder_path: str):
    """
    输出列顺序：器件类型, Peak Power, 3dBm 通道数, 最小功率, Device ID
    规则：
      - 仅处理 .csv
      - Device ID = 文件名中“最后一个” x-x-xxxx(+)（如 1-6-2887）；无则跳过
      - 器件类型 = Device ID 中段数字（6/7/8）
      - 第二列从第33行(含)之后：Peak=最大值(保留2位)、3dB通道数=≥(Peak-3)个数、Min=最小值(保留2位)
      - 同一 Device ID 仅保留修改时间最新的文件（新增：显式比较 mtime 只在更“新”时覆盖）
      - 始终写出 osa_fine_summary.csv（即使结果为空）
      - 返回 DataFrame（供前端展示）
    """
    csv_files = sorted(
        (f for f in os.listdir(folder_path) if f.lower().endswith(".csv")),
        key=lambda f: os.path.getmtime(os.path.join(folder_path, f))
    )

    # device_id -> (器件类型, Peak, Count3dB, Min, Device ID, sortkey, mtime)
    latest = {}

    for fname in csv_files:
        fpath = os.path.join(folder_path, fname)
        mtime = os.path.getmtime(fpath)

        dev_id = _extract_device_id(fname)
        if dev_id is None:
            continue

        series = _read_second_col_after_row32(fpath)
        if series is None or series.empty:
            continue

        peak = float(series.max())
        minp = float(series.min())
        thr = peak - 3.0
        cnt3 = int((series >= thr).sum())

        dev_type, sortkey = _device_type_from_id(dev_id)
        if dev_type is None:
            continue

        # 只在“更新”的情况下覆盖（微小增强，保证最新数据迭代老数据）
        if (dev_id not in latest) or (mtime >= latest[dev_id][-1]):
            latest[dev_id] = (dev_type, round(peak, 2), cnt3, round(minp, 2), dev_id, sortkey, mtime)

    if latest:
        # 丢弃 mtime 列，保留既定 5 列并按 sortkey 排序
        rows = [(v[0], v[1], v[2], v[3], v[4], v[5]) for v in latest.values()]
        df_out = pd.DataFrame(
            rows, columns=["器件类型", "Peak Power", "3dBm 通道数", "最小功率", "Device ID", "__sortkey__"]
        ).sort_values(by="__sortkey__", kind="mergesort").drop(columns="__sortkey__")
    else:
        df_out = pd.DataFrame(columns=["器件类型", "Peak Power", "3dBm 通道数", "最小功率", "Device ID"])

    out_path = os.path.join(folder_path, "osa_fine_summary.csv")
    df_out.to_csv(out_path, index=False, encoding="utf-8-sig")
    return df_out

if __name__ == "__main__":
    folder = os.path.dirname(os.path.abspath(__file__))
    print(run_osa_fine(folder))