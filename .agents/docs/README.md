# 设计记录

<!-- 本文件由 tools/doc-tools/gen_index.py 生成，不要手工编辑；CI 检查它与记录一致。 -->

本目录保存每次改动的理由：调研了什么、测到了什么、决定了什么、否决了什么。
一篇记录描述的是它写成的那一刻，**落地后不再修改**，因此这里的内容都不是对
现状的陈述；现状见 [docs/](../../docs/)。

## 规则

- 文件名为 `YYYY-MM-DD-<slug>.md`，slug 只用小写字母、数字、`.` 与 `-`；
  建议按性质以 `-design`、`-plan` 或 `-analysis` 结尾。
- 2026-11-08 及以后的记录必须以 front matter 开头（更早的记录不补）：

  ```yaml
  ---
  subject: generator                  # 简短、可复用的主题词
  status: active                      # active | landed | superseded | abandoned
  superseded_by: 2026-12-01-....md    # 仅 status 为 superseded 时，写文件名
  ---
  ```

- 落地后只允许修改 front matter 的 `status` / `superseded_by`，以及由脚本完成的
  路径修正。结论变了就写一篇新记录，并把旧记录标为 `superseded`。
- **不删除记录。** 往年且不处于 `active` 的记录由
  `tools/doc-tools/archive_records.py` 移入 `archive/<YYYY>/`，引用随之改写。
- `todos/` 放尚未完成的工作项，它们不是决定的记录。
- 移动或改名用 `tools/doc-tools/move_record.py`，它同时改写仓库中对该文件的引用。

共 38 篇记录（其中 0 篇已归档），1 项待办。

## 进行中

