#!/usr/bin/env python3
"""
Multimodal Flock Demo — 多模态鹤群系统演示

展示群居和散落迁徙的鹤群衍生多模态agents
"""

import numpy as np
import sys
import os
from pathlib import Path

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from papercrane.intelligence import (
    MultimodalAgent, ModalData, ModalityType,
    FlockManager, FormationType,
    MigrationController, MigrationState,
    GroupMemory,
)


def demo():
    print("\n" + "="*70)
    print(" 🦩 多模态鹤群系统演示")
    print("="*70)
    
    # 创建鹤群
    print("\n 1. 创建鹤群")
    flock = FlockManager(dim=128, num_agents=20)
    print(f"    创建了 {flock.num_agents} 只纸鹤")
    print(f"    当前领导者: {flock.leader.agent_id}")
    
    # 设置V字形编队
    print("\n 2. 编队演示")
    formations = [
        ("V字形", FormationType.V_FORMATION),
        ("梯队", FormationType.ECHELON),
        ("纵队", FormationType.COLUMN),
        ("楔形", FormationType.WEDGE),
        ("散落", FormationType.SCATTERED),
    ]
    
    for name, formation in formations:
        flock.set_formation(formation)
        print(f"    {name}编队: {flock.formation.name}")
    
    # 创建迁徙控制器
    print("\n 3. 迁徙演示")
    controller = MigrationController(flock)
    
    # 设置目的地
    destination = np.random.randn(128)
    controller.set_destination(destination)
    print("    设置迁徙目的地...")
    
    # 模拟迁徙过程
    for step in range(30):
        controller.update()
        
        if step == 5:
            print("    正在聚合...")
        elif step == 10:
            print("    开始迁徙...")
        elif step == 20:
            print("    接近目的地...")
        elif step == 28:
            print("    到达目的地!")
    
    # 领导者轮换演示
    print("\n 4. 领导者轮换演示")
    for i in range(3):
        old_leader = flock.leader.agent_id
        flock.rotate_leader()
        new_leader = flock.leader.agent_id
        print(f"    轮换 #{i+1}: {old_leader} -> {new_leader}")
    
    # 多模态智能体演示
    print("\n 5. 多模态智能体演示")
    agent = MultimodalAgent("multi_agent_001", dim=128)
    
    # 文本编码
    text_data = ModalData(text="鹤群迁徙到温暖的南方")
    text_emb = agent.encode(text_data)
    print(f"    文本编码: norm={np.linalg.norm(text_emb):.4f}")
    
    # 图像编码
    img_data = ModalData(image=np.random.randn(224, 224, 3))
    img_emb = agent.encode(img_data)
    print(f"    图像编码: norm={np.linalg.norm(img_emb):.4f}")
    
    # 音频编码
    audio_data = ModalData(audio=np.random.randn(16000))
    audio_emb = agent.encode(audio_data)
    print(f"    音频编码: norm={np.linalg.norm(audio_emb):.4f}")
    
    # 群体记忆演示
    print("\n 6. 群体记忆演示")
    group_memory = GroupMemory(dim=128)
    
    # 存储迁徙路径
    group_memory.store("migration_path_2024", destination)
    print("    存储迁徙路径")
    
    # 存储编队信息
    formation_info = np.array([1.0, 0.0, 0.0, 0.0, 0.0])  # V字形
    group_memory.store("formation_v_shape", formation_info)
    print("    存储编队信息")
    
    # 检索
    retrieved = group_memory.retrieve("migration_path_2024")
    print(f"    检索迁徙路径: norm={np.linalg.norm(retrieved):.4f}")
    
    # 群体状态汇总
    print("\n" + "="*70)
    print(" 📊 群体状态汇总")
    print("="*70)
    
    flock_state = flock.get_flock_state()
    migration_state = controller.get_migration_state()
    memory_state = group_memory.get_memory_state()
    
    print(f" 智能体数量: {flock_state['num_agents']}")
    print(f" 当前编队: {flock_state['formation']}")
    print(f" 当前领导者: {flock_state['leader']}")
    print(f" 迁徙状态: {migration_state['state']}")
    print(f" 群体密度: {migration_state['density']:.2f}")
    print(f" 记忆条目: {memory_state['num_entries']}")
    print(f" 平均信息素: {memory_state['avg_pheromone']:.4f}")
    
    print("\n" + "="*70)
    print(" ✅ 演示完成!")
    print("="*70)
    print("\n 系统特性:")
    print("  • 支持文本、图像、音频多模态")
    print("  • 多种编队策略 (V字形、梯队、纵队、楔形、散落)")
    print("  • 自动领导者轮换机制")
    print("  • 散落和聚合行为控制")
    print("  • 群体记忆共享系统")
    print("  • 信息素通信机制")


if __name__ == '__main__':
    demo()