---
subject: generator
status: landed
---

# 可达导出集合检查与 issue #2 剩余名称的处理

来源：issue #2 的第三、四条验收标准（未分析的小组逐个确认；verify-scripts 中加入
可达导出集合检查）。前两条见 [`republish`](2026-11-28-dll-fs-republish-design.md)
（PR #9）与 [`skip-directive`](2026-11-28-skip-directive-design.md)（PR #10）。

## 现状

在 `e2f10c68` 上与 `99533232`（#1 之前的 main）比较每个模块的可达名称。按
"模块自己原来就导出、现在够不到"归到根上，除 #10 已说明的三个 detail 组之外，
共 72 处（模块，名称）、37 个名称：issue 列出的小组，加上 issue 之后由 #5 带来的 9 个名称
（`boost::size`、cobalt 的 main 三个、geometry 的 `fusion_adapt_detail` 三个与
`mpl::count_if`、`mpl::aux::next_if`）。没有一处是只因为少了 `export import`。

## 原因

**旧生成器按特化重复导出。** 它用 libclang 的 USR 作键，签名里提到的特化有自己的
USR：`function<int(int)>` 是 `c:@N@boost@S@function>#FI(#I)`，主模板是
`c:@N@boost@ST>1#T@function`。认领表里没有前者，于是它被当成新实体，又导出一次
`using boost::function;`。用基线的 `closure_from` 对一个合成 TU 实跑确认。#1 之后按
主模板作键，名称只归第一个认领的模块；这些重复导出随之消失。

所以问题变成：每个模块对这个名称的依赖是不是真的，以及谁应当拥有它。

## 逐组处理

| 名称 | 模块 | 处理 |
|---|---|---|
| `boost::function` | functional（accumulators、bimap、multi_array、numeric 经由它） | **补回**：`[functional.deps] add = ["function"]` |
| `*_archetype` ×3 | regex | **补回**：`boost/concept_archetype.hpp` 归 concept_check |
| `boost::call_traits` | wave | **补回**：`boost/call_traits.hpp` 归 utility |
| `boost::mpl` ×14、`mpl::aux` ×2（46 处） | 13 个 | 说明：`[[unreachable]]` |
| `boost::parameter` ×4 | accumulators、graph、heap、lockfree | 说明：`[[unreachable]]` |
| `fusion::deque` | hana | 说明：`[[unreachable]]` |
| `container::(make_)transform_iterator` | interprocess | 说明：`[[unreachable]]` |
| `cobalt::main` 等 3 个 | cobalt | 说明：`[[unreachable]]` |
| `fusion_adapt_detail` ×3、`mpl::count_if`、`mpl::aux::next_if` | geometry | 说明：`[[unreachable]]` |
| `boost::size` | core | 已有 `drop`，改为按导出写法记录 |

- **function**：`boost::overloaded_function` 的构造函数以 `boost::function` 为参数，
  是公开接口。写出它的是 `overloaded_function_detail::base` 的偏特化，包含它的是
  functional 自己的 `detail/` 头文件；签名闭包不走偏特化，包含边不读库自己的
  `detail/`，两边都看不到。上游 CMake 也链接 `Boost::function`。
- **archetype、call_traits**：两个头文件在 `boost/` 顶层，文件名不是库名，没有归属，
  于是先处理到的 iterator、variant 认领了它们，而写进文档的 concept_check、utility
  反而没有导出。归属改正后，regex、wave 通过已有的边可达。concept_check 多导出 74 个
  名称，iterator 少 74 个；utility 多 3 个，variant 少 3 个。variant 因此需要到
  utility 的边（上游 CMake 同样链接），bimap、serialization 的这条边由生成器自己得出。
- **mpl、parameter、fusion**：这些库只以头文件方式使用（usage.md §2.3），没有模块
  拥有它们的名称。在官方发布包 1.92.0 的 `libs/<lib>` 全部文档、示例和测试中搜索
  这 56 处的每个写法，只有两处命中：accumulators 参考手册里静态成员的类型
  `parameter::keyword`，hana 的 fusion 示例（它自己包含 `<boost/fusion/...>`）。
- **cobalt、geometry**：头文件有意不进 GMF，原因早已写在 usage.md §6，只是
  `skipped.txt` 没有记录。`count_if.hpp` 在 geometry 中只有 `boost_fusion.hpp` 包含。

