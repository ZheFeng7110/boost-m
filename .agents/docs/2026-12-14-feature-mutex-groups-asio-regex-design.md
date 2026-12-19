---
subject: features
status: active
---

# 门控互斥特性组（`[feature-mutex-groups.*]`）在 `asio` 与 `regex` 上的封装设计、实测与遗留问题

来源：Draft PR #19（分支 `test/feature-mutex-groups`），配合上游 `mcpp` 互斥特性组提案
`mcpp-community/mcpp#1071`（PR `mcpp-community/mcpp#1092`，SPEC-004 §8.3）在 `boost-m`
上以 `asio` 和 `regex` 为代表库验证封装效果，并作为后续在 PR #19 内继续完善这两个库
可选后端开发的设计与问题基线。

## 1. 背景与动机

`boost-m` 将 117+ 个 Boost 库聚合在单一包 `mcpplibs.mwrap.boost` 中。此前 `mcpp` 的
`[features]` 仅支持可加性并集模型，导致库内互斥后端存在两类限制（见旧记录
[`2026-09-21-feature-macro-profiles.md`](2026-09-21-feature-macro-profiles.md)）：

1. 必须在 `build.mcpp` 里配合 `generated/meta/profiles.lst` 手工检查同轴冲突，且无法在
   依赖解析阶段阻止未选中默认后端的 `[feature-deps]` 进入依赖图和 `mcpp.lock`。
2. 缺乏菱形依赖下的结构化冲突诊断与根工程仲裁通道（`override = true` / `[decisions]`）。

`mcpp` 新增的门控互斥特性组 `[feature-mutex-groups.<gate>.<group>]` 允许在 `boost-m`
中按库门控声明互斥后端：当父库 feature 未激活时整组休眠（零额外依赖）；父库激活时
自动回落到 `default`，单一消费者请求可干净替换默认值而不拉取未用依赖，多消费者冲突
由根仲裁。

## 2. 本次改动清单（commit `18b883bc`）

### 2.1 清单与生成器

- [`tools/gen_features.py`](../../tools/gen_features.py) / [`mcpp.toml`](../../mcpp.toml)：
  新增 `MUTEX_GROUP_FEATURES` 与 `MUTEX_GROUPS`，自动生成到 `# -- <gen-features>` 区块内
  （`python3 tools/gen_features.py --check` 保持通过）：
  - **`asio` 门控互斥组 `[feature-mutex-groups.asio.backend]`**：
    - `members = ["backend-asio-openssl", "backend-asio-wolfssl"]`
    - `default = "backend-asio-openssl"`
    - `backend-asio-openssl`：定义 `BOOST_MWRAP_ASIO_SSL_OPENSSL`，`[feature-deps.backend-asio-openssl]`
      拉取 `compat.openssl = "3.5.9"`。
    - `backend-asio-wolfssl`：定义 `BOOST_MWRAP_ASIO_SSL_WOLFSSL`、`BOOST_ASIO_USE_WOLFSSL`，
      `[feature-deps.backend-asio-wolfssl]` 拉取 `compat.wolfssl = "5.9.4"`。
    - 命名延续 `backend-<lib>-<impl>`，兼容消费侧 `backend = "asio-wolfssl"` 语法糖。
  - **`regex` 门控互斥组 `[feature-mutex-groups.regex.backend]`**：
    - `members = ["backend-regex-none", "backend-regex-icu"]`
    - `default = "backend-regex-none"`
    - `backend-regex-none`：无额外宏与依赖。
    - `backend-regex-icu`：定义 `BOOST_HAS_ICU`，通过
      `[target.'cfg(os = "linux")'.feature-xlings.backend-regex-icu]` 按需拉取 `"xim:icu" = "78.3"`。
    - 命名与 `asio` 统一为 `backend-<lib>-<impl>`，兼容消费侧 `backend = "regex-icu"` 语法糖。

### 2.2 构建程序与模块门面

- [`build.mcpp`](../../build.mcpp)：当 `mcpp::has_feature("backend-regex-icu")` 为真时，查询
  `mcpp::xpkg_dir("xim", "icu")`，注入 `include`、`lib` 搜索路径、`runtime_search_dir`
  以及 `icui18n` / `icuuc` / `icudata`；若未供给则报错退出（不静默降级）。
