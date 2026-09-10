# 核心指标手算验证 001

协议 v0.3；指标公式 v0.2。
本报告只验证给定原文、切块和精确对应关系后的计算，不验证自然对齐算法或方法优劣。
未运行向量模型、检索或真实论文扩样，人工审阅人数仍为 0。

手算案例：20/20 通过，覆盖 14 类；真实 tokenizer 检查：13/13 通过。

下表期望值先保存在独立 fixture 中，程序逐项核对；精确分数同时保留在机器结果中。
未改重算量按原文位置并集计算，输入量按唯一新块计，二者不是同一种量。

| 案例 | 双侧编辑量 | 新输入量 | 未改原文重算量 | ER | RER_compute | UAF | 状态 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 正文和配置都不变 | 0 | 0 | 0 | 0 | 0 | NA | passed |
| 前部加一字，旧块全部失配 | 1 | 13 | 12 | 1/25 | 1 | 12 | passed |
| 前部加一字，但保留旧块 | 1 | 1 | 0 | 1/25 | 1/13 | 0 | passed |
| 块内替换一个字 | 2 | 4 | 3 | 1/12 | 1/3 | 3/2 | passed |
| 删除完整末块 | 4 | 0 | 0 | 1/5 | 0 | 0 | passed |
| 只删一个字，剩余整块仍需重算 | 1 | 3 | 3 | 1/7 | 1 | 3 | passed |
| 移动完整段落，旧块仍命中 | 0 | 0 | 0 | 0 | 0 | NA | passed |
| 只移动但重新切块 | 0 | 4 | 4 | 0 | 1 | NA | passed |
| 两个相同失配块，只计算一次 | 4 | 4 | 6 | 1/4 | 1/2 | 3/2 | passed |
| 复制已有块，新增内容也可命中缓存 | 4 | 0 | 0 | 1/3 | 0 | 0 | passed |
| 旧文为空 | 2 | 2 | 0 | 1 | 1 | 0 | passed |
| 新文为空 | 2 | 0 | 0 | 1 | NA | 0 | passed |
| 两版都为空 | 0 | 0 | 0 | NA | NA | NA | passed |
| 两处替换都要计入分母 | 4 | 8 | 6 | 1/4 | 1 | 3/2 | passed |
| 正文不变但模型配置改变 | 0 | 4 | 4 | 0 | 1 | NA | passed |
| 一个字只占半个 token | 1 | 1 | 1/2 | 1/4 | 1/2 | 1/2 | passed |
| 旧文缺少 token 坐标 | NA | 1 | 1/2 | NA | 1 | NA | passed |
| 只多一个空格，输入字节仍改变 | 0 | 2 | 2 | 0 | 1 | NA | passed |
| 特殊 token 只计模型输入 | 1 | 3 | 0 | 1/5 | 1 | 0 | passed |
| 计算比例允许大于一 | 2 | 3 | 0 | 1 | 3 | 0 | passed |

## 三个容易算错的例子

- `ABCD → ABD`：没有新增字，但新块不同；重算 3 个未改字，旧侧删除量为 1，UAF=3。
- `ABCD|ABCD → ABCZ|ABCZ`：只编码一次 ABCZ，输入 4；两处原文共覆盖 8，其中 6 未改。
- 只移动内容时，给定新布局也可能不能复用任何旧块；编辑量为 0，UAF 保留 NA，绝对重算量照报。

## 真实 tokenizer 的限制

固定 BGE-M3 tokenizer 检查包含特殊 token、中文、emoji、组合字符、连字、空白和空输入。
中文示例存在重叠 offsets，组合字符示例缺少部分非空白字符映射。当前实现显式返回 NA；
完整 payload 的输入 token 数和字符计数仍可计算。检查通过表示这些限制被正确识别，不表示已解决。
无重叠且非空白字符覆盖完整时，按字符区间占 token 的比例计量；未覆盖空白单独记录。

| 真实 tokenizer 检查 | 状态 |
| --- | --- |
| latin | passed |
| chinese_overlap | passed |
| emoji_codepoint | passed |
| whitespace | passed |
| combining_character_gap | passed |
| ligature | passed |
| empty_encoding | passed |
| real_latin_replace | passed |
| real_emoji_replace | passed |
| real_chinese_na | passed |
| real_combining_na | passed |
| real_whitespace_mass | passed |
| reject_special_token_overflow | passed |

## 每个手算案例的依据

### noop：正文和配置都不变

旧块：`ABCD | EFGH | IJKL`；新块：`ABCD | EFGH | IJKL`。

三个新版块都能在旧缓存中找到；没有编辑，UAF 不定义。

### prefix_shift：前部加一字，旧块全部失配

旧块：`ABCD | EFGH | IJKL`；新块：`XABC | DEFG | HIJK | L`。

