---
subject: ci
status: landed
---

# Windows 原生 MSVC（`msvc@system`）CI 适配记录

来源：PR #16（分支 `ci/windows-msvc-system`）在 `Build and Tests` 工作流中新增
`windows-msvc-x86_64`（`msvc@system`，通过 `setup-msvc-dev` 固定 MSVC 14.52 +
Windows SDK 10.0.26100.0）。

## 背景

此前 Windows CI 仅覆盖 `windows-llvm-msvc`（`clang-cl` / `llvm@23.1.3`）。虽然
`clang-cl` 与原生 `cl.exe` 共用 Windows SDK、MSVC STL 与 MSVC ABI，且都定义了
`_MSC_VER`，但二者在 Boost 条件编译上有三处本质差异：

1. `clang-cl` 定义 `__clang__`，不定义 `BOOST_MSVC`；原生 `cl.exe` 定义
   `BOOST_MSVC`，不定义 `__clang__` 与 `__GNUC__`。
2. `Boost.Config` 对 `BOOST_MSVC` 无条件定义 `BOOST_NO_COMPLETE_VALUE_INITIALIZATION`，
   经由 `cxx_composite.hpp` 连带定义 `BOOST_NO_CXX03` 与 `BOOST_NO_CXX11`。
3. `cl.exe` 在未传 `/Zc:__cplusplus` 时将 `__cplusplus` 固定为 `199711L`，即便开启
   `/std:c++latest`。

因此启用原生 `cl.exe` 后，集中暴露了一批仅在 `BOOST_MSVC` 下触发的头文件分支、
导出符号差异与编译器行为差异。

## 已落地的适配

### 1. `hana`：保护不支持 MSVC 的 `experimental/type_name.hpp`（`25ec4c4d`）

- **现象**：依赖扫描阶段即在 `src/hana.cppm` 失败：
  `boost/hana/experimental/type_name.hpp(41): fatal error C1189: #error: "No support for this compiler."`
- **原因**：上游 `type_name.hpp` 仅实现了 `BOOST_HANA_CONFIG_CLANG` 与
  `BOOST_HANA_CONFIG_GCC` 两个分支。
- **决策**：
  - 在 `src/hana.cppm` 中用
    `#if defined(BOOST_HANA_CONFIG_CLANG) || defined(BOOST_HANA_CONFIG_GCC)`
    保护 `#include <boost/hana/experimental/type_name.hpp>`（`gen_exports.py --check`
    按文本扫描 GMF `#include`，与 `src/process.cppm` 惯例一致）。
  - 在 `tools/export_policy.toml` 新增 `[[hana.guard]]`，按同一上游条件保护该头文件
    声明的 4 个符号（`boost::hana::experimental::type_name`、
    `detail::cstring`、`detail::type_name_impl1`、`detail::type_name_impl2`），
    并重新生成 `generated/exports/hana.inc` 与 `generated/meta/skipped.txt`。

### 2. `type_traits` 与 `variant`：补齐 `BOOST_MSVC` 条件导出与 `::mpl_` 映射（`c4a5383e`）

- **现象**：`src/type_traits.cppm` 出现 8 个 `C2039` / `C3083` / `C2873` 错误。
- **原因与决策**：均为 `BOOST_MSVC` 下的上游分支差异，在 `tools/export_policy.toml`
  按上游宏条件添加 `guard` 并重新生成导出文件：

