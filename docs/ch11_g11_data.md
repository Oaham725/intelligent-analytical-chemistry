# G11 案例数据说明

# ch11_g11 合成数据说明

本目录不提交大体量二进制立方体（`ch11_g11_cube.npz` 约 10 MB，且可由代码确定复现）。

## 如何生成

```bash
python code/ch11_g11_hyperspectral_case.py --outdir ./ch11_outputs --seed 42
```

运行后在输出目录得到：

- `ch11_g11_cube.npz`：包含下列数组；
- `ch11_g11_metrics.json`：本次运行的关键指标（已在本目录保留一份 seed=42 的结果）；
- `fig1_cube_components_segmentation.png`、`fig2_threshold_split_deconv.png`。

## npz 字段

| 键 | 形状/类型 | 含义 |
|---|---|---|
| `noisy` | 64×64×120 float | 经 PSF 卷积、泊松噪声与读出噪声后的观测立方体 |
| `blurred` | 64×64×120 float | PSF 卷积后、加噪前的模糊立方体 |
| `clean` | 64×64×120 float | 模糊加噪前的“真值”立方体（仅用于教学评价） |
| `wave` | 120 float | 波数轴（800–1800 cm⁻¹） |
| `a1`,`a2` | 64×64 float | 两组分软化丰度图 |
| `psf` | 64×64 float | 归一化高斯点扩散函数（σ=1.5 px） |

## 复现条件

- Python 3.10+；仅需 NumPy 和 Matplotlib。案例脚本用 NumPy 实现高斯模糊，不要求安装 SciPy。
- 随机种子固定为 42；光子尺度、读出噪声、PSF σ 等参数见 `make_cube` 与 `acquire` 函数签名，可作为学生改编入口。
- 该数据完全由人为设定，只能用于验证算法与教学讨论，不能据此声称真实仪器达到相同分辨率或定量精度。
