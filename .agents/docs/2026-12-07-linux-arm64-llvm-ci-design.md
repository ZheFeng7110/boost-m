---
subject: ci
status: landed
---

# Linux ARM64 LLVM（`llvm@23.1.3`）CI 腿接入与 `random_search` 竞态修复记录

来源：PR #18（分支 `ci/linux-arm64-llvm`）在 `Build and Tests` 工作流中新增
`linux-llvm-arm64`（`ubuntu-24.04-arm`，`arm64`，`llvm@23.1.3`），并修复 CI 期间
在 `linux-gcc-x86_64 (group A)` 暴露的 `math/doc_numerics` 偶发失败。

## 背景

此前 `Build and Tests` 矩阵共有 6 组主机配置，其中 Linux ARM64（`ubuntu-24.04-arm`）
仅覆盖 `linux-gcc`（`gcc@16.1.0`，目标为静态 `aarch64-linux-musl`），尚未覆盖
LLVM。`mcpp 2026.11.27.1` 内置表与 `xim-pkgindex` 已提供 Linux ARM64 的
`llvm@23.1.3` 载荷，目标为动态 `aarch64-linux-gnu`（glibc）。

## 已落地的改动

### 1. CI 矩阵新增 `linux-llvm-arm64`（`242b5878`）

- 在 `.github/workflows/tests.yml` 的 `test`（A/B 两组）与 `examples` 两个 job
  矩阵中新增 `linux-llvm`（`os: ubuntu-24.04-arm`、`arch: arm64`、
  `toolchain: llvm@23.1.3`、`install: "llvm 23.1.3"`），文件顶部注释同步由 6 组
  更新为 7 组主机配置。
- 收窄 `Test sub-projects (tests/dll, tests/test/utf)` 步骤中跳过 `boost-m-tests-dll`
  的条件：原条件为 `[ "$RUNNER_OS" = "Linux" ] && [ "$RUNNER_ARCH" = "ARM64" ]`，
  原本假设 Linux ARM64 仅有静态 musl 的 `gcc@16.1.0`。接入 `linux-llvm` 后改为仅
  对 `matrix.target.name == "linux-gcc"` 且 `ARM64` 跳过，使动态 glibc 目标的
  `linux-llvm-arm64` 正常运行 `boost-m-tests-dll`。

### 2. `math/doc_numerics`：`doc: random_search` 偶发失败排查与修复（`14fada40`）

- **现象**：PR #18 首轮 CI 中，新增的 `linux-llvm-arm64`（group A/B）全部通过，
  唯一失败的是 `linux-gcc-x86_64 (group A)` 的 `math/doc_numerics`：
  ```text
  tests/math/doc_numerics.cpp:290: TEST CASE: doc: random_search
  tests/math/doc_numerics.cpp:296: ERROR: CHECK( sphere(x) < 0.1 ) is NOT correct!
    values: CHECK( 24.2921 < 0.1 )
  ```
- **根因**：上游 `upstream/boost/boost/math/optimization/random_search.hpp`（Boost
  1.92.0，115–124 行）存在多线程 check-then-act 竞态：
  ```cpp
  if (trial_cost < lowest_cost) {
    lowest_cost = trial_cost;
    if (current_minimum_cost) {
      *current_minimum_cost = trial_cost;
    }
    std::scoped_lock lock(mt);
    best_vector = trial_vector;
  }
  ```
  `lowest_cost` 的比较与写入发生在互斥锁 `mt` 之外，而加锁后直接无条件覆盖
  `best_vector`。在默认多线程（`params.threads = std::thread::hardware_concurrency()`）
  下，若某工作线程在早期采到较大值（如 `24.2921`）并在加锁前被抢占，其他线程完成
  收敛更新 `best_vector` 后，该线程恢复并把 `best_vector` 覆写回过期的较差解。
- **上游核查**：
  - `boostorg/math` 无单独针对该竞态的 issue。
  - 该问题已在 `boostorg/math` 的 `develop` 分支随 PR #1647（commit `ea1324b9`，
    2026-11-15，*"Bind the rest of the library in the WebAssembly build"*）修复，
    改为在 `std::scoped_lock lock(mt)` 内二次检查 `if (trial_cost < lowest_cost)`
    后再更新 `lowest_cost` 与 `best_vector`。
  - 截至 2026-12-07，`boostorg/math` 的 `master` 分支与 Boost 1.92.0 尚未合入该修复。
- **决策**：不在 `patches/` 中额外维护非模块相关的上游补丁，而是在
  `tests/math/doc_numerics.cpp` 的 `doc: random_search` 用例中显式设置
  `p.threads = 1`，避免触发上游竞态并使该确定性种子用例可重复。待后续升级至包含
  `ea1324b9` 的 Boost 版本后可移除该行。

## 验证结果

- 本地使用 `gcc@16.1.0` 运行 `mcpp test --features math math/doc_numerics`：76/76
  test cases、122/122 assertions 通过。
- PR #18 第二轮 CI 全部 26 项检查通过，包括 `linux-llvm-arm64 (group A)`、
  `linux-llvm-arm64 (group B)`、`linux-llvm-arm64 (examples + template)`（含
  `boost-m-tests-dll` 与 `boost-m-tests-test-utf` 子工程）。