| 模块 | 符号 | 上游条件 / 原因 | 处理 |
|---|---|---|---|
| `type_traits` | `boost::detail::false_or_cpp11_noexcept_move_assignable` | `is_nothrow_move_assignable.hpp` 在 MSVC 走 `BOOST_IS_NOTHROW_MOVE_ASSIGN` 内建分支 | `!defined(BOOST_IS_NOTHROW_MOVE_ASSIGN)` |
| `type_traits` | `boost::detail::false_or_cpp11_noexcept_move_constructible` | `is_nothrow_move_constructible.hpp` 走 `BOOST_IS_NOTHROW_MOVE_CONSTRUCT` 分支 | `!defined(BOOST_IS_NOTHROW_MOVE_CONSTRUCT)` |
| `type_traits` | `::mpl_::{bool_,integral_c,integral_c_tag}` | `integral_constant.hpp` 在 `BOOST_MSVC` 下跳过 `::mpl_` 隔离命名空间，直接声明在 `boost::mpl` | `!defined(BOOST_MSVC) && !defined(BOOST_MPL_CFG_NO_ADL_BARRIER_NAMESPACE)`，并在 `#else` 导出 `boost::mpl::*` |
| `type_traits` | `boost::tt_align_ns::{a2,a4}` | `type_with_alignment.hpp` 仅 GCC/Clang 分支声明 `a2`/`a4`，MSVC 分支从 `a8` 起 | `(defined(__GNUC__) || defined(__clang__)) && !defined(BOOST_TT_DISABLE_INTRINSICS)` |
| `type_traits` | `boost::type_traits::detail::sized_type_for_promotion` | `integral_promotion.hpp` 仅在 `!defined(BOOST_MSVC)` 下声明 | `!defined(BOOST_MSVC)` |
| `variant` | `::mpl_::{_,_1.._6,arg,false_,int_,long_,na,size_t,true_,void_}`（15 个） | `boost/mpl/aux_/config/adl.hpp` 在 `BOOST_MSVC` 下定义 `BOOST_MPL_CFG_NO_ADL_BARRIER_NAMESPACE` | 主动排查一并修复：`!defined(BOOST_MPL_CFG_NO_ADL_BARRIER_NAMESPACE)`，并在 `#else` 导出 `boost::mpl::*` |

### 3. `concept_check`：处理 `msvc.hpp` 分支与 include guard 冲突（`a3401a05`）

- **现象**：`src/concept_check.cppm` 报 `boost::concept_check_`、`concept_check_failed`、
  `constraint_check`、`constraint_check_failed`、`boost::concept_checking::*`、
  `boost::concepts::{constraint,requirement,requirement_}`、`detail::instantiate`
  均未声明。
- **原因**：
  1. `boost/concept/assert.hpp` 在 `BOOST_MSVC` 下包含 `boost/concept/detail/msvc.hpp`
     而非 `general.hpp`，改为声明 `boost::concepts::{check,require,require_}` 及
     `boost::concepts::detail::constraint`。
  2. 上游 `boost/concept/detail/msvc.hpp` 与 `boost/concept_check/general.hpp` 共享
     同一个 include guard `BOOST_CONCEPT_CHECK_MSVC_DWA2006429_HPP`，导致后者在
     MSVC 下被完全跳过。
- **决策**：在 `tools/export_policy.toml` 中以 `!defined(BOOST_MSVC)` 保护 general
  分支符号，并在 `#else` 分支导出 MSVC 下 `BOOST_CONCEPT_ASSERT` 实际使用的
  `boost::concepts::{check,require,require_}` 与 `boost::concepts::detail::constraint`。

### 4. `algorithm` 与 `math`：保护 `is_blank` 并消除 `differentiation::detail` 歧义（`280ae791`）

- **`algorithm`**：
  - **现象**：`boost::is_blank` 与 `boost::algorithm::is_blank` 在 MSVC 下未声明。
  - **原因**：`boost/algorithm/string/classification.hpp` 将二者置于 `#ifndef BOOST_NO_CXX11`
    内，而 `Boost.Config` 对 MSVC 定义了 `BOOST_NO_CXX11`。
  - **决策**：在 `tools/export_policy.toml` 添加 `!defined(BOOST_NO_CXX11)` 保护。