issue 正文中"`mpl::aux::template_arity`、`mpl::order_impl`、`boost::parameter` 已在
`skipped.txt` 中"的说法不再成立：前两个现在没有条目；flyweight 的 `drop` 说明不了
heap、lockfree、graph 为什么丢了 `parameter` 的名称。

## 决定

**`[[unreachable]]`**（顶层，不属于某个库）：`reason` 加 `names = {名称 = [模块]}`。
生成器每个（模块，名称）写一行 `<lib> unreachable <name> -- <reason>`；未知模块、
空原因、重复条目报错。它不影响导出，也不进入各库的策略摘要。

**`tools/ci/check_reachable.py`**，由 `verify_generated.py` 在 `gen_exports.py --check`
之后运行：

- 可达集合与 issue 中脚本的定义相同：自己的 `.inc` 加上 `src/*.cppm` 中
  `export import` 的传递闭包。解析补上了运算符、别名声明和命名空间别名。
- **按（模块，名称）匹配。** 一个条目只说明它自己的模块。模块自己导出过的名称，
  必须有自己的条目；只是从导入得来的名称，由丢掉它的那个模块说明。去掉了导入、
  而被导入模块仍有该名称时，报在去掉导入的模块上。
- **`skip-directive` 只说明经由指令的写法**：`<ns>::X` 丢失时，要求 `<target>::X` 仍然
  可达。为此 `skipped.txt` 的这些行加上了 `using <target>, ...`。否则
  `ublas::detail` 自己声明的名称丢了，也会被这一行盖过去。
- **`unreachable` 过期即报错**：模块实际可达该名称。
- **两个基线**：固定的 `99533232`，以及 CI 的基准（PR 的 merge base，或 push 之前的
  提交）。只有前者的话，之后新增的名称（`boost::dll::fs` 的大部分、conversion 模块）
  再丢失就看不出来；只有后者的话，合并之后说明就再也不受检查。
- 基线与被删除的模块写成脚本中的常量，升级 Boost 时移动基线的办法写在旁边。

**`drop` 按导出写法记录**：`core drop std::size` 改为 `core drop boost::size`，
`align drop std::alignment_of` 同理。导入者丢失的是前者。

## 验证

- 反向路径（真实数据的副本）：去掉 functional 的 function 导入、删掉
  `dll.inc` 中 `unique_path`、删掉一条 `unreachable`、删掉 `core drop`、加一条过期条目、
  从 `numeric.inc` 删掉 `ublas::matrix`、删掉 crc 模块，七种都报错并指出位置。
- 用 #5 的树（`34d6fc8c`，当时 verify-scripts 通过）运行：912 处未说明。
- 正向：对两个基线都是 0 处未说明；与 `e2f10c68` 相比没有任何模块少名称。

## 否决的做法

- **`drop` 不再占用无主名称的归属**：flyweight 丢弃的 `boost::parameter` 名称，后面的
  库也不再导出。试做并全量生成：heap 补回 3 个名称，lockfree、graph 仍然够不到（没有到
  heap 的边），而 heap 多导出 48 个 `parameter::aux`，statechart 多导出 9 个
  `boost::detail` 的实现细节。收益小于代价。
- **无主名称由每个提到它的模块各自导出**：可以补回全部 mpl 名称，但每个模块的导出都会
  大幅增加，且让"碰巧可达"变成接口。
- **按命名空间放行 `boost::mpl`、`boost::parameter`**：会让以后的丢失再次静默。
- **把"每个旧名称仍可达"写进 `gen_exports.py --check`**：那里没有历史，也不看
  `src/*.cppm` 的导入图。
- **提交一份可达集合的快照文件**：约 16 MB，且减少只体现为 diff，不会报错。

## 顺带发现（未处理）

包含边不读库自己 `detail/` 头文件中的 `#include`（`lib_deps` 在目标库的根上停止）。
按传递闭包计算，全仓有 56 条这样的边不在 `.deps` 中（例如 numeric → units、
gil → filesystem）；哪些对导入者有意义需要逐条分析。

## 测试

`tools/tests/test_check_reachable.py`（解析、可达闭包、归因、`skip-directive`、过期条目）、
`tools/tests/test_gen_exports_unreachable.py`（条目、报错、`skipped.txt` 往返）。
`tests/{functional,concept_check,utility,variant}.cpp` 与 `tests/regex/smoke.cpp`
断言补回的名称。
