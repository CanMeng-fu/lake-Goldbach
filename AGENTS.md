# lake-Goldbach Agent Governance / Agent 协作规范

Version 1.0 · 2026-12-08

本仓库是**公开研究进度地图**，不是任务市场、任务派发器或跨成员协作平台。每位研究者独立工作；大家只通过 progress/README.md 查看已经公开核实的成果。

This repository is a public map of verified outcomes, not a task queue. Researchers work independently. The progress index is the only shared status surface.

## 1. 启动前必读

每个 Agent 会话开始时，按顺序读取：

1. 本文件 AGENTS.md；
2. 根目录 README.md；
3. progress/README.md；
4. 与当前问题直接相关的既有进展条目及其固定来源。

若本文件与历史聊天记录、旧提示词或其他仓库中的说明冲突，以本仓库当前文件和用户最新指令为准。

## 2. 仓库定位与目录契约

保留原仓库的存储结构，不创建第二套公开进度树：

- progress/：公开、可核验的最终进展条目；
- progress/README.md：唯一公开总地图，中英文索引都要更新；
- templates/progress.md：进展条目模板；
- README.md、CONTRIBUTING.md：仓库入口与贡献说明；
- agent-workflow/：本次新增的、可移植的本地 Agent 协作工具与说明；
- .agent-local/：每位研究者自己的本地运行状态，必须保持私有且不提交。

不要把服务器上的目录树、个人研究目录、SQLite 数据库、任务快照或原始证明源码复制到公开仓库。agent-workflow/ 是对本地协作机制的通用改造，不是服务器原目录的镜像。

## 3. 公开内容的硬边界

公开仓库只收录以下两类内容：

### A. 已正式计分且不会被重复认领的命题

必须同时满足：

1. 官方权威状态为 ACCEPTED；
2. 官方状态明确记录了正数积分，不能用题目标称分值、上传成功或本地 DONE 代替；
3. 当前官方公共目录明确标记该命题已解决（例如 proved=true），或者官方主仓库已经公开了与该冻结命题对应的固定版本证明；
4. 记录完整命题 ID、真实积分状态、官方来源和不可变的公开 commit SHA。

如果公共目录明确标记 proved=false，即使本地有 ACCEPTED 记录或相似源码已经进入某个仓库，也不得把它写成“已解决、不可认领”。先保持不公开，直到官方状态能够明确排除重复认领风险。

### B. 已公开发布的论文或预印本

必须有稳定、任何读者都能访问的公开链接。准确区分：

- preprint / 预印本；
- 已投稿；
- 已接收；
- 已正式发表。

不得把预印本写成同行评审期刊论文，也不得把投稿写成发表。

### 明确禁止公开

- ACTIVE、PAUSED、未验收或未计分的研究；
- 只有本地编译通过、数学推导完成或本地任务标记 DONE 的内容；
- 私有 Lean 文件、证明草稿、未发表的数学路线、检查点、日志、实验数据包；
- 个人服务器路径、账号、邮箱、令牌、凭据、模型会话标识；
- 其他成员的内部研究过程。

官方公开源已经包含的证明，只需链接到固定 commit；不要从个人工作区再次复制证明源码。

## 4. 不跨成员协调

- 不创建 GitHub Issues 来派题、认领、讨论研究进度或协调 Agent。
- 不维护跨成员共享任务数据库、公共租约或公共工作队列。
- 不要求成员互相同步内部工作、检查点或未完成证明。
- 每个人只使用自己的本地协作数据库；同一成员的多个 Agent 可以共享该成员本机的同一工作区。
- progress/README.md 只显示已公开核实的最终结果，不显示谁正在研究什么。

本地 SQLite 只能协调共享同一文件系统的本地 Agent，不能锁定其他成员电脑上的任务，也不能替代官方命题状态。

## 5. 本地并行研究与断点恢复

本地工具使用 Python 3 标准库，无需网络、账号或额外依赖。所有私有状态写入仓库根目录下的 .agent-local/，该目录已加入 .gitignore。

先检查本地任务板：

~~~bash
python3 agent-workflow/tools/parallel.py board
~~~