- **`math`**：
  - **现象**：`lanczos_smoothing.hpp`、`finite_difference.hpp`、`condition_numbers.hpp`
    及 `generated/exports/math.inc(1843-1849)` 报 `error C2872: 'detail': ambiguous symbol`
    （`boost::math::differentiation::detail` 与 `boost::math::differentiation::autodiff_v1::detail` 冲突）。
  - **原因**：`autodiff.hpp` 定义了 `inline namespace autodiff_v1 { namespace detail { ... } }`，
    与 `lanczos_smoothing.hpp` / `finite_difference.hpp` 的 `boost::math::differentiation::detail`
    落在同一模块 GMF 中；MSVC 对限定/非限定查找 `detail` 严格报歧义。
  - **决策**：
    - 在 `patches/math.patch` 中引入 `BOOST_MATH_DIFF_DETAIL_NS` 宏：非 MSVC 展开为
      `detail`（AST 与导出集合零变化），`BOOST_MSVC` 下展开为 `diff_detail`，应用于
      `lanczos_smoothing.hpp`、`finite_difference.hpp` 与 `condition_numbers.hpp`。
    - 在 `tools/export_policy.toml` 中以 `!defined(BOOST_MSVC)` 保护
      `boost::math::differentiation::detail` 下的 7 个内部 helper 导出，既满足 MSVC
      编译，又不丢失非 MSVC 的可达导出（`check_reachable.py` 通过）。
    - **否决方案**：直接改名 `autodiff_v1::detail`（涉及 68 个导出符号，且 `autodiff.hpp`
      内部多处引用 `differentiation::detail::fvar`）。

### 5. MSVC `/Zc:__cplusplus` 与 `units`（`060138bc`）

- **`/Zc:__cplusplus`（修复 `hana/traits.hpp`）**：
  - **现象**：`boost/hana/traits.hpp(74): error C2039: 'is_literal_type': is not a member of 'std'`。
  - **原因**：`hana/traits.hpp` 使用 `#if __cplusplus < 201703L` 保护 `std::is_literal_type`，
    而 MSVC 未传 `/Zc:__cplusplus` 时 `__cplusplus` 为 `199711L`，在 `/std:c++latest`
    下误入该分支并引用了 C++20 已移除的 trait。
  - **决策**：在 `mcpp.toml` 新增 `[target.'cfg(compiler = "msvc")'.build]`，设置
    `cxxflags = ["/Zc:__cplusplus"]`。
- **`units`**：
  - **现象**：`generated/exports/units.inc(823): error C2039: 'pascal': is not a member of 'boost::units::si'`。
  - **原因**：`boost/units/systems/si/pressure.hpp` 在 `BOOST_MSVC` 下定义
    `BOOST_UNITS_NO_PASCAL` 并省略 `pascal`。
  - **决策**：在 `tools/export_policy.toml` 为 `boost::units::si::pascal` 添加
    `!defined(BOOST_UNITS_NO_PASCAL)` 保护。

### 6. `uuid`、`convert`、`type_erasure` 与 `build.mcpp`（`boost.sort` 聚合冲突）

- **`uuid`**：
  - **现象**：`group B` 测试阶段构建 `src/uuid.cppm` 报
    `boost::uuids::detail::{load,store}_{big,little,native}_u128` 未声明。
  - **原因**：`boost/uuid/detail/endian.hpp` 将这 6 个 128 位辅助函数置于
    `#if defined(__SIZEOF_INT128__)` 内，原生 MSVC 不提供 `__uint128_t`。
  - **决策**：在 `tools/export_policy.toml` 为这 6 个符号添加 `defined(__SIZEOF_INT128__)` 保护。
- **`convert`**：
  - **现象**：`src/convert.cppm` 报 `boost::parameter::aux::{tag_if_lvalue_reference,tag_if_otherwise,tag_if_scalar}` 未声明。
  - **原因**：`boost/parameter/aux_/tag.hpp` 仅在
    `defined(BOOST_PARAMETER_CAN_USE_MP11) && !BOOST_WORKAROUND(BOOST_MSVC, >= 1910)`
    分支声明这 3 个辅助类型，MSVC 14.52 走 `BOOST_PARAMETER_HAS_PERFECT_FORWARDING` 分支。
  - **决策**：在 `tools/export_policy.toml` 按同一上游宏条件添加 `[[convert.guard]]`。
