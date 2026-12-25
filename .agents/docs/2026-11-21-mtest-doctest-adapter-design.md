---
subject: tests
status: active
---

# doctest 测试接入 mtest 协议：改用上游适配器 `mcpplibs.mtest.doctest`

> 日期：2026-11-21（2026-12-24 更新） · mcpp 2026.12.18.1 · mtest 0.11.7 · doctest 2.4.12
>
> 来源：[mcpplibs/boost-m#7](https://github.com/mcpplibs/boost-m/issues/7) 的调查与计划；
> mcpp `docs/specs/test.md`（SPEC-017）B6；mtest 0.11.0（mcpp-community/mtest#26）、
> 0.11.4（mcpp-community/mtest#32，关闭 #29）、0.11.7（mcpp-community/mtest#38）。

## 0. 结论

[PR #8](https://github.com/mcpplibs/boost-m/pull/8) 采用上游提供的 L1 入口包
`mcpplibs.mtest.doctest`（`test-protocol = 1`、`test-main = true`）。根包和 `tests/dll`
都把 0.11.7 列为开发依赖。适配器只依赖 `compat.doctest` 2.4.12 和 `nlohmann.json`，
doctest 的实现和 `main` 在入口包里各编译一次。

根包 136 个、`tests/dll` 3 个 doctest 测试文件以及两个生成器模板均已移除
`DOCTEST_CONFIG_IMPLEMENT_WITH_MAIN`。新用例继续使用 doctest，包含 `<doctest/doctest.h>`
即可。这取代了[原设计](2026-11-09-module-test-hardening-design.md) §4.1 中由测试文件提供
`main` 的约定。冒烟测试和 Boost.Test 保留各自的入口。

[PR #5 暂缓的两个问题](2026-11-21-pr5-review-nits-design.md#4-后续处理)分别处理。
协议的 `begin` 和 `end` 事件可以定位异常中断的用例，因而删去了 `helpers/asio.hpp`
和 11 个生成文件中的 `ex_case_names` 看门狗。回环测试则让服务端直接绑定端口 0，
监听就绪后才通知客户端，消除了释放临时端口再绑定的竞争。

CI 在设置工具链前刷新 `mcpplibs` 索引。根包和子工程的 `mcpp test --message-format json`
输出交给 `tools/ci/test_report.py`，它逐个报告程序的用例统计，将失败定位到用例，
写入 GitHub Actions 注解和步骤摘要，并保存原始 NDJSON 供上传。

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

这些宏和全局命名空间中的 C 名字无法通过 `import std` 获得。
`tools/port_tests/port_examples.py` 的 `C_NAMES` 检查移植后的用例，缺少对应的头文件时
自动补上 `#include`。例如 `::sin` 和 `::uint16_t` 分别触发 `<cmath>` 和 `<cstdint>`，
`std::sin` 和 `boost::uint16_t` 则不会。手写测试直接补所需头文件。生成结果的核对见 §6。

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

这 8 个文件平均节省 1.55 s。若按 139 个文件估算，单线程编译约可节省 3.6 分钟。
下表单独列出并行 CI 的实测结果。

### 5.1 协议、选择和失败定位

在 Linux x86_64 上用 mcpp 2026.12.18.1、LLVM 23.1.3 和适配器 0.11.7 运行临时探测程序。

- `mcpp test --cases` 列出 ID、文件和行号。同名用例依次为 `trial/dup`、`trial/dup#2`，
  `--case trial/dup#2` 只运行第二个。命令行接受模式，`--case 'trial/a*,b'` 匹配
  `trial/a*,b` 和 `trial/ab,b`。适配器按 P4.1 精确匹配 `MTEST_SELECT` 文件中的每一行，
  在该文件中只写 `trial/a*,b` 就只运行前者。进入用例时读不到 `MTEST_PROTOCOL`、
  `MTEST_REPORT` 和 `MTEST_SELECT`。
- 对自带 `main` 的 L0 探测程序，`--cases` 返回 `status: "built"`、`protocol: null`，
  不执行程序。正常运行时，mcpp 仍按该程序的退出码判定结果。
- `skip()` 报 `skip`，`may_fail()` 容许断言失败且不声明预期结果，`should_fail()` 和
  `expected_failures(1)` 各有一次断言失败时报 `xfail`。原始 `case` 事件携带 `timeout(1)`
  指定的 1 秒时限。
- `--split case` 下，触发 `SIGSEGV` 的用例报告了文件和行号，其余用例继续执行。
  `--failed` 只重跑该用例。另一个用例在 `--timeout 1` 下挂起，报告根据未配对的
  `begin` 指明了用例名。早期的 [Windows LLVM 日志](https://github.com/mcpplibs/boost-m/actions/runs/44989311022/job/137106659949)
  也把 §2 的故障定位到了 `math/doc_numerics` 的 `doc: naive_monte_carlo`，当时 0.11.1 报的行号仍为 0。
- 上游 [0.11.7 的 CI](https://github.com/mcpp-community/mtest/actions/runs/50966582062/job/157341593369)
  通过 `MTEST_CTS_PROGRAM` 指定 `doctest-fixture`，以 `MTEST_CTS_ID_STYLE=gtest`
  运行了[协议一致性套件](https://github.com/mcpp-community/mtest/blob/v0.11.7/.github/workflows/ci.yml#L79-L87)，结果通过。

### 5.2 CI 矩阵和测试构建耗时

对照 [main 的 37977ce9](https://github.com/mcpplibs/boost-m/actions/runs/51342344691)
与 [PR #8 的 61f496bb](https://github.com/mcpplibs/boost-m/actions/runs/51551751851)。
PR 的 7 个平台均通过 A、B 两组测试和示例、模板检查。每组根包的 417 个程序均通过，
其中 136 个报告协议事件，281 个保留原入口（`protocol: null`）。逐组对比迁移前
doctest 的用例总数和迁移后 NDJSON 的用例总数，14 组均相同。Windows 每组 1816 个，
其余平台每组 1828 个，差异来自 Asio 和 Beast 的平台条件。

各平台 A 组还运行了 `tests/test/utf`。除静态链接的 Linux GCC ARM64 按计划跳过
`tests/dll` 外，另 6 个平台均通过 DLL 的 4 个程序，其中 3 个通过协议报告 26 个用例。
两个 Windows 工具链都执行了适配器的 `_putenv_s` 分支，环境变量清理的独立断言只在 Linux 上运行。

下表对每个平台累加 A、B 两组根包 `mcpp test` 的构建时间。main 读取日志末尾的
`build`，PR 读取 NDJSON 中的 `summary.build_ms`。不计前置的 `mcpp build`、测试执行和子工程。
秒数四舍五入，变化率用原始数据计算。

| 平台 | main（秒） | PR #8（秒） | 变化 |
|---|---:|---:|---:|
| Linux GCC x86_64 | 2618 | 3151 | +20.4% |
| Linux GCC ARM64 | 2333 | 1748 | −25.1% |
| Linux LLVM x86_64 | 1675 | 1352 | −19.3% |
| Linux LLVM ARM64 | 872 | 844 | −3.2% |
| macOS LLVM ARM64 | 3252 | 3047 | −6.3% |
| Windows LLVM MSVC x86_64 | 2103 | 974 | −53.7% |
| Windows MSVC x86_64 | 2531 | 2026 | −19.9% |
| 合计 | 15383 | 13142 | −14.6% |

两次运行的缓存和执行器负载可能不同。Linux GCC x86_64 的耗时增加主要来自 B 组
（1559 s 增至 2075 s）。合计反映各任务构建时间的总和，无法据此推断整条工作流的
耗时变化，也无法单独量出适配器的贡献。

## 6. 生成一致性验证

在独立的 Linux x86_64 工作树中使用 Clang 23.1.3。生成器先按 `tools/import_boost.py`
固定的 SHA-256 校验 Boost 1.92.0 发布包，解压 17 个库的示例，从头构建 9 个对照库
（115 个翻译单元），然后运行全部 33 组移植任务。

```sh
python3 tools/port_tests/regen.py -j 7
git status --short -- tests/
git diff -- tests/
python3 tools/ci/test_coverage.py check
```

首次对比发现，重新生成会覆盖[两处原生 MSVC 适配](2026-12-04-windows-msvc-ci-adaptations-design.md)。
修正生成器后重跑了 `describe` 和 `test:example`，并在 Linux 上编译运行了两个受影响的程序。

- Describe 的 `pm_to_string` 在 GCC 和 Clang 下会打印最后一行 `pair<int, float>::second`。
  原生 MSVC 会跳过该行。生成器核对末行后，按示例的编译条件生成两份预期，两个分支都比较完整输出。
  `tests/describe/include_examples.cpp` 的 9 个用例全部通过。
- Boost.Test 的 `test_case_template_example` 在 MSVC 下会把 MPL 类型名中的
  `mpl___integral_c` 写成 `boost__mpl__integral_c`。生成器为这个示例保留原来的类型名
  归一化规则，对照程序和测试程序共用该规则。该程序通过了输出和退出码检查。

33 组任务全部完成，共写出 179 个文件。逐项检查 `FLAG` 后，未发现新增的输出断言缺失。
重生成前后的 `test_coverage.py check` 清单统计相同。下表列出修正生成器后与
`61f496bb` 的 `tests/` 逐文件对比的结果。

| 范围 | 文件数 | 与提交版本的差异 |
|---|---:|---|
| doctest 示例和 MQTT5 的 `broker.hpp` | 43 | 35 个逐字节一致，8 个只在 `#if !(1)` 内的参考输出有差异 |
| Boost.Test 示例和文档程序 | 136 | 114 个仅计时归一化代码不同，22 个仅预期输出中的计时占位符不同 |

8 个文件涉及 Asio、Cobalt、Math、MQTT5。按[移植脚本设计 §3](2026-11-18-port-tests-tools-design.md#3-对照与修正)，
计时、日期、线程顺序、随机数等参考输出不参与编译，用例仍检查退出码。本次只排除恒假条件内
的参考值，再逐字节比较其余内容。保留了所有平台条件和有效的输出断言。
11 个生成文件内嵌的 `helpers/asio.hpp` 和两处 `helpers/mqtt5.hpp` 均逐字节一致。
`tools/tests/test_port_examples.py` 已加入这些副本和两处 MSVC 规则的回归测试，无需下载发布包。

Boost.Test 耗时为零时可能省略整个计时字段，Windows 上较常见。
[现有生成器](https://github.com/mcpplibs/boost-m/commit/e519e10d)在比较前统一移除可选的
`; testing time: ...` 字段。仓库中 114 个程序仍将时间替换为 `<t>`，它们的预期输出中没有该字段。
另 22 个程序在比较前已移除该字段，但预期文本还保留 `; testing time: <t>`。
本次对比只统一上述计时代码和预期文本中的计时占位符，逐字节核对剩余内容。
保留已提交的测试文件，因此全量重生成后仍会看到这两类历史差异。

## 7. 上游适配器的缺口（已在 `mcpp-community/mtest#32` / `v0.11.4` 关闭）

2026-11-21 调查时发现的 5 项缺口均已报告至
[mcpp-community/mtest#29](https://github.com/mcpp-community/mtest/issues/29)，并由
[mcpp-community/mtest#32](https://github.com/mcpp-community/mtest/pull/32)（`v0.11.4`）修复：

- 同名用例去重（P3.2）：按文件与行号顺序，第二个及之后依次为 `<suite>/<name>#2`、`#3`。
- 读取后清除 `MTEST_*`（P2.2）：通过宿主 C 库（`unsetenv` / `_putenv_s`）移除（见 §5.1、§5.2）。
- P3.3 / P5.3 / O5：`should_fail`、`expected_failures(n)` 映射为 `expect: "fail"` 与 `xfail`/`xpass`，
  `doctest::timeout(s)` 映射为 `timeout`。
- 异常与崩溃的 `failure` 事件定位到用例的 `TEST_CASE` 行，不再是 `:0`。
- 指南补充说明：mcpp 之下 `--list-test-cases` 写入协议报告（本仓库已改为读 `listed`），以及
  头文件提供 `main` 的测试文件需声明 `int main(int, char*[]);`。

适配器随后在 [mcpp-community/mtest#38](https://github.com/mcpp-community/mtest/pull/38)（`v0.11.7`）
中将入口 `src/main.cpp` 改为调用 `exit(...)`（适配 Asyncify/Web，原生平台等价）；本仓库已升至 `0.11.7`。
