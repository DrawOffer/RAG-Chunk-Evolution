# 阶段 0/1 来源二次裁决（001）

状态：`pass`。二次裁决覆盖全部 91 个首轮非 accept 项。

## 判定变化

- 首轮：{'accept': 57, 'exclude': 81, 'revise': 8, 'uncertain': 2}
- 二次裁决后：{'accept': 70, 'exclude': 69, 'revise': 7, 'uncertain': 2}
- 改判：15 项

## 修复动作

- `exclude_pair`：69
- `inspect_source_history`：4
- `none`：70
- `reextract_same_snapshots`：5

该结果仍是 AI 复核，不冒充人工金标准；uncertain 项必须保留待人工或来源历史核查。