- **`type_erasure`（MSVC IFC 序列化 ICE）**：
  - **现象**：`src/type_erasure.cppm(28)` 触发 `fatal error C1001`（`msc1.cpp:1678`）。
  - **原因**：二分定位到最小复现仅需 `export namespace boost::type_erasure { using boost::type_erasure::any; }`。
    当 `BOOST_TYPE_ERASURE_SFINAE_FRIENDLY_CONSTRUCTORS` 开启时，`any<Concept, T>` 继承自
    `any_constructor_control<any_constructor_impl<Concept, T>>`，而 `any_constructor_impl`
    又继承自 `compute_bases<any<Concept, T>, Concept, T>::type`，形成相互 CRTP 环，
    触发原生 MSVC 14.52 写 `.ifc` 时的内部编译器错误。
  - **决策**：新增 `patches/type_erasure.patch`，在 `boost/type_erasure/detail/access.hpp`
    对 `BOOST_TYPE_ERASURE_SFINAE_FRIENDLY_CONSTRUCTORS` 增加 `!defined(BOOST_MSVC)`
    条件（回退至上游自带的直接 CRTP 基类实现，不影响 GCC 与 Clang/`clang-cl`）；在
    `tools/export_policy.toml` 以 `defined(BOOST_TYPE_ERASURE_SFINAE_FRIENDLY_CONSTRUCTORS)`
    保护该分支下的 13 个辅助符号。
- **`build.mcpp`（根模块 `:closure` 中的 `boost::sort` 函数/命名空间冲突）**：
  - **现象**：`boost_closure.cppm` 同时重导出 `boost.range`（导出函数 `boost::sort`）与
    `boost.sort`（打开命名空间 `boost::sort`）时，原生 MSVC 报
    `error C2757: 'boost::sort': a symbol with this name already exists and therefore this name cannot be used as a namespace name`。
  - **决策**：在 `build.mcpp` 中于 `_MSC_VER && !__clang__` 且 `range` feature 启用时，
    参照 GCC 的既有做法从根模块 `:closure` 中略过 `mcpplibs.mwrap.boost.sort` 并输出警告；
    直接 `import mcpplibs.mwrap.boost.sort;` 不受影响。

### 7. 原生 MSVC 测试套件适配（链接参数、`/bigobj`、内部链接与 IFC `friend`/概念缺陷）

全部 120 个库模块编译通过后，测试套件在原生 MSVC 暴露出 6 类问题并已一并修复：

1. **链接参数与 `/bigobj`（`mcpp.toml`）**：
   - `link.exe` 不接受 `-lws2_32` 等 GNU 风格参数（`LNK4044` 导致链接失败 `LNK2019`），而 `windows-llvm-msvc` 的 `clang++` 驱动仍需 `-l*`。最终在 `[target.windows.build]` 保留 `-l*`，并在 `[target.'cfg(compiler = "msvc")'.build]` 追加 `*.lib`（`link.exe` 忽略 `-l*` 后正常链接）。
   - 重模板测试（`tests/geometry/examples_algorithms.cpp`、`tests/math/examples_1.cpp`）超 COFF 节数上限（`C1128`），在 `[target.'cfg(compiler = "msvc")'.build].cxxflags` 补充 `/bigobj`。
2. **内部链接函数/常量提升（`bloom`、`sort`、`unordered`、`interprocess`、`serialization`、`accumulators` 补丁）**：
   - 原生 MSVC C++20 模块要求被导出模板引用的辅助函数/常量具备外部链接，否则报 `C2129` / `C7631` / `C2039` / `C2065`。
   - 将 `mm_testc_si128`（补 `BOOST_BLOOM_SSE2` guard）、`nbits32`/`nbits64`、`get_singleton_module` 从 `static inline` 改为 `inline`；将 `default_bucket_count`、`default_map_options` 改为 `BOOST_INLINE_CONSTEXPR`/`inline constexpr`；将 `boost::numeric::{min_assign,max_assign,fdiv,average,as_min,as_max,as_zero,as_one}` 从匿名命名空间移出并声明为 `inline`。
3. **MSVC IFC `friend` 丢失（`asio.patch`、`url.patch`）**：
   - 原生 MSVC 14.52 反序列化 `.ifc` 时丢失 GMF 类上的 `friend` 授权：
     - `boost::asio` 的 5 个执行器头文件（`io_context.hpp`、`thread_pool.hpp`、`system_executor.hpp`、`inline_executor.hpp`、`inline_or_executor.hpp`）将 `query`/`require` 置于 `private:` 并通过 `friend struct asio_*_fn::impl` 授权，导致 `query_member`/`require_member` 全部失效（影响 20 个 asio/beast/cobalt/mqtt5 测试）。在 `BOOST_ASIO_MSVC` 下保持其为 `public:`（与 `GENERATING_DOCUMENTATION` 一致）。
     - `boost::urls::{url_view_base,url_base,static_url_base}` 的析构函数为 `private:` + `friend class Derived`，导致 `~url_view()` 被判为 deleted（`C2280`/`C2282`）；改为 `protected:`。