- [`src/asio.cppm`](../../src/asio.cppm)：
  - `MCPP_FEATURE_BACKEND_ASIO_OPENSSL`：在 GMF 中 `#include <boost/asio/ssl.hpp>` 与
    `<openssl/crypto.h>`，补全 `boost::asio::ssl` 导出（`context_base`、
    `host_name_verification`、`verify_context`、`verify_mode` 及 `ssl::error`），并导出
    `mcpplibs::mwrap::boost_asio_ssl::{backend_name, runtime_version}` 探针。
  - `MCPP_FEATURE_BACKEND_ASIO_WOLFSSL`：受限于当前索引中 `compat.wolfssl@5.9.4` 缺少
    `WOLFSSL_ASIO` / OpenSSL 兼容层（见 §4.1），暂在 GMF 中 `#include <wolfssl/ssl.h>`
    并通过 `wolfSSL_lib_version()` 验证真实编译、链接与符号隔离。
- [`src/regex.cppm`](../../src/regex.cppm)：
  - `MCPP_FEATURE_BACKEND_REGEX_ICU`：在 GMF 中 `#include <boost/regex/icu.hpp>`，导出
    `boost::u32regex`、`boost::icu_regex_traits`、`boost::make_u32regex`、
    `boost::u32regex_{match,search,replace}`、`boost::u32regex_{iterator,token_iterator}`
    等实体，以及 `mcpplibs::mwrap::boost_regex_icu::enabled` 常量。

### 2.3 消费者验证矩阵

在 `examples/mutex-groups/` 下新增 9 个独立消费者工程（不挂入 `examples/mcpp.toml` 与根
`[test] discover`），覆盖默认回落、单消费者覆盖、传递门控、门控拒绝、菱形冲突与根仲裁：

- [`examples/mutex-groups/asio-default/mcpp.toml`](../../examples/mutex-groups/asio-default/mcpp.toml)
- [`examples/mutex-groups/asio-wolfssl/mcpp.toml`](../../examples/mutex-groups/asio-wolfssl/mcpp.toml)
- [`examples/mutex-groups/regex-default/mcpp.toml`](../../examples/mutex-groups/regex-default/mcpp.toml)
- [`examples/mutex-groups/regex-icu/mcpp.toml`](../../examples/mutex-groups/regex-icu/mcpp.toml)
- [`examples/mutex-groups/transitive-gate/mcpp.toml`](../../examples/mutex-groups/transitive-gate/mcpp.toml)
- [`examples/mutex-groups/gate-refusal/mcpp.toml`](../../examples/mutex-groups/gate-refusal/mcpp.toml)
- [`examples/mutex-groups/diamond/app-conflict/mcpp.toml`](../../examples/mutex-groups/diamond/app-conflict/mcpp.toml)
- [`examples/mutex-groups/diamond/app-override/mcpp.toml`](../../examples/mutex-groups/diamond/app-override/mcpp.toml)
- [`examples/mutex-groups/diamond/app-decisions/mcpp.toml`](../../examples/mutex-groups/diamond/app-decisions/mcpp.toml)

## 3. 实测记录（Linux x86_64, `gcc@16.1.0`）

