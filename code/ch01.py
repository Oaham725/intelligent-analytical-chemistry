"""第1章练习：双波长背景通道系数变化。

固定真实浓度和背景，比较原校正公式在两种实际背景响应系数下的结果。
所有数值均为教学模拟值，不能用于实际水质判定。
运行方式：python code/ch01.py
"""

from __future__ import annotations


def simulate(c: float, background: float, k_actual: float) -> dict[str, float | None]:
    """用实际背景通道系数计算读数，并沿用按 0.50 建立的旧校正因子 2。"""
    a1 = 0.10 * c + background
    a2 = k_actual * background
    single_wavelength = a1 / 0.10
    corrected = (a1 - 2.0 * a2) / 0.10
    relative_error = None if c == 0 else (corrected - c) / c * 100
    return {
        "A1": a1,
        "A2": a2,
        "single_wavelength": single_wavelength,
        "corrected": corrected,
        "relative_error_percent": relative_error,
    }


def main() -> None:
    concentration = 4.00
    background = 0.15
    print("真实浓度 = 4.00 mg N/L，背景吸光度 = 0.15")
    print("实际系数   A1       A2       单波长值   旧公式校正值   相对误差")

    results = {}
    for k_actual in (0.50, 0.30):
        result = simulate(concentration, background, k_actual)
        results[k_actual] = result
        error = result["relative_error_percent"]
        error_text = "未定义" if error is None else f"{error:+.1f}%"
        print(
            f"{k_actual:>6.2f}   {result['A1']:.3f}   {result['A2']:.3f}"
            f"      {result['single_wavelength']:.2f} mg N/L"
            f"      {result['corrected']:.2f} mg N/L   {error_text}"
        )

    assert abs(results[0.50]["corrected"] - 4.00) < 1e-12
    assert abs(results[0.30]["corrected"] - 4.60) < 1e-12
    assert abs(results[0.30]["relative_error_percent"] - 15.0) < 1e-12
    print("复核通过：实际系数从 0.50 变为 0.30 时，旧公式输出 4.60 mg N/L，偏差 +15%。")


if __name__ == "__main__":
    main()
