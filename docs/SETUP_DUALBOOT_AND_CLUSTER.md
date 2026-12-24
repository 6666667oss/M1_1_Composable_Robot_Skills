# M1.1 双系统（Windows + Ubuntu 24.04）与多卡算力集群部署指南

> 针对你的**本机实测硬件**与**实验室集群 GPU**（`RTX 5090 / L40 / H100 / A800`）量身定制，兼顾**防硬盘数据丢失**与 **Isaac Lab v3.1 (2026.12 最新栈)**。

---

## 一、先看核心算力分工（极其关键，少踩两周坑！）

### 1.1 本机实测配置定位
- **CPU**：AMD Ryzen 9 7945HX
- **内存**：**16 GB RAM**（15.7 GB 可用）
- **显卡**：**NVIDIA GeForce RTX 4060 Laptop GPU（8 GB VRAM）**
- **硬盘**：1 TB NVMe GPT（`C:` 292 GB 已用 ~85 GB，`D:` 322.3 GB 空盘，`E:` **338.6 GB 空盘**）

> **关键提醒**：Isaac Sim 6.x 完整 GUI + 并行渲染的官方推荐内存为 **32–64 GB RAM + 16–32 GB VRAM**。你的笔记本在 Ubuntu 双系统下非常适合做**主力开发机、Git/资产生成、轻量单环境调试、真机 ROS 2 控制机，以及通过 WebRTC/Livestream 远程看 5090/L40 的 Isaac Sim 画面**，**不要**在 16 GB 内存 + 8 GB 4060 上硬扛千并发视觉 RL！

### 1.2 集群多卡精准分工表（按硬件架构特性拆解）

| GPU | 显存 / 架构 | 是否有 RT Cores | 在 M1.1 中的最佳定位 | 避坑提醒 |
|---|---|---|---|---|
| **RTX 5090** | 32 GB Blackwell (`sm_120`) | **有（极强）** | 交互式 Isaac Sim GUI 调试、高速 RGB-D/点云渲染、中等并发视觉 RL（256–1024 envs）、快速原型验证 | Linux 需驱动 **580.65+ / 595.58+** + CUDA 12.8+/13.0 + PyTorch 2.7+；源码编译务必设 `TORCH_CUDA_ARCH_LIST="12.0"` |
| **L40** | 48 GB Ada | **有（数据中心旗舰）** | **大规模并行视觉 RL、3D 点云/RGB-D 数据合成、Flow Matching 学生蒸馏、1,536 次视觉盲测评估** | Isaac Lab 视觉仿真官方首选数据中心卡，大显存扛多相机渲染最稳 |
| **H100 / A800** | 80 GB Hopper / Ampere | **无 RT Cores！** | **纯物理无头并行 RL（2,048–8,192 envs）、Week 1 扳手扫频与 1,500 次物理干预探针、Flow Matching 离线训练、共享 $F_\Theta$ 训练、4D HOI 视频处理** | **不要在 H100/A800 上开 RTX 光追相机渲染！** 跑纯物理用 `physics=ovphysx` 或 `physics=newton_mjwarp` 飞快 |
| **本机 RTX 4060 Laptop** | 8 GB Ada（16 GB RAM） | 有 | Ubuntu 24.04 开发/Git/网格凸分解/轻量化 `Newton` 后端调试/远程连接 5090&L40/后续真机 ROS 2 主控 | 装完 Ubuntu 务必配置 **24–32 GB swapfile** 防编译或轻量仿真 OOM |

---

## 二、本机安全安装 Windows + Ubuntu 24.04.x LTS 双系统（利用空闲 `E:` 338 GB）

### Step 1：Windows 端装前安全准备（5 分钟，防数据丢失）
1. **立即确认 `E:` 盘确实无重要文件**（当前实测 `E:` 338.6 GB，可用 338.5 GB，几乎全空）。`C:` 和 `D:` 全程不动！
2. **检查并临时暂停 BitLocker**（如有开启）：`设置 -> 隐私和安全性 -> 设备加密`，或管理员 PowerShell 运行 `manage-bde -status` 确认 `C:`/`D:`/`E:` 加密状态（若 `C:` 开启了 BitLocker，务必先将恢复密钥备份到微软账号或纸质记录！）。
3. **关闭 Windows 快速启动**：`控制面板 -> 电源选项 -> 选择电源按钮的功能 -> 更改当前不可用的设置 -> 取消勾选“启用快速启动”`（防止双系统下硬盘挂载损坏或网卡/蓝牙失灵）。
4. **释放 `E:` 为未分配空间**：
   - 右键“此电脑” -> 管理 -> 磁盘管理；
   - 右键 **`E:` 卷（338.6 GB）** -> **删除卷**，使其变为**黑色“未分配空间”**（千万不要删错 `C:` 或 EFI 分区！）。
5. **制作启动 U 盘**：
   - 下载 **Ubuntu 24.04.x LTS Desktop (amd64)** 官方 ISO（内核 6.8/6.11+ 原生支持你的 Ryzen 9 7945HX + Wi-Fi + ROS 2 Jazzy + Isaac Lab v3.1）；
   - 用 **Rufus** 写入 8 GB+ U 盘，分区类型选 **GPT**，目标系统选 **UEFI (非 CSM)**。

