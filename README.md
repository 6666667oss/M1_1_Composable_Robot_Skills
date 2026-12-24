# M1.1: Composable Robot Skills from Human Videos

**Can Independently Learned Robot Skills Predict Their Compatibility?**  
*Contact-Aware Skill Composition from Human Videos Across Robot Embodiments*

## 项目状态与核心文档
- **总科研蓝图（两轮共创定稿）**：[docs/M1_1_Master_Research_Plan.md](docs/M1_1_Master_Research_Plan.md)
- **双系统（Windows + Ubuntu 24.04）与多卡（5090/L40/H100/A800）部署指南**：[docs/SETUP_DUALBOOT_AND_CLUSTER.md](docs/SETUP_DUALBOOT_AND_CLUSTER.md)
- **升级版每日科研情报雷达 Prompt**：[docs/daily_radar_prompt_v2.md](docs/daily_radar_prompt_v2.md)

## 硬件无关架构设计原则
由于 2027 年 1–3 月上真机的具体机械臂与多指灵巧手型号待定，本仓库从第一天起严格分离：
1. **统一物体中心接口层** (`m1_1/interfaces/handoff_schema.py`)：冻结四分量状态 $z=(z_{\mathrm{pose}}, z_{\mathrm{surface}}+\Omega^r, z_{\mathrm{resource}}, z_{\mathrm{dyn}})$、交接协议 $h$、需求签名 $d_j=\{C,V,R,W,K\}$、9 类物理诊断错误码，以及 **2027H2 SMPL-X / 4D HOI** 预留字段（三角面片重心坐标、多假设溯源）。
2. **可插拔构型适配器** (`m1_1/interfaces/embodiment_adapter.py` + `configs/embodiments/*.yaml`)：MVV-Sim 阶段默认采用标准开源机械臂占位配置（如 Franka FR3 单/双臂），真机型号确定后只需替换对应 YAML + 适配器类，核心接口与评分器 $F_\Theta$ **零改动**。

## Week 1（2026.12.23 – 12.28）立即开工命令

### 1. 纯 CPU 零依赖预检（Windows 或 Ubuntu 均可立刻运行！）
```bash
# 1) 生成 Train/Calib/Dev/Blind(8) 参数化带把量杯族资产 + 凸分解子组件 + 规范表面点云（含 triangle_id + 重心坐标）
python scripts/generate_cup_assets.py --config configs/cup_family_splits.yaml --out assets/generated_cups

# 2) 方案 γ（同路径快慢横移/倾转方向性扳手反转）解析物理窗口预检（提前锁定 12.24–12.26 实测参数范围！）
python scripts/analytical_gamma_precheck.py --config configs/week1_gamma_alpha_probe.yaml
```

### 2. Ubuntu + Isaac Lab v3.1 物理验证（12.24–12.26 跑在 5090 / L40 / H100 / A800 上）
```bash
# 一键检测 GPU 并初始化 Isaac Lab v3.1 环境
./scripts/bootstrap_ubuntu_env.sh

# 运行 Week 1 接触传感器 + A/B 悬持 + 方案 γ 窗口扫频探针
python scripts/week1_isaaclab_probe.py --config configs/week1_gamma_alpha_probe.yaml --mode gamma_sweep
```