4. **MSVC IFC `concept` 丢 `const`（`url.patch`）**：
   - `boost::urls::grammar::Rule` 的 `requires (T t, char const*& it, char const* end)` 经 `.ifc` 反序列化后丢失 `const`（变成 `char*`），导致全部 `grammar::parse`/`squelch`/`tuple_rule` 约束失败。在 `BOOST_MSVC` 下改为 `concept Rule = is_rule<T>::value;`。
5. **`property_tree` 补齐 `multi_index` 依赖**：
   - `tests/property_tree.cpp` 需经 ADL 找到 `boost::multi_index::detail::operator==`；在 `tools/export_policy.toml` 新增 `[property_tree.deps] add = ["multi_index"]` 并在 `src/property_tree.cppm` 补充 `export import`。
6. **`openmethod` 与 `statechart` 测试**：
   - `patches/openmethod.patch` 在 `boost/openmethod/core.hpp` 使用 `std::decay_t<decltype(Fn)>` 以在 MSVC 14.52 匹配函数指针偏特化。
   - `tests/statechart.cpp` 将 `#include <boost/mpl/list.hpp>` 移至 `import` 之前，消除默认模板实参重定义（`C2572`）。

### 8. 全量测试收尾、子项目与示例适配（`55e9a905` → `817035cc`）

1. **Asio `proxy`/`static_proxy` SFINAE 绕过（`patches/asio.patch`，修复全部 21 个 asio/beast/cobalt/mqtt5 测试）**：
   - 仅开放执行器 `require`/`query` 为 `public:` 后，`require_member<Ex, Prop>::is_valid` 已为 `1`，但 `can_require`、`can_query` 与 `is_convertible<Ex, any_io_executor>` 仍为 `0`。
   - 经 MSVC 探针定位：`require.hpp`、`query.hpp`、`prefer.hpp`、`require_concept.hpp` 及 `execution/*.hpp` 中的嵌套 `proxy<T>::type` / `static_proxy<T>::type` 包装结构体在 `.ifc` 反序列化后触发表达式 SFINAE 失效。
   - **决策**：在 `BOOST_ASIO_MSVC` 下跳过 `proxy`/`static_proxy` 包装，走上游已有的 `typedef T type;` 分支（与 `public:` 成员配合语义等价）。
2. **命名空间作用域非 `inline` `constexpr`/`static const` 提升（修复 33 个 `LNK2001` 与 `rtree/interprocess` 运行时异常）**：
   - 原生 MSVC C++20 模块中，导入模板若引用 GMF 头文件里具有内部链接的命名空间常量或查表数组，消费者 `.obj` 会生成外部符号引用导致 `LNK2001`；动态初始化的 `static` 变量在消费者侧甚至未初始化（导致 `interprocess` 的 `RegOpenKeyEx(hkey_local_machine, ...)` 失败并抛 `library_error`）。
   - **决策**：统一提升为 `inline` / `BOOST_INLINE_CONSTEXPR`（`winapi/handles.hpp` 与 `win32_api.hpp` 的指针句柄常量用 `inline const`），并同步更新 `tools/apply_patches.py`、`tools/export_policy.toml`（为 `boost::interprocess::winapi::{hkey_local_machine,invalid_handle_value,key_query_value}` 补齐 `defined(_WIN32)` 守卫）与 `generated/exports/*.inc`：
     - 新增补丁：`patches/charconv.patch`、`patches/decimal.patch`（含 `int128` 的 `BOOST_DECIMAL_DETAIL_INT128_INLINE_CONSTEXPR`）、`patches/histogram.patch`、`patches/move.patch`、`patches/winapi.patch`。
     - 补充已有补丁：`patches/system.patch`（`default_location`）、`patches/json.patch`（`literal_strings`/`literal_sizes`）、`patches/math.patch`（`lambert_w_lookup::*`）、`patches/mqtt5.patch`（`reason_codes::*`、encoder 定义与 `detail::*`）、`patches/sort.patch`（`tmsb`）、`patches/url.patch`（`detail::*` 字符集与规则，修正 `encode.hpp` 重复 `constexpr`）、`patches/interprocess.patch`（`win32_api.hpp` 三个动态初始化 `static` 变量）。