- [规范文档：`docs/specs/`、`BOOST-M-SPEC-NNN` 编号与 `check_docs.py` 第 9 项](2026-12-26-specs-design.md) — active
- [CI 缓存瘦身、键稳定性与根测试编译期分片设计记录](2026-12-25-ci-cache-optimization-and-test-sharding-design.md) — active
- [门控互斥特性组（`[feature-mutex-groups.*]`）在 `asio` 与 `regex` 上的封装设计、实测与遗留问题](2026-12-14-feature-mutex-groups-asio-regex-design.md) — active
- [PR #5 第二轮评审的 [nit] 修复：覆盖率按测试程序列出的用例核对](2026-11-21-pr5-review-nits-design.md) — active
- [doctest 测试接入 mtest 协议：改用上游适配器 `mcpplibs.mtest.doctest`](2026-11-21-mtest-doctest-adapter-design.md) — active
- [子工程复用根工程的构建产物，mcpp 升级到 2026.11.20.1](2026-11-20-sub-project-build-reuse-design.md) — active
- [模块测试加固的发现复盘：封装层缺陷与上游 Boost 问题（对照 1.93.0.beta1）](2026-11-12-module-tests-findings-and-upstream-bugs-analysis.md) — active

## 按主题

只列出声明了 subject 的记录。

### ci

- [CI 缓存瘦身、键稳定性与根测试编译期分片设计记录](2026-12-25-ci-cache-optimization-and-test-sharding-design.md) — active
- [Linux ARM64 LLVM（`llvm@23.1.3`）CI 腿接入与 `random_search` 竞态修复记录](2026-12-07-linux-arm64-llvm-ci-design.md) — landed
- [Windows 原生 MSVC（`msvc@system`）CI 适配记录](2026-12-04-windows-msvc-ci-adaptations-design.md) — landed

### docs

- [规范文档：`docs/specs/`、`BOOST-M-SPEC-NNN` 编号与 `check_docs.py` 第 9 项](2026-12-26-specs-design.md) — active
- [设计记录的管理：只增不删、按年归档、生成的索引与 `tools/doc-tools/`](2026-11-08-design-records-management-design.md) — landed

### features

- [门控互斥特性组（`[feature-mutex-groups.*]`）在 `asio` 与 `regex` 上的封装设计、实测与遗留问题](2026-12-14-feature-mutex-groups-asio-regex-design.md) — active

### generator

- [根清单改为由 `mcpp/` 模板完整生成：`##@include`、手写后端片段与 CI 漂移检查](2026-12-26-manifest-generation-design.md) — landed
- [可达导出集合检查与 issue #2 剩余名称的处理](2026-11-29-reachable-exports-design.md) — landed
- [不跟随的 using 指令必须声明：策略 `skip-directive`](2026-11-28-skip-directive-design.md) — landed
- [`boost::dll::fs` 跟随 `boost::filesystem`：策略 `republish`](2026-11-28-dll-fs-republish-design.md) — landed

### tests

- [PR #5 第二轮评审的 [nit] 修复：覆盖率按测试程序列出的用例核对](2026-11-21-pr5-review-nits-design.md) — active
- [doctest 测试接入 mtest 协议：改用上游适配器 `mcpplibs.mtest.doctest`](2026-11-21-mtest-doctest-adapter-design.md) — active
- [子工程复用根工程的构建产物，mcpp 升级到 2026.11.20.1](2026-11-20-sub-project-build-reuse-design.md) — active
- [windows-llvm-msvc 上的进程崩溃：两个 clang 模块缺陷](2026-11-18-windows-msvc-module-crashes-analysis.md) — landed
- [示例移植脚本进入 `tools/port_tests/`：升级 Boost 时重跑上游测试的移植](2026-11-18-port-tests-tools-design.md) — landed
- [模块测试加固的发现复盘：封装层缺陷与上游 Boost 问题（对照 1.93.0.beta1）](2026-11-12-module-tests-findings-and-upstream-bugs-analysis.md) — active
- [模块封装层测试加固：常用 34 个库的示例覆盖与自定义类型套件](2026-11-09-module-test-hardening-design.md) — landed

### upstream-modules

- [上游已提供模块的库：直接使用 `boost.<lib>`，撤掉 mwrap 门面](2026-11-07-upstream-boost-modules.md) — abandoned

## 按日期

### 2026-12

- [规范文档：`docs/specs/`、`BOOST-M-SPEC-NNN` 编号与 `check_docs.py` 第 9 项](2026-12-26-specs-design.md) — active
- [根清单改为由 `mcpp/` 模板完整生成：`##@include`、手写后端片段与 CI 漂移检查](2026-12-26-manifest-generation-design.md) — landed
- [CI 缓存瘦身、键稳定性与根测试编译期分片设计记录](2026-12-25-ci-cache-optimization-and-test-sharding-design.md) — active
- [门控互斥特性组（`[feature-mutex-groups.*]`）在 `asio` 与 `regex` 上的封装设计、实测与遗留问题](2026-12-14-feature-mutex-groups-asio-regex-design.md) — active
- [Linux ARM64 LLVM（`llvm@23.1.3`）CI 腿接入与 `random_search` 竞态修复记录](2026-12-07-linux-arm64-llvm-ci-design.md) — landed
- [Windows 原生 MSVC（`msvc@system`）CI 适配记录](2026-12-04-windows-msvc-ci-adaptations-design.md) — landed

### 2026-11

- [可达导出集合检查与 issue #2 剩余名称的处理](2026-11-29-reachable-exports-design.md) — landed
- [不跟随的 using 指令必须声明：策略 `skip-directive`](2026-11-28-skip-directive-design.md) — landed
- [`boost::dll::fs` 跟随 `boost::filesystem`：策略 `republish`](2026-11-28-dll-fs-republish-design.md) — landed
- [PR #5 第二轮评审的 [nit] 修复：覆盖率按测试程序列出的用例核对](2026-11-21-pr5-review-nits-design.md) — active
- [doctest 测试接入 mtest 协议：改用上游适配器 `mcpplibs.mtest.doctest`](2026-11-21-mtest-doctest-adapter-design.md) — active
- [子工程复用根工程的构建产物，mcpp 升级到 2026.11.20.1](2026-11-20-sub-project-build-reuse-design.md) — active
- [windows-llvm-msvc 上的进程崩溃：两个 clang 模块缺陷](2026-11-18-windows-msvc-module-crashes-analysis.md) — landed
- [示例移植脚本进入 `tools/port_tests/`：升级 Boost 时重跑上游测试的移植](2026-11-18-port-tests-tools-design.md) — landed
- [模块测试加固的发现复盘：封装层缺陷与上游 Boost 问题（对照 1.93.0.beta1）](2026-11-12-module-tests-findings-and-upstream-bugs-analysis.md) — active
- [模块封装层测试加固：常用 34 个库的示例覆盖与自定义类型套件](2026-11-09-module-test-hardening-design.md) — landed
- [设计记录的管理：只增不删、按年归档、生成的索引与 `tools/doc-tools/`](2026-11-08-design-records-management-design.md) — landed
- [上游已提供模块的库：直接使用 `boost.<lib>`，撤掉 mwrap 门面](2026-11-07-upstream-boost-modules.md) — abandoned
- [封装层生成原理改造：clang JSON AST + 声明式策略 + `--check`](2026-11-05-json-ast-generation.md)

### 2026-10

- [与 Boost 上游兼容](2026-10-28-upstream-compat.md)
- [mcpplibs `mwrap` 模块封装层生成原理技术报告](2026-10-28-mwrap-module-wrapper-generation.md)
- [Boost 1.92.0 迁移到 mwrap 规范](2026-10-26-boost-mwrap-migration.md)
- [生成脚本幂等性 CI](2026-10-18-generated-scripts-ci.md)
- [macOS LLVM exception unwinding workaround](2026-10-10-macos-lld-unwind-workaround.md)

### 2026-09

- [macOS-llvm 腿 program_options 测试 SIGABRT 修复 (Mach-O typeinfo 兜底回归)](2026-09-25-macos-typeinfo-catch-regression.md)
- [发布后自动登记 mcpp-index 并开 PR (2026-09-23)](2026-09-23-mcpp-index-auto-register.md)
- [GitCode 镜像同步与 Release 发布 (2026-09-23)](2026-09-23-gitcode-mirror-release.md)
- [Boost 1.92.0 上游升级 (vendored 重导 + 产物重生成)](2026-09-23-boost-1.92-upgrade.md)
- [特性宏 profile (`backend-*`) 设计 (2026-09-21)](2026-09-21-feature-macro-profiles.md)
- [内部链接对象导出补全 — range / multi_array / accumulators / mqtt5](2026-09-20-internal-linkage-export-completion.md)
- [变量模板初始化器跨模块 `.deps` 边补全 (A1+A2) + 消费者 smoke (D)](2026-09-19-var-template-initializer-deps-plan.md)
- [MinGW sysroot 一键引导 (scripts/fetch_mingw_sysroot.py)](2026-09-19-mingw-sysroot-bootstrap.md)
- [变量模板导出 (libclang UNEXPOSED_DECL 分类)](2026-09-17-variable-template-export.md)
- [gen_exports.py 增量缓存设计（方案 A + C）](2026-09-09-gen-exports-caching.md)
- [`boost.version` 模块设计 (C5, 2026-09-09)](2026-09-09-boost-version-module.md)
- [计划 — 发布预览版 (Preview Release)](2026-09-08-release-preview-plan.md)
- [dep_graph 结构性缺陷修复 — 两遍扫描体引用边补全 (pass 2)](2026-09-08-dep-graph-two-pass-body-edge-completion.md)
- [boost-module 总体设计汇总 (2026-09-08 重写版)](2026-09-08-consolidated-design.md)

## 待办

- [模块测试加固的遗留问题](todos/module-tests-open-issues.md)
