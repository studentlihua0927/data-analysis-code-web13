import os
import pandas as pd
import re
from collections import Counter

def run_liv(folder_path):
    """
    LIV 数据分析函数（2025精简版）
    - 自动读取文件名包含 "OC" 或 "0V" 的 CSV 文件
    - 筛选电压第一行在 -0.5 ~ 0.5 范围内的文件
    - 输出 liv_summary.csv，包含 Device Type、Threshold Current、Power@150mA、WPE (%)、Device ID
    """

    try:
        # 1. 读取所有包含 "OC" 或 "0V" 的 CSV 文件
        files = sorted([
            f for f in os.listdir(folder_path)
            if f.endswith('.csv') and ("OC" in f or "0V" in f)
        ])
        if not files:
            return "未找到符合条件的 CSV 文件，请检查文件夹内容。"

        latest_results = {}
        device_count = Counter()

        # 2. 遍历文件进行分析
        for file in files:
            file_path = os.path.join(folder_path, file)
            df = pd.read_csv(file_path)

            # 检查第一行电压是否在 ±0.5 范围内
            first_voltage = pd.to_numeric(df.iloc[0, 1], errors='coerce')
            if not (-0.5 <= first_voltage <= 0.5):
                continue

            # 获取数值列
            current = pd.to_numeric(df.iloc[:, 0], errors='coerce')  # mA
            voltage = pd.to_numeric(df.iloc[:, 1], errors='coerce')  # V
            power = pd.to_numeric(df.iloc[:, 2], errors='coerce')    # mW

            # 提取 Device ID
            matches = re.findall(r"\d-\d-\d{4}", file)
            if not matches:
                continue
            device_id = matches[0]
            device_count[device_id] += 1

            # 阈值电流：首次功率超过 0.2 mW 的电流值
            threshold_idx = power[power > 0.2].index.min()
            threshold_current = current.iloc[threshold_idx] if pd.notna(threshold_idx) else None

            # 150mA 功率
            power_150 = power[current == 150].values[0] if 150 in current.values else None

            # 最大 WPE (%)
            wpe_series = power / (current * voltage) * 100
            wpe_series = wpe_series.replace([float('inf'), -float('inf')], pd.NA).dropna()
            wpe_max = round(wpe_series.max(), 2) if not wpe_series.empty else None

            # 类型识别
            if "-6-" in file:
                device_type = 6
            elif "-7-" in file:
                device_type = 7
            elif "-8-" in file:
                device_type = 8
            else:
                device_type = "Unknown"

            # 存储结果，key 为 device_id，后来的会覆盖前面的
            latest_results[device_id] = [
                device_type,
                threshold_current,
                power_150,
                wpe_max,
                device_id
            ]

        # 3. 转为 DataFrame 并保存
        result_df = pd.DataFrame(
            list(latest_results.values()),
            columns=["Device Type", "Threshold Current (mA)", "Power at 150 mA (mW)", "WPE (%)", "Device ID"]
        )

        output_path = os.path.join(folder_path, "liv_summary.csv")
        result_df.to_csv(output_path, index=False, encoding="utf-8-sig")

        # 4. 信息输出
        result_msg = (
            f"分析完成！已生成 liv_summary.csv\n"
            f"总文件数：{len(files)}，有效器件数：{len(result_df)}\n"
        )
        duplicates = {k: v for k, v in device_count.items() if v > 1}
        if duplicates:
            result_msg += "重复测试器件：\n" + "\n".join(f"- {k}：{v} 次" for k, v in duplicates.items())

        return result_msg

    except Exception as e:
        return f"分析失败：{e}"


# 测试模式
if __name__ == "__main__":
    folder = os.path.dirname(os.path.abspath(__file__))
    print(run_liv(folder))