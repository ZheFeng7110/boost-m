---
subject: tests
status: active
---

# doctest 测试接入 mtest 协议：改用上游适配器 `mcpplibs.mtest.doctest`

> 日期：2026-11-21（2026-12-23 更新） · mcpp 2026.12.18.1 · mtest 0.11.7 · doctest 2.4.12
>
> 来源：[mcpplibs/boost-m#7](https://github.com/mcpplibs/boost-m/issues/7) 的调查与计划；
> mcpp `docs/specs/test.md`（SPEC-017）B6；mtest 0.11.0（mcpp-community/mtest#26）、
> 0.11.4（mcpp-community/mtest#32，关闭 #29）、0.11.7（mcpp-community/mtest#38）。

## 0. 结论

#7 计划的第一项"写 doctest 适配器入口包"由上游完成：mtest 0.11.0 发布了
`mcpplibs.mtest.doctest`（L1）。它是入口包（`test-protocol = 1`、`test-main = true`），
doctest 的实现和 `main` 只在包里编译一次，依赖只有 `compat.doctest` 2.4.12 与
`nlohmann.json`，不经过 mtest 库、`mcpplibs.os` 与 openkal。

本仓库直接使用它，不再自写适配器：根包与 `tests/dll` 的 `[dev-dependencies]` 加上
`mcpplibs.mtest.doctest = "0.11.7"`（含 0.11.4 的协议修复与 0.11.7 的 `exit` 收尾），删去
全部 139 处 `DOCTEST_CONFIG_IMPLEMENT_WITH_MAIN`（含两个移植生成器的模板）。并一并移除了
`tools/port_tests/helpers/asio.hpp` 及 11 个生成测试文件中的手写 `ex_case_names` 看门狗
listener，改为由协议 `begin`/`end` 事件归属崩溃与超时。CI `test` job 补充
`mcpp index update mcpplibs`，并通过 `mcpp test --message-format json` 管道经
`tools/ci/test_report.py` 输出用例级摘要、GitHub Actions 注解并上传原始 NDJSON。

早先（`mtest 0.11.1`、`mcpp 2026.11.20.1`）在本地（Linux x86_64，gcc 16.1.0）根包 417 个
测试程序与 `tests/dll` 的 4 个全部通过；llvm@22.1.8 抽查 6 个受影响最大的文件通过。

[2026-11-09 设计记录](2026-11-09-module-test-hardening-design.md) §4.1 中"每个测试文件
自己定义 `main`"的约定由本记录取代：测试文件只 `#include <doctest/doctest.h>`，不定义
`DOCTEST_CONFIG_IMPLEMENT*`。

## 1. 只能一次全部迁移

mcpp 对待入口包的方式决定了不能逐库试点：

- 适配器包的库源 `src/protocol.cpp`（doctest 实现 + reporter）链接进根包的**每个**测试
  程序，包括冒烟测试与 Boost.Test 测试。仍保留 `IMPLEMENT_WITH_MAIN` 的文件因此重复
  定义 doctest 的全部符号。
- 入口 `src/main.cpp` 链接进"不定义 `main`"的测试。mcpp 判断这一点靠扫描源文件的
  **文本**（`plan.cppm` 的 `source_defines_main`：去掉注释与字面量，按预处理条件取舍，
  找 `int main(` / `auto main(`）。由宏或头文件给出 `main` 的文件被判为没有 `main`。

后者涉及 4 个文件：`tests/cobalt/co_main.cpp`（`main` 在 `<boost/cobalt/main.hpp>`）与
Boost.Test 头文件形态的 `tests/test/custom_types.cpp`、`tests/test/included/{smoke,doc_reference}.cpp`
（`main` 在 `<boost/test/included/unit_test.hpp>`；`#ifdef MCPP_FEATURE_UNIT_TEST_FRAMEWORK`
分支里的 `int main()` 被扫描当作不编译）。处理：在文件中写出与头文件相同的声明
`int main(int argc, char* argv[]);`（cobalt 的 `detail/main.hpp:31` 就有同一声明），
Boost.Test 文件写在 `#else` 分支里。

非 doctest 程序链接了 `protocol.o`，但 Linux 上 `--gc-sections` 去掉了其中的
`mtest-protocol=1` 标记（实测 `accumulators`、`asio/smoke`、`test/included/smoke`、
`cobalt/co_main` 中均无）。mcpp 判断协议程序看的是入口声明，不看标记，记录中这些程序的
`protocol` 为 `null`。

## 2. doctest 实现曾替测试提供的 C 头文件

`DOCTEST_CONFIG_IMPLEMENT` 让 doctest.h 包含 `<csignal>`、`<cerrno>`、`<climits>`、
`<cmath>`、`<cstdint>` 等。移植的上游示例原本经由 Boost 头文件得到它们，移植时 Boost
头文件被模块取代，于是一直靠 doctest 实现兜底。删去实现后 11 个文件编译失败：

| 缺少 | 文件 |
|---|---|
| `SIGINT`、`SIGTERM`、`signal` | asio/network_cpp14_cpp20、asio/network_http、beast/examples_websocket、math/examples_2、mqtt5/examples |
| `errno` | json/examples |
| `INT_MAX`、`INT_MIN` | convert/examples_stream（手写） |
| `FP_ZERO` | decimal/api_cmath_io、math/doc_tools（手写） |
| `::sin`、`::cos`、`::floor` | geometry/examples、geometry/examples_algorithms |
| `::uint16_t` | mqtt5/examples |

这些是宏或全局命名空间中的 C 名字，`import std` 不提供。`tools/port_tests/port_examples.py`
新增 `C_NAMES`：`import std` 形态的移植在用例中用到这些名字、而保留的头文件里没有对应头时，
补上 `#include`。已提交的生成文件按同一规则补齐（另有 `asio/network_cpp11` 多得一个
`<cmath>`，无害）；`regen.py` 需要发布包与 oracle 构建，本轮未重跑。手写的 3 个文件直接补
`#include`。

windows-llvm-msvc 上又多出 5 个（Linux/macOS 的标准库头文件会间接带入这些头，MSVC STL 不会）：

| 缺少 | 文件 | 处理 |
|---|---|---|
| `EXIT_SUCCESS`、`EXIT_FAILURE` | json/examples、url/examples（math/examples_4 经 Boost 头文件侥幸得到） | `C_NAMES` 增加 `<cstdlib>`，同时增加 `<cstdio>`（`stderr` 等） |
| `stderr` | cobalt/doc（手写） | `#include <cstdio>` |
| `std::basic_ostream` 不完整 | describe/include_custom_types（纯文本包含，无 `import std`）：MSVC STL 下 doctest.h 只前向声明它，`CHECK(string_view == ..)` 需要完整类型 | `#include <ostream>` |

另外 math/doc_numerics 的 `naive_monte_carlo` 与 `wavelet_transforms`（都调用 `std::async`）在 Windows 上
SIGSEGV。cdb 的栈与 `2026-11-18-windows-msvc-module-crashes-analysis.md` §3 相同：`task_options` 复制
`get_ambient_scheduler()` 时读 `[0+8]`，即 ppltasks 的局部静态变量被合并成两份。原先 doctest 实现在
导入之前文本包含了 `<mutex>`，恰好避开了它。在临时 workflow 上试验（fork 分支 `tmp/win-monte-carlo`）的结果：

| 程序 | 结果 |
|---|---|
| 只有 `std::async` 一个用例的小 TU，加 `<mutex>`、`<future>` 或都不加，std 在前或 math 在前 | 全部通过 |
| doc_numerics，math 在前（`doc_sf.cpp` 的做法） | SIGSEGV |
| doc_numerics，std 在前，导入前 `#include <mutex>` | 通过 |
| doc_numerics，std 在前，导入前 `#include <future>` | 通过 |

doc_numerics 采用在 `#ifdef _MSC_VER` 守卫下于导入前 `#include <future>`（与合入 `main` 的写法
一致）：TU 先读到 ppltasks 的文本定义，且不影响 Linux/macOS。与改导入顺序一样，这是经验性的绕过。

原生 MSVC（`msvc@system`，`cl.exe` 14.52）在 CI run `51277167121` 中另外暴露了两类由
`DOCTEST_CONFIG_IMPLEMENT` 移除引发的编译错误（其余 18 项检查含 `windows-llvm-msvc` 全部通过）：

- 23 个测试报 `xstring(604): error C2027`（`std::char_traits<char>` 未定义，指向
  `doctest/doctest.h:528` 的前向声明），`geometry/custom_types` 报 `istream(33): error C2500`
  （`std::basic_istream` 前向声明与 `import std;` 合并失败）。在根 `mcpp.toml` 与
  `tests/dll/mcpp.toml` 的 `[target.'cfg(compiler = "msvc")'.build]` 中添加
  `defines = ["DOCTEST_CONFIG_USE_STD_HEADERS"]`，让 doctest 改为包含 `<cstddef>`、`<ostream>`、
  `<istream>`、`<type_traits>`（与 `mcpplibs.mtest.doctest` ABI 一致，且属包私有，不向消费方传播）。
- `math/custom_types` 与 `math/doc_distributions` 在缺少 `<cmath>` 前置包含时，合并 `std` 与
  `boost.math` 模块 IFC 的 UCRT `_ACRTIMP` 声明报 `corecrt_math.h(530/539): error C2375`
  （`ceil`/`floor` 重定义链接属性不同）。在 `tests/math/{custom_types,doc_distributions}.cpp` 与
  同样调用 `std::ceil` 的 `tests/unordered/api.cpp` 中显式添加
  `#if defined(_MSC_VER) && !defined(__clang__)` `#include <cmath>`（同时 MSVC STL 的 `<ostream>`
  也经 `<xlocnum>` 间接包含 `<cmath>`）。

## 3. GCC 16：`npos` 的强定义

`asio/custom_types` 与 `geometry/api_reference` 链接时 `std::string::npos` 重复定义，另一方是
`libstdc++.a(string-inst.o)`。这两个翻译单元只 `import std`，`CHECK(s.find(..) != std::string::npos)`
经 doctest 的表达式分解按 `const&` 绑定 `npos`（ODR 使用），GCC 16 为它发出了不在 COMDAT 组
中的 `GLOBAL` 定义（`basic_string<char>` 有显式实例化声明，本不应发出）。以前没有其他目标
文件需要 `string-inst.o`；`protocol.o` 需要，静态 libstdc++ 于是把它拉进来。在文件中文本包含
`<string>` 无效。处理：改写为 `s.contains(..)`（C++23），不再 ODR 使用 `npos`。仓库中另有
14 处同类写法，它们的目标文件没有强定义，未改。

## 4. 覆盖率核对

`tools/ci/test_coverage.py check --listing` 原先从程序输出（`run_output`）解析 doctest 的
`--list-test-cases`。在 mcpp 之下，适配器把 reporter 换成自己的，doctest 列表模式调用它的
`report_query`，用例作为协议的 `case` 事件交给 mcpp，进入记录的 `listed` 字段，输出为空。
`listing_cases` 改为优先读 `listed`（`name` 即 doctest 的用例名，模板实例同样补出模板名）。
CI 的命令不变。对照：旧脚本读新的列表报 1791 处"程序未列出该用例"，新脚本通过。

## 5. 实测

**编译时间**（gcc 16.1.0，dev，单线程，同一条编译命令加与不加
`-DDOCTEST_CONFIG_IMPLEMENT_WITH_MAIN`）：

| 文件 | 现在 | 原先 | 节省 |
|---|---:|---:|---:|
| algorithm/api_string | 2.32 s | 3.75 s | 1.44 s |
| json/custom_types | 1.65 s | 3.02 s | 1.37 s |
| math/doc_sf | 4.58 s | 6.11 s | 1.53 s |
| asio/api_overview | 9.00 s | 10.57 s | 1.57 s |
| geometry/api_reference | 17.13 s | 18.49 s | 1.35 s |
| core/api | 1.17 s | 2.60 s | 1.43 s |
| beast/doc | 10.70 s | 12.79 s | 2.09 s |
| container/api | 3.17 s | 4.75 s | 1.59 s |

平均每个文件 1.55 s，与 #7 §3 的估计一致；139 个文件约 3.6 分钟 CPU 时间每条 gcc 腿。

**协议**（临时探测程序，未提交）：`--cases` 列出用例与位置；`--case` 逐字节选择，含 `*` 与
逗号的名字也正确；失败带文件与行；`--failed` 只重跑失败的用例；用例中 `raise(SIGSEGV)`
时整体运行报到该用例，`--split case` 下其余用例照常运行；`doctest::skip()` 报为跳过，
`may_fail` 通过。全量运行得到 136 个协议程序、1815 个用例记录。

合并 `main` 并升级适配器后，已从 `tools/port_tests/helpers/asio.hpp` 与 11 个生成测试文件
（7 个 `tests/asio/*.cpp`、2 个 `tests/beast/examples_*.cpp`、`tests/cobalt/examples.cpp`、
`tests/mqtt5/examples.cpp`）中删去手写的 `ex_case_names` 看门狗 listener（原先为挂起/崩溃诊断
与 PR #5 暂缓的静态析构访问静态对象问题随之消失）；`asio.hpp` 与 7 个 `tests/asio/*.cpp`
中的 `ex_msvc_catchable_types` 绕过仍保留。同时 CI 的 `Test libraries` 与 `Test sub-projects`
改用 `mcpp test --message-format json`，经 `tools/ci/test_report.py` 产出用例级失败详情、
`::error` 注解、步骤摘要与原始 NDJSON 产物。

#7 提到的"`--cases` 把 L0 程序报成失败"在 mcpp 2026.11.20.1 中不再出现（报为
"one case, its exit status"）。

## 6. 尚未验证

- `linux-llvm-arm64`、`linux-gcc`（x86_64/arm64）、`linux-llvm-x86_64`、`macos-llvm-arm64` 与
  `windows-llvm-msvc`（含 `tests/dll`、`tests/test/utf` 与 `mtest#32` Windows `_putenv_s` 分支）
  均已在 CI run `51277167121` 通过；`windows-msvc` 上通过编译的 110 个协议程序（1603 个用例）
  及非 doctest 链接也已通过。
- 待新一轮 CI 验证：`windows-msvc` 全量测试（含上述 26 个修复用例、`tests/dll`、`tests/test/utf`）
  及下游 `examples` 任务通过。
- `regen.py` 重新生成与已提交文件逐字节一致（§2，含删除 `ex_case_names` 后的 `helpers/asio.hpp`）。
- CI 全部 7 条腿合并前后的实际编译耗时对比（#7 计划第 4 项）。

## 7. 上游适配器的缺口（已在 `mcpp-community/mtest#32` / `v0.11.4` 关闭）

2026-11-21 调查时发现的 5 项缺口均已报告至
[mcpp-community/mtest#29](https://github.com/mcpp-community/mtest/issues/29)，并由
[mcpp-community/mtest#32](https://github.com/mcpp-community/mtest/pull/32)（`v0.11.4`）修复：

- 同名用例去重（P3.2）：按文件与行号顺序，第二个及之后依次为 `<suite>/<name>#2`、`#3`。
- 读取后清除 `MTEST_*`（P2.2）：通过宿主 C 库（`unsetenv` / `_putenv_s`）移除（见上 §6）。
- P3.3 / P5.3 / O5：`should_fail`、`expected_failures(n)` 映射为 `expect: "fail"` 与 `xfail`/`xpass`，
  `doctest::timeout(s)` 映射为 `timeout`。
- 异常与崩溃的 `failure` 事件定位到用例的 `TEST_CASE` 行，不再是 `:0`。
- 指南补充说明：mcpp 之下 `--list-test-cases` 写入协议报告（本仓库已改为读 `listed`），以及
  头文件提供 `main` 的测试文件需声明 `int main(int, char*[]);`。

适配器随后在 [mcpp-community/mtest#38](https://github.com/mcpp-community/mtest/pull/38)（`v0.11.7`）
中将入口 `src/main.cpp` 改为调用 `exit(...)`（适配 Asyncify/Web，原生平台等价）；本仓库已升至 `0.11.7`。