3. **URL 循环 IFC 反序列化与 `RangeRule` 概念（`patches/url.patch`，修复 4 个 url 测试）**：
   - 将 `url_view_base` 的构造函数与成员数据设为 `protected:`，修复 `url::url()` 被判为 deleted（`C2280`）。
   - `url_view_base::shared_impl` 继承自 `url_view`（而 `url_view` 又继承自 `url_view_base`），导致 MSVC IFC 反序列化 `result<url_view, error_code>` 时报 `C2504: 'boost::urls::url_view': base class undefined`；将其移出为非嵌套的 `detail::url_view_shared_impl`。
   - `boost::urls::grammar::RangeRule` 存在与 `Rule` 相同的 `char const*&` 丢 `const` 问题，在 `BOOST_MSVC` 下委托给 `is_range_rule<T>::value`。
4. **Accumulators 守卫收窄（`patches/accumulators.patch`，修复 GCC 16.1 ICE 与 MSVC `C7631`）**：
   - 此前无条件将 `functional.hpp`/`functional_fwd.hpp` 中的单例引用改为 `extern` + `inline` 触发了 GCC 16.1 段错误 ICE；改为仅在 `#if defined(BOOST_MSVC)` 下使用 `inline` 引用（覆盖全部一元、二元及尾部算子宏），GCC/Clang 保持原匿名命名空间。
5. **Serialization `BOOST_DLLEXPORT` 与 `tests/dll` 子项目（`patches/serialization.patch`）**：
   - `tests/dll` 构建共享 `boost.dll` 时，此前 `force_include.hpp` 仅在 Clang 上清空了 `BOOST_DLLEXPORT`，导致原生 `cl.exe` 仍在静态构建的 serialization 对象中发射 `__declspec(dllexport)`，从而令 `mcpp` 跳过自动导出 `.def`，`boost::filesystem::*` 全部未导出（`LNK2019`）。
   - **决策**：参照 `codecvt_null.hpp`，将原生 MSVC 的 `BOOST_DLLEXPORT` 限定在 `defined(BOOST_ALL_DYN_LINK) || defined(BOOST_SERIALIZATION_DYN_LINK)` 下。
6. **测试与示例工作流适配**：
   - `tests/describe/include_examples.cpp`：在原生 MSVC 下对齐 `pm_to_string` 跳过 `pair<int, float>::second` 的预期输出（并将 `#if` 移出 `CHECK(...)` 宏参数）。
   - `tests/test/included/example/test_case_template_example.cpp`：在 `ex_harness::normalize` 中将 MSVC 的 `boost__mpl__integral_c` 归一化为 `mpl___integral_c`。
   - `tests/beast/examples_websocket.cpp`：将 `advanced_server` 中 `ex_http_get(...) + ex_ws_exchange(...)` 拆分为顺序语句，消除 MSVC 右到左求值顺序导致的输出顺序反转。
   - `.github/workflows/tests.yml`：`examples` 任务的 `git-dep` 步骤在 `toolchain == msvc@system` 且目标标签为早于 MSVC 适配的 `mwrap-1.92.0` 时跳过（后续发布新标签后将自动启用）。

## 验收结果

- PR #16（commit `817035cc`）全部 **23 / 23 项 CI 检查通过**（6 个宿主平台的 Group A/B 库构建与全量 417 个测试、`tests/dll` 与 `tests/test/utf` 子项目、6 平台 `examples` 与模板烟雾测试、`Verify Generation Scripts`、`Check Documents`、`example coverage`）。

## 本地验证

每轮修改均已在本地通过：

- `uv run --project tools --locked python -m unittest discover -s tests`（114 tests OK）
- `uv run --project tools --locked python tools/gen_features.py --check`
- `uv run --project tools --locked python tools/apply_patches.py`
- `uv run --project tools --locked python tools/ci/check_reachable.py --base origin/main`
- `python3 tools/doc-tools/check_docs.py`