### Step 2：BIOS 与安装选项（AMD 7945HX + RTX 4060 笔记本避坑）
1. 重启进 BIOS：
   - **关闭 Secure Boot**（最省心，防止 NVIDIA 专有/开源内核驱动被拦截黑屏；若必须开启则安装时设好 MOK 密码）；
   - 确认 SATA/NVMe 模式为 **AHCI**（非 RAID/VMD）。
2. 从 U 盘启动进 Ubuntu 安装界面：
   - 若直接黑屏，在 GRUB 菜单按 `e`，在 `linux` 行末尾加 `nomodeset` 后按 `F10` 启动安装；
   - **安装类型**：选 **“与 Windows Boot Manager 共存（Install alongside Windows）”** 或手动选刚才腾出的 **338 GB 未分配空间**（手动分区最清晰：根目录 `/` 分配 338 GB `ext4`，引导安装位置选原有 EFI 分区即可，无需单独建 swap 分区，装完后建 swapfile 更灵活）；
   - 勾选“安装第三方图形与 Wi-Fi 驱动”。

### Step 3：Ubuntu 24.04 首次开机必做初始化（10 分钟）
进入 Ubuntu 后打开终端，先执行：

```bash
# 1. 更新系统与基础开发工具
sudo apt update && sudo apt upgrade -y
sudo apt install -y git git-lfs build-essential cmake curl wget tmux htop nvtop \
    openssh-server pkg-config libgl1 libegl1 libxrandr2 libxinerama1 libxcursor1 libxi6

# 2. 创建 32 GB swapfile（针对 16 GB 内存笔记本防 OOM 救命配置！）
sudo swapoff /swap.img 2>/dev/null || true
sudo fallocate -l 32G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab

# 3. 安装最新 NVIDIA 驱动（支持 RTX 4060 / 5090 与 CUDA 13 栈）
ubuntu-drivers devices
# 推荐安装 580+ 或 595+ open 内核模块版本，例如：
sudo apt install -y nvidia-driver-580-open
sudo reboot
```

重启后运行 `nvidia-smi` 确认驱动加载正常。

---

## 三、Ubuntu 本机 & 服务器一键部署 Isaac Lab v3.1（`uv` 现代栈）

Isaac Lab v3.1（2026 年底主流分支）官方推荐 **`uv` + Python 3.12**，不再需要手折腾 Conda 冲突！

### 3.1 直接运行仓库内自带的自动检测脚本
把本仓库同步到 Ubuntu（或 `L40 / 5090 / H100 / A800` 服务器）后，运行：

```bash
chmod +x scripts/bootstrap_ubuntu_env.sh
./scripts/bootstrap_ubuntu_env.sh
```

脚本会自动检测当前机器 GPU 型号（`4060 / 5090 / L40 / H100 / A800`）并给出对应运行参数。

### 3.2 手动分步命令（透明可控）

```bash
# 1. 安装 uv（官方包管理器）
curl -LsSf https://astral.sh/uv/install.sh | sh
source $HOME/.local/bin/env

# 2. 克隆 Isaac Lab v3.1.0（固定版本防止升级破坏接口！）
mkdir -p ~/workspace && cd ~/workspace
git clone --branch v3.1.0 --depth 1 https://github.com/isaac-sim/IsaacLab.git
cd IsaacLab

# 3. 轻量级物理烟雾测试（本机 4060 / H100 / A800 / L40 / 5090 全通用！）
uv run isaaclab train --rl_library rsl_rl --task Isaac-Cartpole --viz newton physics=newton_mjwarp --headless --max_iterations 5

# 4. 带 OV PhysX + RTX 渲染烟雾测试（仅在有 RT Cores 的 5090 / L40 / 4060 单环境上跑！）
uv run --extra ov isaaclab train --rl_library rsl_rl --task Isaac-Cartpole-Camera \
    --viz newton physics=ovphysx renderer=ovrtx presets=rgb --headless --num_envs 16 --max_iterations 5
```

### 3.3 在 RTX 5090 上编译自定义 CUDA 扩展（如 cuRobo / PyTorch3D / FlashAttn）防坑
```bash
export TORCH_CUDA_ARCH_LIST="12.0"
export MAX_JOBS=8
```

### 3.4 防止再次因硬盘故障丢数据（3 条铁律）
1. **代码与配置全部上 Git 私有库**（GitHub/Gitee/实验室 GitLab），每天下班前 `git push`。
2. **数据/模型权重双落盘**：训练结果留在集群大容量 RAID 存储，关键盲测清单、评估日志与论文图表脚本同步到仓库或云盘。
3. **本机 Windows 与 Ubuntu 共享文件**：若需跨系统访问资料，把资料放在 **`D:` 盘（NTFS）**，在 Ubuntu 下只读或正常挂载访问（前提是 Windows 已关闭快速启动！），代码库本身放在 Ubuntu `ext4` 分区（性能最好且权限不乱）。