| 场景 | 依赖与互斥组解析 | 编译与运行验证 |
|---|---|---|
| `--features optional` | `asio.backend` 与 `regex.backend` 均为 `dormant`，零 TLS / ICU 依赖 | 通过 |
| `asio-default` | `asio.backend → backend-asio-openssl (default)`；`mcpp.lock` 仅含 `compat.openssl 3.5.9`；`asio` 经 `date-time → numeric → range → regex` 传递唤醒 `regex.backend → backend-regex-none (default)` | 运行通过，`boost::asio::ssl::context(tls_client)` 构造成功，`OpenSSL 3.5.9` |
| `asio-wolfssl` (`backend = "asio-wolfssl"`) | `asio.backend → backend-asio-wolfssl (request)`；`mcpp.lock` 仅含 `compat.wolfssl 5.9.4`，`compat.openssl` 未进入图与锁 | 运行通过，`wolfSSL 5.9.4`；`nm` 确认仅有 `wolfSSL_lib_version`，无 OpenSSL 符号 |
| `transitive-gate` (`beast + backend-asio-wolfssl`) | `beast` 传递蕴含 `asio` 打开门控；仅拉取 `compat.wolfssl 5.9.4` | 运行通过，`wolfSSL 5.9.4` |
| `regex-default` | `asio.backend: dormant`，`regex.backend: backend-regex-none (default)`，未拉取 `xim:icu` | 运行通过，`readelf -d` 无 `libicu*` |
| `regex-icu` (`backend = "regex-icu"`) | `regex.backend: backend-regex-icu (request)`，自动供给 `xim:icu@78.3` | 运行通过，`boost::make_u32regex("\\p{Lo}+")` 匹配并替换 UTF-8 中文 `"世界"` |
| `gate-refusal` (`optional + backend-asio-wolfssl`) | 拒绝 `[feature-mutex-group-gate]`（文本与 `--format json` 完整） | exit 2（符合预期） |
| `diamond/app-conflict` | 一次拒绝 `[feature-mutex-group-conflict]`，同时列出 `asio.backend` 与 `regex.backend` 请求表及组合 `override` 修复行 | exit 2（符合预期） |
| `diamond/app-override` (`wolfssl + backend-regex-icu`) | 输出两条 `decision` note，`mcpp.lock` 仅含 `compat.wolfssl 5.9.4` | 运行通过，`ssl=wolfssl icu=true matched='仲裁'` |
| `diamond/app-decisions` (`[decisions]` 裁定 `openssl + backend-regex-none`) | 输出两条 `decision` note，`mcpp.lock` 仅含 `compat.openssl 3.5.9` | 修复 `mcpp#1092` commit `f88d7d1b` 后运行通过且 `readelf -d` 确认无 `libicu*` 泄漏 |

注：`diamond/app-decisions` 首次实测暴露出 `mcpp` 依赖 `build.mcpp` 读取未仲裁 `aggregatedRequest`
的缺陷（被覆盖的 `use-icu` 仍触发 `build.mcpp` 注入 `-licui18n -licuuc -licudata`），该缺陷
已在 `mcpp-community/mcpp#1092`（commit `f88d7d1b`）中修复并回归验证通过。

## 4. 已知问题与后续开发项（PR #19 内继续推进）

### 4.1 `compat.wolfssl@5.9.4` 尚不能直接编译 `<boost/asio/ssl.hpp>`

Boost.Asio 在 `BOOST_ASIO_USE_WOLFSSL` 下通过 wolfSSL 的 OpenSSL 兼容层工作（`boost/asio/ssl/detail/openssl_types.hpp`
先包含 `<wolfssl/options.h>`，再包含 `<openssl/conf.h>`、`<openssl/ssl.h>` 等），而当前
`mcpp-index` 的 `compat.wolfssl@5.9.4` 存在两处缺口（已用 `g++ -std=c++23 -fsyntax-only` 实测确认）：

1. `include_dirs = { "*", "mcpp_generated" }` 未包含 `*/wolfssl`，导致
   `fatal error: openssl/conf.h: No such file or directory`。
2. 即使手工补充 `-I.../wolfssl`，其生成的 `mcpp_generated/wolfssl/options.h` 与静态归档未开启
   `WOLFSSL_ASIO` / `OPENSSL_EXTRA` / `OPENSSL_ALL`（对应上游 wolfSSL `CMakeLists.txt` 的
   `WOLFSSL_ASIO` 选项），导致
   `boost/asio/ssl/context_base.hpp:140: error: 'SSL_OP_ALL' was not declared in this scope`。

**2026-12-19 跟进**：

