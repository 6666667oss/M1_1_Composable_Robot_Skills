# M1.1 科研总方案重建与执行蓝图（工作区备份版）

> 备份自 Antigravity 科研重建会话（2026-12-23），与 Artifact 完整一致，建议纳入 Git 仓库与云端异地备份以防硬盘再次故障。

## 一、核心科学命题与 2026 底护城河
- **方向代号**：M1.1 — *Composable Robot Skills from Human Videos: Contact-Aware Handoff Prediction for Robot-Use Agents Across Embodiments*
- **科学问句**：*Can Independently Learned Robot Skills Predict Their Compatibility?*
- **唯一主命题**：从人类第一视角视频在 Isaac Lab 并行仿真中独立学习每个闭环神经技能包（3D 视觉 Flow Matching 策略 $\pi_j$ + 多模态效果分布 $E_j$ + 需求签名 $d_j$ + 轻量策略残差 $\Delta_j$ + 三级支持域门控 $g_j$），在零配对联合训练前提下，首次执行前零样本预测未见技能组合（含同名后继策略版本强制替换导致的双向排序反转）的物理交接兼容性；作为物理诊断编译器与支持域悲观路由赋能冻结高层动态 RUA（Claude Opus 5.6 / GPT-6.3 Astra），在单臂、双臂、多指灵巧手上实现低成本、无退化热插拔扩库。

## 二、核心数学公式速查
- **统一物体中心接口**：$z = (z_{\mathrm{pose}}, z_{\mathrm{surface}} + \Omega^r(u,\tau), z_{\mathrm{resource}}, z_{\mathrm{dyn}})$，$\xi = (z, h, \mathcal{G}, g)$
- **分解式跨构型启动能力**：$\mathrm{logit}\,\hat{I}_j(\xi) = F_\Theta(\xi, d_j(\xi)) + \Delta_j(\phi_j(\xi))$，其中 $d_j = \{C_j, V_j, R_j, W_j, K_j\}$
- **两步成功率与 OOD 质量保留区间**：
  - $\hat{P}_{i\to j}(\xi_0) = \hat{I}_i(\xi_0) \int \hat{I}_j(\xi)\,\hat{E}_i(d\xi\mid\xi_0)$
  - $\underline{C}_{ij} = \int_{G_j} L_j(\xi) E_i(d\xi)$，$\overline{C}_{ij} = \int_{G_j} U_j(\xi) E_i(d\xi) + E_i(\Xi\setminus G_j)$
- **三域隔离**：Source（训共享 $F_\Theta$）→ Onboarding（每新技能 ~1,500 次独立干预探针拟合 $d_j, E_j, \Delta_j, g_j$）→ Blind Composition（严禁用于训练/调参/校准）。

## 三、带把量杯族 2×2 双重反转设计
- **统一前驱**：A = `grasp_handle`（夹持轴 $e_x$，杯身空闲）；B = `grasp_body`（夹持轴 $e_y$，把手空闲）。均无焊接悬持至相同 6D 交接位姿。
- **单臂旗舰（方案 γ-XY，已通过解析物理窗口预检）**：`deliver_and_tip(cup, bowl)` 同杯、同重、同直立 L 型几何路径（先 $+X$ 再 $+Y$ 再保守倾转）；C（快 $+X$+慢 $+Y$）下 A 胜，D（慢 $+X$+快 $+Y$）下 B 胜；在真实摩擦 0.52–0.68 下产生 >200% 裕量双向反转，直接击穿静态 SDF+IK 基线 B5。
- **单臂止损保底（方案 α，Week 1 同步搭建）**：`store_cup(cup, storage_station)` 同一收纳站共存杯槽与杯钩；C 入杯槽（A 胜），D 挂杯钩（B 胜）。
- **双臂主线（MVV 完整视觉神经闭环）**：左臂执行同套 A/B 持握，右臂同名 `receive_and_tip`：$C_H$ 接把手（B 胜）、$D_B$ 接杯身（A 胜）；叠加固定几何的释放延迟 $\Delta t$ 非几何反事实对照。
- **多指灵巧手（Phase 2）**：A 占食指稳握 vs B 释食指支撑；C 需食指精细操作 vs D 需高扳手稳态握持；测 $R_{\mathrm{retain}}$ 与冻结 $F_\Theta$ 留一迁移曲线。

## 四、28 天 MVV-Sim（2026.12.22 – 2027.01.18）关键里程碑
- **Week 1（12.22–12.28）**：量杯凸分解碰撞体与 ContactSensor 核验；A/B 方向性扳手极限实测；12.26 敲定 γ vs α 单臂主线；双臂反转与释放延迟跑通；冻结接口 v1 与 8 未见杯盲测划分。
- **Week 2（12.29–01.04）**：8–12 条短视频提取交互先验；独立训双臂 RL 教师；独立重置生成器 + 轻量 $F_\Theta$ + 首批 1,500 探针；完成 B2、B5。
- **Week 3（01.05–01.11）**：3D 视觉 Flow Matching 蒸馏 + **行为多样性留存检查**；基于冻结学生重采 1,500 探针拟合 $d_j, E_j, \Delta_j, g_j$；完成 **Oracle vs Observable 检查**、B1、B7 与 $B5^+$ 诊断。
- **Week 4（01.12–01.18）**：01.12 封存盲测清单；01.13 封存预测；01.14–01.15 执行 1,536 次盲测 + 350 次反事实；01.18 按预注册 Green Go / Pivot / Kill 门槛裁决。

## 五、01.19 – 06.22 高校实验室真机与完稿排期
- **硬件拓扑**：1 套双臂工作站（左平行夹爪 + 右快换平行夹爪/多指灵巧手）+ 第二侧视 RGB-D +（P1）单腕力矩传感器 + 指尖基础接触传感。
- **感知栈**：接触模式切换软锁存（`FREE/RIGID/DUAL/ROLLING/SLIPPING/UNKNOWN`）+ 双臂六态承重确认协议 + 灵巧手指尖 SDF 接触融合。
- **排期**：01.19–02.07 单臂真机 → 02.08–02.28 双臂真机 → 03.01–03.21 灵巧手与 $R_{\mathrm{retain}}$ → 03.22–04.11 共享 $F_\Theta$ 跨构型与视频消融 → 04.12–04.30 物理诊断编译器与双基座 RUA（R0–R3） → 05.01–05.20 6→36 扩库与长链 → 05.21–06.07 强基线与数据冻结 → 06.08–06.22 完稿投稿。

## 六、2027H2 SMPL-X / 4D HOI 冻结接口字段
1. Observation Record（时间戳/内外参/米制尺度/可见掩码）
2. Human State（预留 SMPL-X/MANO 字段）
3. Object State（规范网格/尺寸/预留 `articulation_graph`）
4. Surface Correspondence（`(mesh_id, triangle_id, barycentric_coordinates)`）
5. Interaction & Contact-Mode Record（真实物理时间、接触模式、锁存协方差、需求扳手曲线、诊断日志）
6. Multi-Hypothesis & Provenance（分离视觉观测、生成补全与机器人执行反馈）
