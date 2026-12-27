---
subject: generator
status: landed
---

# 根清单改为由 `mcpp/` 模板完整生成：`##@include`、手写后端片段与 CI 漂移检查

> 日期：2026-12-26 · 分支 `refactor/manifest-generation` · PR #27
>
> 规则的现行表述见 [BOOST-M-SPEC-001](../../docs/specs/manifest-assembly.md)。本记录只记载
> 这次改动的来由与取舍。

## 0. 结论

1. 根 `mcpp.toml` 不再是「手写文件 + 生成器在标记之间拼接」，而是由
   `tools/gen_features.py` 从 `mcpp/mcpp.toml.in` 展开 `##@include` 指令后**完整写出**。
2. 生成的内容拆成两个片段：`mcpp/generated/sources.toml` 与 `mcpp/generated/features.toml`。
   后端 feature 与互斥组移到手写片段 `mcpp/features/<门控库>.toml`。
3. 后端独占的源文件原来是 `gen_features.py` 中的硬编码表 `BACKEND_OWNED`，现在从手写片段的
   互斥组成员推导，并从门控库的基础源文件中扣除。
4. 漂移检查只留在 CI（`gen_features.py --check`，由 `verify_generated.py` 运行）。中途加在
   `build.mcpp` 中的检查已经撤掉。
5. 手写的 TOML 交给 Tombi 格式化和检查（`check-toml.yml`），Tombi 的版本钉在 `xlings.toml`。

## 1. 改动前

`main` 上的 `gen_features.py` 在手写的 `mcpp.toml` 中找到 `# -- <gen-features> --` 一对标记，
把 `[features]` 与 `[build].sources` 拼接进去。这种做法有三个问题：

- 同一个文件里有手写区和生成区，编辑者要自己判断哪里能改；
- 后端 feature（asio 的 SSL、regex 的 ICU、log 的 SIMD dump）写在手写区，而它们独占哪些源文件
  却由 Python 里的 `BACKEND_OWNED` 表决定，同一个事实有两处来源；
- 拼接依赖标记存在，`--check` 只能比较标记之间的内容。

## 2. 过程

| 提交 | 内容 |
|---|---|
| `fa2bf85a` | 引入 `mcpp/` 模板、两个生成片段与手写后端片段；`build.mcpp` 通过一个 C++ 模块 `boost_m.manifest_check` 在构建时重新渲染模板，并逐字节比较 |
| `bf37c270` | 移除 `gen_features.py` 中过时的 `boost_common` 导入回退 |
| `42e96589` | 处理 PR #27 的评审意见：glob 的 rerun 监视、展开结果的校验（互斥组引用）、后端源文件的 glob、只接受 ASCII 路径 |
| `63d4eb23` | 删除 `build.mcpp` 中的漂移检查及 `mcpp/manifest_check/`（约 400 行），只依赖 CI |
| `3dbb5a20`、`97cd51d0` | 引入 Tombi：钉版本、`tombi.toml`、`check-toml.yml`；格式化后重新生成 `mcpp.toml`；CI 改为用 `tomllib` 读取 mcpp 的钉版本 |

## 3. 取舍

### 3.1 文本包含，而不是 TOML 合并

可选的做法是把模板和片段都解析成 TOML，再合并后序列化。没有这样做，原因是：

- 根清单中有大量解释性注释（ABI 宏、平台链接库、上游 bug 的出处），解析再序列化会丢掉它们；
- 逐字节的 `--check` 要求输出完全确定，而文本展开的结果天然就是确定的。

文本包含的代价是片段的**位置**有语义（见 BOOST-M-SPEC-001 M9）。另外，手写片段重复定义已有
feature 的情形，只能在展开后由 `tomllib` 报告。

### 3.2 指令写成注释

`##@include` 以 `#` 开头，因此模板本身仍然是合法的 TOML，可以交给 Tombi 格式化和检查。前提是
Tombi 不改写这些注释行，所以 `tombi.toml` 设置了 `comment-style = "preserve"`。

### 3.3 不支持嵌套与 `**`

需求只有三条指令：两个生成片段和 `mcpp/features/*.toml`。嵌套与递归通配会让展开顺序和错误
定位变复杂，却没有用例，所以都不支持。路径限定为 ASCII，排序按 ASCII 码，保证各平台得到
相同的顺序。

### 3.4 漂移检查放在哪里

`fa2bf85a` 曾在 `build.mcpp` 中检查漂移，`63d4eb23` 又将其撤掉。原因很直接：没必要，徒增
维护成本。在 `build.mcpp` 里做检查需要用 C++ 维护一份与 Python 渲染器等价的实现（约 400
行），还会让消费者在构建时额外承担检查与文件监视开销；而 CI 的 `gen_features.py --check`
已经能拦截漂移。

现在的做法是：漂移只由 CI 拦截；`build.mcpp` 只读 `generated/meta/modules.lst`。

## 4. 遗留

- 不含通配符的后端源文件不检查是否存在（BOOST-M-SPEC-001 §5）。
- 片段位置（M9）没有机械检查。
- feature 与模块的命名规则仍只写在 `gen_features.py` 与 README 中，计划整理为单独的规范。
