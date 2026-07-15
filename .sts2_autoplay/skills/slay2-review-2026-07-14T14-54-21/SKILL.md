---
name: slay2-review-2026-07-14T14-54-21
description: Post-run lessons extracted from the latest run.
disable-model-invocation: true
---

# slay2-review-2026-07-14T14-54-21

## Instructions
{
  "review": {
    "summary": "铁甲战士在第一章第15层游戏结束，生命值0。自动玩家在可选卡牌时选择了愤怒两次（可能误操作），随后在满屋芝士事件中继续。在遭遇三个墨宝（具有滑溜buff）的战斗中，自动玩家连续两回合未打出任何可用的卡牌（包括0费的愤怒），导致受到大量伤害并死亡。",
    "lessons": [
      {
        "title": "在可支付时优先打出卡牌",
        "status": "validated",
        "detail": "第一回合手牌中有0费的愤怒和1费打击等可用卡牌，但自动玩家选择结束回合，导致未造成伤害且未获得格挡。应至少打出0费或1费攻击牌以削减敌人血量或触发遗物效果。"
      },
      {
        "title": "正确应对多选卡牌事件",
        "status": "candidate",
        "detail": "在选择2张普通牌加入牌组时，自动玩家多次选中同一张牌（愤怒），疑似未正确实现多选逻辑。应确保选择两张不同的卡牌以最大化牌组多样性。"
      },
      {
        "title": "应对滑溜（Slippery）buff的策略",
        "status": "situational",
        "detail": "墨宝具有滑溜buff，下次受伤只损失1点生命。在低费时，应尽量用单次高伤害攻击消耗掉buff，再用多次攻击或AOE造成实际伤害。自动玩家未利用此机制。"
      },
      {
        "title": "能量管理需结合手牌规划",
        "status": "validated",
        "detail": "第二回合手牌有8张，包含多种卡牌，能量为3。自动玩家再次结束回合未使用任何卡牌，浪费能量。需根据手牌费用和敌人意图合理规划每回合行动。"
      },
      {
        "title": "回退机制缺失导致LLM不可用时决策瘫痪",
        "status": "validated",
        "detail": "自动玩家多次因LLM不可用而选择无操作结束回合。应设计备用策略（如简单规则或随机出牌）以避免完全不动。"
      }
    ]
  },
  "updated_at": "2026-07-14T14:54:21.641417+00:00",
  "lessons": [],
  "metadata": {
    "state_type": "game_over"
  }
}
