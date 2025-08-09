import os
import re
import pandas as pd
import openpyxl  # ✅ 确保读取 .xlsx 时使用 openpyxl 引擎

# 器件类型排序：6 < 7 < 8（仅认 6/7/8）
_TYPE_SORT_KEY = {6: 0, 7: 1, 8: 2}

# 取文件名中“最后一个” x-x-xxxx（第三段≥4位）作为 Device ID
_ID_PATTERN = re.compile(r"(\d+)-(\d+)-(\d{4,})")

def _extract_device_id(file_name: str):
    """返回文件名中最后一个 x-x-xxxx 片段作为 Device ID；无匹配返回 None。"""
    stem = os.path.splitext(os.path.basename(file_name))[0]
    matches = list(_ID_PATTERN.finditer(stem))
    if not matches:
        return None
    m = matches[-1]
    return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"

def _device_type_from_id(device_id: str):
    """由 Device ID 的中段得到器件类型（仅 6/7/8 有效），返回 (type, sortkey)。"""
    m = _ID_PATTERN.fullmatch(device_id)
    if not m:
        return None, 9999
    mid = int(m.group(2))
    if mid in _TYPE_SORT_KEY:
        return mid, _TYPE_SORT_KEY[mid]
    return None, 9999  # 非 6/7/8 直接视为无效

def _read_second_column_max_int(xlsx_path: str):
    """
    读取 Excel 第一张表，取第 2 列的最大值并取整（int(round(max))）。
    若列不足/有前导说明行，则尝试 skiprows=1..5。
    失败返回 None。
    """
    def get_max_int(df_):
        if df_.shape[1] < 2:
            return None
        y = pd.to_numeric(df_.iloc[:, 1], errors="coerce").dropna()
        if y.empty:
            return None
        return int(round(float(y.max())))

    try:
        df = pd.read_excel(xlsx_path, sheet_name=0, header=0)
        v = get_max_int(df)
        if v is not None:
            return v
    except Exception:
        pass

    for skip in range(1, 6):
        try:
            df_try = pd.read_excel(xlsx_path, sheet_name=0, header=0, skiprows=skip)
            v = get_max_int(df_try)
            if v is not None:
                return v
        except Exception:
            continue
    return None

def run_osa_mapping(folder_path: str):
    """
    仅处理 .xlsx；输出列顺序：器件类型, Peak Number, Device ID
    规则：
      - Device ID = 文件名中“最后一个” x-x-xxxx
      - 器件类型 = Device ID 中段（仅 6/7/8，其他跳过）
      - Peak Number = 第一张表第 2 列最大值（取整）
      - 同一 Device ID 仅保留修改时间最新的一条
      - 写出 osa_mapping_summary.csv；返回中文概述字符串
    """
    xlsx_files = sorted(
        (f for f in os.listdir(folder_path) if f.lower().endswith(".xlsx")),
        key=lambda f: os.path.getmtime(os.path.join(folder_path, f))
    )

    # device_id -> (器件类型, Peak Number, Device ID, sortkey, mtime)
    latest = {}

    for fname in xlsx_files:
        fpath = os.path.join(folder_path, fname)
        mtime = os.path.getmtime(fpath)

        dev_id = _extract_device_id(fname)
        if dev_id is None:
            continue

        dev_type, sortkey = _device_type_from_id(dev_id)
        if dev_type is None:  # 过滤非 6/7/8
            continue

        peak_number = _read_second_column_max_int(fpath)
        if peak_number is None:
            continue

        # 只在更新时覆盖，保证“新数据迭代老数据”
        if (dev_id not in latest) or (mtime >= latest[dev_id][-1]):
            latest[dev_id] = (dev_type, peak_number, dev_id, sortkey, mtime)

    if not latest:
        # 仍写出空表，避免前端报错
        pd.DataFrame(columns=["器件类型", "Peak Number", "Device ID"]).to_csv(
            os.path.join(folder_path, "osa_mapping_summary.csv"),
            index=False, encoding="utf-8-sig"
        )
        return "未分析出任何有效数据。"

    df_out = pd.DataFrame(
        [(v[0], v[1], v[2], v[3]) for v in latest.values()],
        columns=["器件类型", "Peak Number", "Device ID", "__sortkey__"]
    ).sort_values(by="__sortkey__", kind="mergesort").drop(columns="__sortkey__")

    out_path = os.path.join(folder_path, "osa_mapping_summary.csv")
    df_out.to_csv(out_path, index=False, encoding="utf-8-sig")

    return f"OSA Mapping 分析完成，共分析 {len(df_out)} 个器件。"