认领一个明确且不与本地其他 Agent 重叠的研究范围：

~~~bash
python3 agent-workflow/tools/parallel.py claim \
  --agent session-A \
  --scope goldbach/r20-affine-m19 \
  --question "精确写出要研究的命题" \
  --goal "写出要证明或证伪的完整目标及验收条件" \
  --prior "列出已检查的公开进展、文献和已有结果"
~~~

认领成功后，工具返回任务 ID、会话令牌和独立工作区。只在该工作区中编辑研究文件。令牌只保存在本地会话环境，不写入 Markdown、Git 或公开记录。

每完成一个实质性步骤，立即保存检查点：

~~~bash
python3 agent-workflow/tools/parallel.py checkpoint "$TASK" \
  --token "$TOKEN" \
  --step "本次完成的步骤" \
  --finding "具体推导、证据、成立条件或失败原因" \
  --next "下一步可执行工作" \
  --level MATHEMATICAL_ONLY \
  --file proof.lean --file notes.md
~~~

验证等级：

| 等级 | 含义 |
| --- | --- |
| UNVERIFIED | 猜想、草稿、数值现象或未完成推导 |
| MATHEMATICAL_ONLY | 有自洽纸面证明，尚未完成形式化核验 |
| LOCAL_COMPILE | 指定源码和锁定依赖已实际编译及检查 |
| OFFICIAL_ACCEPTED | 有官方权威 ACCEPTED 证据 |
| PUBLISHED | 已有固定公开来源 |

工具只保存 Agent 声明的等级，不替代数学、Lean 或官方核验。DONE 仅表示本地子任务归档，绝不等于获得积分或解决官方命题。

暂停前先保存检查点：

~~~bash
python3 agent-workflow/tools/parallel.py pause "$TASK" \
  --token "$TOKEN" --reason "暂停原因与恢复条件"
~~~

接续暂停或过期任务：

~~~bash
python3 agent-workflow/tools/parallel.py show "$TASK"
python3 agent-workflow/tools/parallel.py history "$TASK"
python3 agent-workflow/tools/parallel.py resume "$TASK" --agent session-B
~~~

恢复会创建新代次和新令牌，旧令牌失效。只有确认旧会话已经停止时，才可使用 --confirmed-stopped。

本地子任务结束：

~~~bash
python3 agent-workflow/tools/parallel.py finish "$TASK" --token "$TOKEN"
~~~

finish 只把检查点归档到本地私有 .agent-local/results/，不会自动发布到 progress/。

更多细节见 agent-workflow/README.md。

## 6. 将最终成果写入公开总地图

只有满足第 3 节公开门槛后，才执行以下步骤：

1. 复制 templates/progress.md 到 progress/<descriptive-slug>.md；
2. 写明完整命题、已核实结论、真实积分状态和固定来源；
3. 在 progress/README.md 的英文表格和中文表格中各增加一行；
4. 只链接官方主仓库的固定 commit、正式论文或公开预印本；
5. 再次检查没有混入未完成工作、私有文件、个人路径或凭据。

对已解决命题，明确写明该冻结命题已经解决；后续工作必须是独立的新命题或明确扩展，不能把原题重新描述成待认领任务。

## 7. 提交约定

所有提交遵循 Conventional Commits。文档和进度地图使用 docs:，例如：

~~~text
docs: add verified Goldbach progress and local agent workflow
~~~

提交只包含公开规范、可移植工具和符合第 3 节条件的进展条目。禁止提交 .agent-local/、临时工作区、检查点数据库或未发表源码。

---

# English quick summary

- Read this file, the root README, and the public progress index before working.
- Keep the existing public layout: final entries live in progress/; the bilingual map lives in progress/README.md.
- Keep research private until an official positive score and non-claimable public status are verified, or a public preprint exists.
- Each member works independently. No Issues, shared claims, or cross-member task database.
- Use agent-workflow/tools/parallel.py for local-only atomic claims, checkpoints, pause/resume, and private handoff.
- Never commit .agent-local/.
- Use Conventional Commits; use docs: for this repository's progress and governance updates.
