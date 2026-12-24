#!/usr/bin/env bash
# M1.1 Ubuntu 24.04 + Isaac Lab v3.1 Auto-Profile Bootstrap Script
# Supports: Local RTX 4060 Laptop (16GB RAM) | RTX 5090 (Blackwell sm_120) | L40 | H100 | A800

set -euo pipefail

echo "=== [M1.1] Detecting GPU & Hardware Profile ==="
GPU_NAME=$(nvidia-smi --query-gpu=name --format=csv,noheader | head -n 1 || echo "UNKNOWN")
GPU_MEM=$(nvidia-smi --query-gpu=memory.total --format=csv,noheader | head -n 1 || echo "0 MiB")
DRIVER_VER=$(nvidia-smi --query-gpu=driver_version --format=csv,noheader | head -n 1 || echo "UNKNOWN")
RAM_GB=$(awk '/MemTotal/ {printf "%.0f", $2/1024/1024}' /proc/meminfo)

echo "GPU:    ${GPU_NAME} (${GPU_MEM})"
echo "Driver: ${DRIVER_VER}"
echo "RAM:    ${RAM_GB} GB"

if [[ "${GPU_NAME}" == *"5090"* ]]; then
    PROFILE="RTX_5090_BLACKWELL"
    export TORCH_CUDA_ARCH_LIST="12.0"
    echo "[PROFILE] RTX 5090 detected -> RT Cores ON. Ensure Driver >= 580.65 / 595.58 & PyTorch >= 2.7 (sm_120)."
elif [[ "${GPU_NAME}" == *"L40"* ]]; then
    PROFILE="L40_VISUAL_FLAGSHIP"
    echo "[PROFILE] L40 detected -> RT Cores ON (48 GB). Ideal for parallel RGB-D rendering, Flow Matching distillation & 1,536-rollout visual blind eval."
elif [[ "${GPU_NAME}" == *"H100"* || "${GPU_NAME}" == *"A800"* || "${GPU_NAME}" == *"A100"* ]]; then
    PROFILE="HEADLESS_PHYSICS_MONSTER"
    echo "[PROFILE] ${GPU_NAME} detected -> NO RT Cores! Use ONLY headless pure-physics RL (2048-8192 envs), intervention probes & offline Flow Matching training."
else
    PROFILE="LOCAL_DEV_LAPTOP"
    echo "[PROFILE] Local dev GPU (${GPU_NAME}, ${RAM_GB} GB RAM) -> Keep local sims lightweight (1-16 envs / Newton); offload heavy RL/rendering to L40/5090/H100."
    if (( RAM_GB < 24 )); then
        echo "[WARN] System RAM < 24 GB! Make sure you have created a 32 GB swapfile (see docs/SETUP_DUALBOOT_AND_CLUSTER.md)."
    fi
fi

echo ""
echo "=== [M1.1] Installing uv (if missing) ==="
if ! command -v uv >/dev/null 2>&1; then
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.local/bin:$PATH"
fi
uv --version

echo ""
echo "=== [M1.1] Installing local M1.1 Python package dependencies (Python 3.12) ==="
uv sync --python 3.12

echo ""
echo "=== [M1.1] Cloning Isaac Lab v3.1.0 (if not present at ~/workspace/IsaacLab) ==="
ISAACLAB_DIR="${ISAACLAB_DIR:-$HOME/workspace/IsaacLab}"
if [[ ! -d "${ISAACLAB_DIR}" ]]; then
    mkdir -p "$(dirname "${ISAACLAB_DIR}")"
    git clone --branch v3.1.0 --depth 1 https://github.com/isaac-sim/IsaacLab.git "${ISAACLAB_DIR}"
else
    echo "[OK] Found existing IsaacLab at ${ISAACLAB_DIR}"
fi

echo ""
echo "=== [M1.1] Running Quick CPU Self-Tests (Cup Asset Generator + Scheme gamma Analytical Window) ==="
uv run python scripts/generate_cup_assets.py
uv run python scripts/analytical_gamma_precheck.py

echo ""
echo "=== [M1.1] Next Smoke Test Command for Profile=${PROFILE} ==="
if [[ "${PROFILE}" == "HEADLESS_PHYSICS_MONSTER" ]]; then
    echo "cd ${ISAACLAB_DIR} && uv run isaaclab train --rl_library rsl_rl --task Isaac-Cartpole --viz newton physics=newton_mjwarp --headless --num_envs 4096 --max_iterations 10"
else
    echo "cd ${ISAACLAB_DIR} && uv run --extra ov isaaclab train --rl_library rsl_rl --task Isaac-Cartpole-Camera --viz newton physics=ovphysx renderer=ovrtx presets=rgb --headless --num_envs 16 --max_iterations 5"
fi