只新增 X；四个新块均与旧块不同，13 字重算，其中 12 字未改。

### prefix_keep：前部加一字，但保留旧块

旧块：`ABCD | EFGH | IJKL`；新块：`X | ABCD | EFGH | IJKL`。

给定切块只让 X 成为新块；这个指标例子不代表某算法一定能产生该布局。

### replace：块内替换一个字

旧块：`ABCD | EFGH | IJKL`；新块：`ABCZ | EFGH | IJKL`。

删除 D 与新增 Z 各计 1；重算 ABCZ 的 4 字，其中 ABC 未改。

### delete_tail：删除完整末块

旧块：`ABCD | EFGH | IJKL`；新块：`ABCD | EFGH`。

删除 IJKL，旧侧编辑量 4；两个新块均命中，向量输入为 0，索引删除不在本轮实现范围。

### deletion_seam：只删一个字，剩余整块仍需重算

旧块：`ABCD`；新块：`ABD`。

没有新增字，但 ABD 不等于缓存中的 ABCD；旧侧删除量 1，三个未改字均重算。

### move_reuse：移动完整段落，旧块仍命中

旧块：`AAAA | BBBB`；新块：`BBBB | AAAA`。

把 AAAA 移到末尾；两个完整块仍命中。移动单列，不冒充新增/删除。

### move_recut：只移动但重新切块

旧块：`AB | CD`；新块：`CDA | B`。

全部字都来自旧文，但 CDA 和 B 都不是完整旧块；重算 4，纯移动 UAF 仍为 NA。

### duplicate_miss：两个相同失配块，只计算一次

旧块：`ABCD | ABCD`；新块：`ABCZ | ABCZ`。

ABCZ 只编码一次共 4 字；两个出现位置覆盖 8 字，其中两处 ABC 共 6 字未改。UAF 是原文覆盖口径，不是账单倍数。

### duplicate_hit：复制已有块，新增内容也可命中缓存

旧块：`AAAA`；新块：`AAAA | AAAA`。

只对齐第一次出现，复制出的后 4 字属于新增；两个新块均可使用旧 AAAA 向量。

### empty_old：旧文为空

旧块：``；新块：`AB`。

新增 2 字，全部是新内容；空文本不创建空块。

### empty_new：新文为空

旧块：`AB`；新块：``。

删除 2 字，无新块；重算绝对值是 0，但两个以新文长度为分母的比例为 NA。

### empty_both：两版都为空

旧块：``；新块：``。

所有绝对量是 0；不存在的分母不补 epsilon，也不填比例 0。

### multiple_edits：两处替换都要计入分母

旧块：`ABCD | EFGH`；新块：`AXCD | EFGY`。

B→X、H→Y，双侧共改 4 字；两块重算，未改字共 6，不只取其中一处修改当分母。

### config_only：正文不变但模型配置改变

旧块：`AB | CD`；新块：`AB | CD`。

旧文本相同也不能复用另一模型配置的向量；属于配置对照，不是自然修订。

### partial_token：一个字只占半个 token

旧块：`AB | CD`；新块：`AB | ZD`。

此计量器每两个字符一个 token；C 和 Z 各占半 token。ZD 输入 1 token，其中 D 占半 token。

### missing_offsets：旧文缺少 token 坐标

旧块：`AB`；新块：`AC`。

缺旧侧坐标就无法计算双侧 token 编辑量；字符编辑量和可独立计算的新侧工作量仍保留。

### format_only：只多一个空格，输入字节仍改变

旧块：`A B`；新块：`A  B`。

此计量器不把空格算 token；字符新增 1，token 编辑量 0，但 A  B 与 A B 不同，仍重算。

### special_tokens：特殊 token 只计模型输入

旧块：`AB`；新块：`X | AB`。

新块 X 是 1 个内容 token 加 2 个特殊 token；原文只新增 1，原文覆盖分母不含特殊 token。

### compute_above_one：计算比例允许大于一

旧块：`A`；新块：`Z`。

新块输入为 Z 加两个特殊 token 共 3，原文只有 1 token；RER_compute=3 不截成 1。

## 完成与未完成

已验证 source-only、无重叠分区、同文档上一版本缓存条件下的核心计算，以及显式失败/NA 处理。
本轮没有验证自动对齐准确性、两人自然版本审计、真实语料上的全流程指标或检索质量。
URBC、传播半径、索引写入、历史缓存、派生内容和质量指标仍未在此实现。
不能把本报告视为 R1 全部通过或 G2 人工审计通过。

复现：`uv run --locked python scripts/metric_contract_validation.py --output runs/core_metrics_local_001`。
输出目录必须不存在；默认读取固定 fixture 和本地 hash 锁定的 tokenizer，不下载语料或调用模型。
缺 tokenizer、期望值不符或其他失败均保留 manifest，使用新目录重跑。