- [mcpp-index#1084](https://github.com/mcpplibs/mcpp-index/pull/1084) 为 `compat.wolfssl@5.9.4`
  增加可选的 `asio` feature，对照上游 CMake `WOLFSSL_ASIO` 配置启用 OpenSSL 兼容层、OCSP、
  加密私钥、MD5 和 DES3，按 feature 编译 `md5.c` / `des3.c`，通过同一份条件 `options.h`
  保持库与消费者配置一致。Linux 上默认配置和 Asio 配置的消费者测试均通过。
- 当前 mcpp 不支持 feature 内的 `include_dirs`，全局暴露 `*/wolfssl` 可能遮蔽其他依赖的
  OpenSSL 头文件。已在 [mcpp#1106](https://github.com/mcpp-community/mcpp/issues/1106) 请求支持
  同一包内按 feature 暴露的头文件目录。
- `boost-m` 将 `[feature-deps.backend-asio-wolfssl]` 改为
  `compat.wolfssl = { version = "5.9.4", features = ["asio"] }`。
  [`patches/asio.patch`](../../patches/asio.patch) 在 `BOOST_ASIO_USE_WOLFSSL` 下直接包含
  `<wolfssl/openssl/...>`，待 mcpp 支持并且索引配置采用 feature-gated include dirs 后移除该 hunk。
  [`src/asio.cppm`](../../src/asio.cppm) 的两个 TLS 后端共用 SSL 头文件和模块导出，并导出
  验证模式常量。使用候选本地索引和 GCC 16.1.0 的 `asio-wolfssl` 模块消费者已完成真实 TLS
  loopback 握手与数据传输，`nm` 确认存在 wolfSSL 的静态 TLS 符号，`readelf -d` 无 OpenSSL 动态库。

### 4.2 `xim:icu@78.3` 的动静 C++ 运行时混链与跨平台覆盖

- **运行时符号重叠告警**：`xim:icu@78.3` 仅提供动态库 `libicui18n.so` / `libicuuc.so` /
  `libicudata.so`，且其 `DT_NEEDED` 依赖 `libstdc++.so.6`。在 Linux 默认 `gcc@16.1.0` 静态链接
  `libstdc++.a` 下，`mcpp` 的链接检查会报告 `788 symbols ... Also provided by libstdc++.so.6.0.34`。
- **平台覆盖受限**：`xim:icu` 目前仅支持 Linux（`x86_64`、`aarch64`），macOS 与 Windows 尚未配置
  ICU 依赖来源，因此在非 Linux 平台上开启 `backend-regex-icu` 时 `build.mcpp` 会因 `xpkg_dir("xim", "icu")`
  为空而报错退出。

**后续行动**：在 `mcpp-index` 引入跨平台静态 `compat.icu` 库包（改由 `[feature-deps.backend-regex-icu]`
直接依赖，消除 `build.mcpp` 硬编码链接逻辑与动静 `libstdc++` 混链告警），或在各平台补齐
ICU 载荷并与动态 C++ runtime 策略对齐。

### 4.3 `tools/gen_exports.py --check` 与条件门面一致性

当前 [`src/asio.cppm`](../../src/asio.cppm) 与 [`src/regex.cppm`](../../src/regex.cppm) 中的
`#if defined(MCPP_FEATURE_...)` GMF `#include` 与 `export namespace` 块为手写验证形态，尚未纳入
`tools/export_policy.toml` 与 `tools/gen_exports.py` 的门面校验规则。

**后续行动**：在 PR #19 转为正式可合入状态前，为 `gen_exports.py` / `export_policy.toml` 增加
条件门面（feature-gated includes / exports）声明与校验支持，确保 `gen_exports.py --check`、
可达导出检查及 `asio` / `regex` 模块测试（含 SSL 握手与 ICU Unicode 测试）全部纳入 CI。

### 4.4 特性命名作用域与历史 `log-dump` profile 统一

- **ICU 特性命名（已完成）**：已统一为 `backend-regex-none` / `backend-regex-icu`（互斥组
  `[feature-mutex-groups.regex.backend]`），与 `asio` 的 `backend-<lib>-<impl>` 风格保持一致，
  避免后续接入 `boost.locale` 等其他 ICU 消费库时的命名冲突。
- **`asio` 无 SSL 需求场景**：当前 `asio` 激活时默认启用 `backend-asio-openssl`，导致所有
  `asio`（以及 `beast`、`cobalt`、`process`、`mqtt5`）消费者在未显式选择时都会拉取
  `compat.openssl`。正式方案需评估是否引入第三成员 `backend-asio-none`（或将 SSL 拆为独立
  `asio-ssl` gate，再由 `asio-ssl` 门控 `openssl` / `wolfssl`），以免纯 TCP / 定时器用户
  被动编译并链接 OpenSSL。
- **`log-dump` profile 迁移**：待上游 `mcpp` 合入并发布后，可将现有 `backend-log-avx2` /
  `backend-log-ssse3` 的互斥检查从 `generated/meta/profiles.lst` + `build.mcpp` 迁移为
  `[feature-mutex-groups.log.dump]`（optional 组），减少 `build.mcpp` 中的手工校验逻辑。

### 4.5 上游 `mcpp` 版本依赖与 CI 门禁

- 本分支依赖 `mcpp-community/mcpp#1092` 提供的 `[feature-mutex-groups.*]` 及 `build.mcpp`
  解析结果传递修复。
- 当前 `boost-m` CI 使用已发布的 `mcpp` 版本（早于 `#1092`），因此 PR #19 需保持 Draft，待包含
  `#1092` 的 `mcpp` 版本发布并升级 `.xlings.json` / CI pin 后，再补充 `asio` SSL 与 `regex`
  ICU 的正式测试并转为 Ready for review。

## 5. 2026-12-19 正式接入

- `mcpp v2026.12.18.1` 正式发布门控互斥特性组与根仲裁支持。仓库 `.xlings.json`、CI
  `MCPP_VERSION`、使用指南同步升级，`[package] mcpp = ">=2026.12.18.1"` 声明最低引擎版本。
  保留 `asio.backend` 默认 OpenSSL、`regex.backend` 默认无 ICU 的设计。
- `tools/export_policy.toml` 记录 SSL 与 ICU 的条件 GMF 头文件及额外导出，生成器校验头文件的
  `#if` 条件并生成条件导出。`gen_exports.py --check`、`gen_features.py --check`、可达导出检查通过。
- `tools/ci/test_mutex_groups.py` 把九个消费者示例正式纳入 CI，检查解析结果、门控与冲突的拒绝诊断、
  TLS 依赖图及锁文件、ICU ELF 动态依赖和实际运行。Linux x86_64 GCC 运行完整矩阵，其余 CI 组合运行默认后端。
- Linux GCC 16.1.0 上使用发布版 mcpp 验证了全部九个场景，其中 wolfSSL 相关三项使用
  `mcpp-index#1084` 的候选本地索引。`#1084` 尚未合入，公开索引的 wolfSSL 后端 CI 依赖该 PR 发布。
  Linux LLVM 23.1.3 的两个默认后端示例也通过。Linux GCC 下原有 Asio 与 Regex 测试共
  17 个程序全部通过。
- ICU 示例根工程使用 `cxx_runtime = "toolchain-coupled"` 与 ICU 共享 libstdc++，实测消除了 §4.2
  的运行时符号重叠告警；ICU 载荷仍限兼容该动态库的 Linux 目标。后续跨平台静态 ICU 包仍是独立工作。

## 6. 无 TLS 默认后端与 Log dump 迁移

- `asio.backend` 增加 `backend-asio-none` 并设为默认成员。该成员无额外宏、依赖或
  SSL 实现，普通 Asio 消费者无需引入 OpenSSL 或 wolfSSL。TLS 消费者显式选择
  `backend-asio-openssl` 或 `backend-asio-wolfssl`。原 OpenSSL 默认消费者示例迁移为
  `asio-openssl`，`asio-default` 验证无 TLS 依赖及普通 Asio 操作。
- `backend-log-avx2` 和 `backend-log-ssse3` 迁入可选的
  `[feature-mutex-groups.log.dump]`。只启用 `log` 时仍使用基础 dump 实现。
  消费者需显式或传递启用 `log`，例如 `features = ["log"], backend = "log-avx2"`。
  两个成员仍使用原有宏、专属源文件及逐 TU 编译选项。
- 删除 `generated/meta/profiles.lst` 及 `build.mcpp` 中的手工互斥检查，由 mcpp
  在解析阶段处理门控、冲突与根仲裁。构建程序保留 x86_64 架构限制。
