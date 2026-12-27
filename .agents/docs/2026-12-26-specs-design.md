---
subject: docs
status: active
---

# 规范文档：`docs/specs/`、`BOOST-M-SPEC-NNN` 编号与 `check_docs.py` 第 9 项

> 日期：2026-12-26 · 分支 `docs/specs`
>
> 参考：[mcpp-community/mcpp](https://github.com/mcpp-community/mcpp) 的 `docs/specs/`；
> [2026-11-08 设计记录的管理](2026-11-08-design-records-management-design.md) §6

## 0. 结论

1. 新建 `docs/specs/`，存放**规范**：文件格式、生成链契约、命名与归属规则。它与
   `docs/*.md`（使用与架构）、`.agents/docs/`（决定史）构成三层文档。
2. 约定沿用 mcpp 的 `docs/specs/`：开头元数据表、RFC 2119 用语、实现状态三档、
   `草案 → 评审中 → 已接受` 的状态流转，以及结尾的变更记录。
3. 在 mcpp 约定之上增加两点：每条规则有**稳定编号**（`M1`…），并标注**执行方**（哪个工具或
   CI 作业负责拒绝违反该规则的改动）。
4. 编号前缀为 `BOOST-M-SPEC-NNN`。仓库里已经在引用 mcpp 的 `SPEC-004`，如果也用 `SPEC-`
   前缀，两者会混淆。
5. 规范只写中文。用户文档保持中英双份，并链接到规范。
6. `tools/doc-tools/` 增加 `specs.py`，并扩展 `check_docs.py`（第 9 项）和 `gen_index.py`
   （同时生成 `docs/specs/README.md` 的索引区）。
7. 第一篇规范是 BOOST-M-SPEC-001（根清单的装配），对应同日的
   [根清单生成记录](2026-12-26-manifest-generation-design.md)。

## 1. 背景

整理之前，规则分散在下面这些地方：

| 规则 | 位置 |
|---|---|
| `##@include` 语法、文件归属、校验 | `gen_features.py` 的 docstring 与代码 |
| `export_policy.toml` 的 schema | 该文件的文件头注释 |
| feature 命名 | `gen_features.py` 的 `feature_name`、README 中的一段 |
| 门面 ⇔ 生成导出 | 架构文档 §3 的描述性文字 |
| `coverage.toml` 格式 | 文件头注释，指向一篇冻结的设计记录 |

这些位置都有问题：设计记录落地后冻结，不能当作现行规则的出处；架构文档是概览，不适合承载
逐条规则；而文件头注释没有版本和变更记录。2026-11-08 的记录在 §6 已经把「新建
`docs/specs/`」列为后续工作。

## 2. 取舍

### 2.1 规范可以修改，记录不可以

规范描述的是现行契约，必须能随实现一起修改。用「升版本 + 变更记录」保留修改历史，修改的
理由写进新的设计记录。

### 2.2 规范与 `check_docs.py` 第 8 项

第 8 项禁止用户文档引用 `.agents/`，原因是用户文档不应把读者送去一份不保证稳定的记录。规范放在
`docs/` 下，也受这一项约束，但它需要写明自己的出处。折中办法是：只有规范的元数据行
「相关设计记录」可以出现 `.agents/` 路径，并且第 9 项会检查这些路径确实存在；正文和
`docs/specs/README.md` 仍然禁止出现。归档或改名记录时，`move_record.py` 本来就会整体替换
被跟踪文件中的仓库相对路径，因此这一行会随之更新。

### 2.3 索引只生成一个区域

`.agents/docs/README.md` 整篇由脚本生成，约定写在 `gen_index.py` 的字符串常量里。
`docs/specs/README.md` 的约定篇幅较长，并且需要人工维护，所以只把标记之间的索引表交给脚本
生成，其余部分手写。

### 2.4 检查什么，不检查什么

第 9 项检查：文件放置与命名；一级标题；元数据表的必需项、未知项与格式；编号唯一且与标题
一致；`已废弃` 指向存在的规范；相关设计记录存在；变更记录是最后一节，且最新一行与版本、
日期一致；规则编号在一篇内唯一（fenced code 中的不算）；索引区最新。

不检查：规范与实现是否一致；修改行为的 PR 是否同时修改了规范。两者都需要评审判断。规则末尾
标注的执行方，就是为了让评审能够核对这一点。

## 3. 验证

- `python3 -m unittest discover -s tools/doc-tools/tests`：24 项通过，其中新增 11 项覆盖规范的
  检查与索引。
- `python3 tools/doc-tools/check_docs.py`：通过。
