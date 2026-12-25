---
subject: ci
status: active
---

# CI 缓存瘦身、键稳定性与根测试编译期分片设计记录

> 日期：2026-12-25 · 分支 `ci/optimize-cache-and-sharding` · [PR #24](https://github.com/mcpplibs/boost-m/pull/24)
>
> 参考：[子工程复用根工程的构建产物](2026-11-20-sub-project-build-reuse-design.md)、
> [PR #5 第二轮评审的 [nit] 修复](2026-11-21-pr5-review-nits-design.md)、
> [doctest 测试接入 mtest 协议](2026-11-21-mtest-doctest-adapter-design.md)。

## 0. 结论

本轮围绕 GitHub Actions 10 GB 仓库缓存配额上限与 CI 单次运行耗时过长（约 1 小时以上）
两类瓶颈，对 `Build and Tests`、`Verify Generation Scripts`、`Check Script Cache Drift`、
`Check Python` 与 `setup-generator` 做了五项系统改造，并在 CI 实测与 PR #24 评审中
收口了四项边界问题：

1. **收窄并限额 `mcpp` 缓存（`.github/workflows/tests.yml`）**：不再缓存整棵 `~/.mcpp`
   沙盒（排除 `~/.mcpp/registry`），仅缓存构建缓存与提取后的包源码，在保存前执行
   `mcpp cache gc --max-size 1GiB`；拆分 `test` 与 `examples` 缓存键并引入内容哈希。
   其中 `linux-gcc-x86_64` 实测恢复部分单元缓存会触发 GCC 模块 CRC 不匹配，因此在该
   目标的两个 job 上均收窄为仅缓存 `~/.mcpp/build-cache/v1/std` 与 `~/.mcpp/xpkgs`。
2. **稳定 `exports-cache-v2` 缓存键（`verify-scripts.yml`、`check-script-cache-drift.yml`）**：
   以输入文件内容哈希取代 `-${{ github.sha }}`，避免无关提交重复写入生成缓存；并在
   `check-script-cache-drift.yml` 发生精确命中漂移、保存 `-cold-<run_id>` 后主动删除
   过期的精确键条目，确保冷重建结果能够生效。
3. **根测试编译期分片与 `examples` 并行化（`tools/ci/shard_tests.py`、`tests.yml`）**：
   用子串连通分量 + 加权 LPT 将全部 417 个根测试划分为严格互斥且完整的两个编译期分片，
   Group A 承担构建 + 子工程 + `shard 1/2`（171 个测试），Group B 承担构建 + `shard 2/2`
   （246 个测试），消除每台主机两份腿重复编译运行全量测试的浪费；在 `linux-gcc-x86_64`
   通过新增 `coverage-verify` job 合并三份 listing 核对 `coverage.toml`；同时将 `examples`
   的依赖由 `needs: [test]` 放宽为 `needs: [coverage]`，与 `test` 矩阵并行执行。
4. **移除低收益的工具缓存（`.github/actions/setup-generator/action.yml`、`check-python.yml`）**：
   关闭 `setup-uv` 缓存并删除 MinGW sysroot 归档缓存，释放约 369 MB 的固定配额占用。

## 1. 背景与问题分析

随着 CI 矩阵扩展至 7 组主机配置（Windows `msvc@system` / `llvm@23.1.3`、Linux x86_64/arm64
`gcc@16.1.0` / `llvm@23.1.3`、macOS arm64 `llvm@23.1.3`），此前工作流暴露出两类结构性瓶颈：

- **仓库缓存持续超限并频繁驱逐**：
  - `tests.yml` 此前按整棵 `~/.mcpp` 目录缓存，包含 `~/.mcpp/registry` 下解压后的工具链载荷
    （单份 LLVM 即超过 1 GB），7 组主机单分支累计约 15–19 GB，直接击穿 GitHub Actions
    10 GB 仓库上限，导致跨分支与跨腿反复驱逐。
  - 原 `mcpp-<os>-...` 键不含源码哈希，首次写满后即永久冻结，不再吸收新构建产物；同时
    `test` 与 `examples` 共享键，容易互相覆盖。
  - `verify-scripts.yml` 与 `check-script-cache-drift.yml` 的 `exports-cache-v2` 以
    `${{ github.sha }}` 结尾，即便源码与导出完全未变，每次提交也会写出新的 3 份 OS 缓存。
  - `setup-generator` 缓存了 3 份各约 110 MB 的 MinGW sysroot 归档，`setup-uv` 也为
    极少量的 Python 依赖维护 4 份缓存（共约 40 MB），单位容量收益低。
- **单次 CI 墙钟时间过长**：
  - 每台主机拆分 Group A / B 原本是为了避开单个聚合闭包耗尽 clang source-location 空间；
    但此前 `mcpp test` 在 A、B 两条腿上都编译并运行了全部 417 个根测试，等于每台主机把测试
    套件完整编译两遍。
  - `examples` job 声明 `needs: [test]`，必须串行等待最慢的 `test` 腿全部结束后才启动。

## 2. 方案设计与落地改动

### 2.1 `mcpp` 构建缓存收窄、限额与分键（`ed4c1187`、`010fb980`、`fd48159d`）

1. **缓存路径与 GC 裁剪**：
   - 将缓存路径由 `~/.mcpp` 改为 `~/.mcpp/build-cache` 与 `~/.mcpp/xpkgs`。工具链下载并解压到
     `~/.mcpp/registry` 仅需数秒，不值得占用数 GB 的缓存配额。
   - 在 `test` 和 `examples` 末尾均加入 `Prune mcpp build cache to 1 GiB`
     （`if: ${{ !cancelled() }}`，执行 `mcpp cache gc --max-size 1GiB`），控制单腿构建缓存体积。
   - 在 `test` 中补充 `mcpp index update mcpplibs`，与 `examples` 保持一致，确保在空 registry
     上也能获取最新包索引（例如 `mcpplibs.mtest.doctest`）。
2. **分键与内容哈希**：
   - `test` 使用 `mcpp-cache-v2-<os>-<name>-<arch>-<toolchain>[-<msvc_toolset>-<sdk>]-v<mcpp>-<hash>`，
     哈希覆盖 `mcpp.toml`、`mcpp.lock`、`build.mcpp`、`src/**`、`patches/**`、`generated/exports/**`；
     `restore-keys` 截断到 `-v<mcpp>-`。
   - `examples` 使用 `mcpp-examples-cache-v2-...-<hash>`（额外包含 `examples/**/mcpp.toml`、
     `templates/**`），`restore-keys` 先回退同名 `mcpp-examples-cache-v2-...-`，再回退
     `mcpp-cache-v2-...-`，允许在示例缓存缺失时复用 `test` 侧缓存。
3. **`linux-gcc-x86_64` 的 GCC 模块 CRC 不匹配与双 job 路径对齐（`010fb980`、`fd48159d`）**：
   - **现象**：PR #24 早期运行中，两条 `linux-gcc-x86_64` 分片腿通过 `restore-keys` 从较旧
     源码哈希恢复了经 `cache gc` 裁剪后的部分单元缓存，随后 `geometry` 在导入 `graph` 与
     `multiprecision` 模块时触发 GCC BMI CRC 不匹配失败。
   - **决策**：在 `linux-gcc-x86_64` 上将构建缓存路径收窄为 `~/.mcpp/build-cache/v1/std`
     （与 `~/.mcpp/xpkgs` 一并缓存），使该项目自身模块 BMI 在每次运行内同批构建、保证
     ABI/CRC 一致，同时保留标准库 BMI、依赖包源码缓存以及单次作业内（如 `build` → 子工程）
     的复用。其余 6 个目标保持缓存完整 `~/.mcpp/build-cache`。
   - **路径对齐**：PR #24 评审指出（P3），`actions/cache` 的缓存版本摘要包含 `path` 列表；
     若仅在 `test` 中修改 `linux-gcc-x86_64` 路径而 `examples` 仍使用 `~/.mcpp/build-cache`，
     `examples` 的 `mcpp-cache-v2-...-` 回退前缀将因版本不匹配而无法命中 `test` 缓存。
     `fd48159d` 将 `examples` 的 `linux-gcc-x86_64` 路径同步对齐为 `~/.mcpp/build-cache/v1/std`。

### 2.2 `exports-cache-v2` 键稳定化与漂移失效机制（`ed4c1187`、`b9076bf9`）

1. **用内容哈希替代 `${{ github.sha }}`（`ed4c1187`）**：
   - 在 `verify-scripts.yml` 与 `check-script-cache-drift.yml` 中，将 `exports-cache-v2` 的尾段
     从 `-${{ github.sha }}` 改为
     `-${{ hashFiles('src/**', 'patches/**', 'generated/exports/**', 'upstream/boost/SOURCE.md', 'tools/gen_audit.py') }}`。
   - 保留原有的生成器 salt 前缀 `restore-keys`（含 `gen_exports.py`、`ast_json.py`、
     `boost_common.py`、`export_policy.toml`、`fetch_mingw_sysroot.py` 与 `LLVM_VERSION`），
     以及 `check-script-cache-drift.yml` 漂移后保存冷缓存使用的 `-cold-${{ github.run_id }}` 键。
2. **精确键命中漂移后的显式失效（`b9076bf9`）**：
   - **起因（PR #24 评审 P2）**：改为内容哈希后，如果夜间 `check-script-cache-drift.yml` 在
     **精确命中**时检测到缓存漂移，虽然恢复步骤会把冷重建写入 `<salt>-<sha>-cold-<run_id>`，
     但根据 GitHub Actions 的缓存查找规则，精确键匹配优先级始终高于 `restore-keys` 前缀匹配。
     在输入文件哈希变化之前，`verify-scripts.yml` 与后续漂移任务仍会继续命中过期的精确键，
     造成反复误报。
   - **修复**：为 `cache-drift` job 增加 `actions: write` 权限，给恢复与冷保存步骤分别标注
     `id: restore` 与 `id: save-cold`，新增 `Invalidate stale exact cache key` 步骤：当且仅当
     `steps.drift.outputs.cache_drift == 'true'`、`steps.save-cold.outcome == 'success'` 且
     `steps.restore.outputs.cache-hit == 'true'` 时，调用
     `gh cache list --key "$STALE_KEY" --ref "$GITHUB_REF"` 精确比对键名并 `gh cache delete`
     删除旧条目（若未找到则输出 `::warning::`）。这样既保证了冷缓存写成功后再删旧键的安全性，
     又确保下次运行经由 `restore-keys` 命中最新的 `-cold-<run_id>` 条目。

### 2.3 根测试编译期分片与覆盖率合并校验（`ed4c1187`、`3a6c9cfb`、`2a5f3a63`）

1. **为何需要编译期分片脚本而非 `mcpp test --shard`**：
   - `mcpp test --shard I/N` 属于执行期分片：它会先编译全部已发现的测试程序，再按分片运行，
     无法缩短每条腿的编译时间。
   - 相比之下，`mcpp test <filter1> <filter2> ...` 的位置过滤参数在编译之前生效，匹配语义为
     子串包含（`name.find(filter) != npos`）。直接按名字切分存在跨分片误匹配风险（例如过滤
     `io` 会同时匹配 `asio/*` 与 `geometry/examples_strategies_io`）。
2. **`tools/ci/shard_tests.py` 的分片算法（纯标准库，确定性）**：
   - **发现**：运行 `mcpp test --list` 获取当前全部根测试名称。
   - **子串连通分量（`substring_components`）**：在去重后的测试集合上，对任意满足 `a in b`
     的名称对执行并查集合并。任一连通分量作为一个整体进入同一分片，从数学上保证任一分片的
     子串过滤器绝不会匹配到另一分片的测试。
   - **加权 LPT 均衡（`partition_shards`）**：将连通分量按总权重降序（平局按大小降序、字典序
     升序）贪心投入当前总权重最小的分片。权重规则：`test/included/*` 记 `0.5`，其余测试记 `1.0`；
     当 `total_shards > 1` 时，为 shard 1 预设初始偏置 `shard1_bias = 30.0`，以平衡 Group A
     额外承担的 106-feature 聚合构建以及 `tests/dll`、`tests/test/utf` 子工程开销。
   - **最小覆盖过滤器（`minimal_filters`）与严格校验（`verify_partition`）**：在每个分片内按长度
     升序筛除已被更短名字覆盖的条目，显著缩短命令行；执行前通过 `verify_partition` 断言各分片
     非空、两两无交且并集等于全量测试集。
   - **CLI 接口**：
     - `check --shards N`：实际调用 `mcpp test --list <filters...>` 复核 `mcpp` 自身匹配结果与
       脚本计算结果完全一致，并输出测试数、过滤器数量和命令行长度。
     - `run --shard I/N`：拼装 `mcpp test` 命令（支持 `--toolchain`、`--features`、
       `--message-format`、`--output`、`--allow-nonzero` 及 `--` 透传参数）并执行。
   - **单元测试**：`tools/tests/test_shard_tests.py` 覆盖 8 组单测（子串链/菱形连通分量、确定性与
     偏置分配、1/3 分片、最小过滤器与重叠/遗漏/空集拒绝、非法 `I/N` 解析、命令构造与 `--` 透传、
     `--output` 落盘与 `--allow-nonzero` 行为）。
3. **Group A / B 职责调整与合并主线报告管道**：
   - **Group A**：`mcpp build`（`BOOST_GROUP_A`，106 个 feature）→ 紧接着运行 `tests/dll` 与
     `tests/test/utf`（复用 Group A 的包对象与 BMI）→ 在 `BOOST_GROUP_B` 下运行根测试
     `shard 1/2`（不含 `unit-test-framework`，确保 `tests/test/included/*` 实际编译运行而非 stub）。
   - **Group B**：`mcpp build`（`BOOST_GROUP_B`，14 个 feature）→ 在 `BOOST_GROUP_B` 下运行根测试
     `shard 2/2`。
   - **合并主线 PR #8（`2a5f3a63`）**：将 `shard_tests.py run --message-format json` 与
     `tools/ci/test_report.py` 管道衔接，产出并上传 `root-shard-1.ndjson` / `root-shard-2.ndjson`。
4. **分片后的覆盖率全量核对（`ed4c1187`、`3a6c9cfb`）**：
   - 在 `linux-gcc-x86_64` 上，Group A 生成 `listing-dll.ndjson` 与 `listing-shard-1.ndjson`，
     Group B 生成 `listing-shard-2.ndjson`，每条腿先对自身 listing 运行
     `tools/ci/test_coverage.py check --listing`，再上传 artifact（`coverage-listing-A` / `B`）。
   - `3a6c9cfb` 修复首轮 CI 中 `.tmp/` 隐藏目录被 `actions/upload-artifact@v7` 默认忽略的问题：
     显式设置 `include-hidden-files: true` 与 `if-no-files-found: error`。
   - 新增 `coverage-verify` job（`needs: [test]`），下载合并全部三份 listing，执行
     `test_coverage.py check --listing ...` 并检查输出中不得出现 `not verified`，确保两分片与
     `tests/dll` 合并后覆盖每一条 `coverage.toml` 记录。
5. **`examples` job 并行化**：
   - 将 `examples` 的依赖由 `needs: [test]` 改为 `needs: [coverage]`（仅等待 ~10 秒的静态覆盖率检查），
     使其与 `test` 矩阵并行执行，直接缩短关键路径墙钟时间。

### 2.4 移除 `setup-uv` 与 MinGW sysroot 归档缓存（`8b521610`）

- `.github/actions/setup-generator/action.yml`：将 `astral-sh/setup-uv` 改为 `enable-cache: false`
  （移除 `cache-dependency-glob: tools/uv.lock`），并删除 `Cache MinGW sysroot archive`
  （`tools/_deps/_archives`）。
- `.github/workflows/check-python.yml`：同步将 `setup-uv` 设为 `enable-cache: false`。
- 理由：MinGW sysroot 归档在 3 个 OS 上各占 ~109.7 MB（共 ~329 MB），`setup-uv` 在多 OS/Python
  版本上合计占 ~40 MB；而 `tools/` 依赖极轻量且重新下载归档耗时可控，移出后可将 10 GB 缓存配额
  集中留给高重建成本的 `mcpp` 构建缓存与 `exports-cache-v2` / `boost-release`。

## 3. 否决与暂缓的方案

- **直接使用 `mcpp test --shard I/N`**：仅做执行期分片，仍需在两条腿上各自编译全部 417 个测试，
  无法缩减主要耗时来源（编译期）。
- **按测试名顺序或字母表直接平分位置过滤器**：由于 `mcpp` 过滤器采用子串匹配，未先按子串关系求
  连通分量会导致诸如 `io` 跨分片重复命中 `asio/*` 等测试，破坏分片互斥性。
- **把 `mcpp cache gc --max-size 1GiB` 改为扣除 `v1/std` 与 `xpkgs` 后的动态预算（PR #24 评审 P2，暂缓）**：
  - 评审指出 `mcpp 2026.12.18.1` 的 `cache gc --max-size` 不计入 `v1/std` 与 `~/.mcpp/xpkgs`，
    解压前总大小可能略高于 1 GiB。
  - 经 PR #24 实测（§4），全仓库 25 条活跃缓存压缩后总计仅 3.82 GB（去掉已移除的 sysroot / uv
    缓存后单分支稳态约 3.45 GB），远低于 10 GB 上限，暂不需要在 workflow 中引入复杂的体积扣减脚本；
    若后续多分支并发或依赖增长导致逼近配额，再行补做。

## 4. 验证与实测数据

### 4.1 本地验证

- `python3 tools/ci/shard_tests.py check --shards 2`：
  - `shard 1/2`：171/417 tests（156 filters，2630 chars）
  - `shard 2/2`：246/417 tests（71 filters，1203 chars）
  - `shard partition OK (417 tests across 2 shards)`（命令行长度远低于 Windows 限制，且与 `mcpp test --list` 完全一致）
- `uv run --project tools --locked python -m unittest tests/test_shard_tests.py`：8/8 通过。
- `uv run --project tools --locked ruff format --check && uv run --project tools --locked ruff check`：通过。
- `python3 tools/doc-tools/check_docs.py` 与 `python3 -m unittest discover -s tools/doc-tools/tests`：通过。

### 4.2 PR #24 CI 实测（截至 commit `8b521610`，run `51780385426`）

#### 缓存体积统计（仓库快照）

全仓库活跃缓存总计 **3.82 GB**（3,819,224,515 字节，25 条），大幅低于优化前的每分支 ~15–19 GB 与
GitHub Actions 10 GB 上限：

| 缓存类别 | 条数 | 压缩后总大小 | 说明 |
|---|---:|---:|---|
| `mcpp-cache-v2-*`（7 主机） | 7 | ~1.14 GB | `linux-gcc-x86_64` 仅 ~20 MB（std + xpkgs），`windows-msvc` ~27 MB，其余 169–297 MB |
| `mcpp-examples-cache-v2-*`（7 主机） | 7 | ~2.06 GB | `linux-gcc-x86_64` ~101 MB，其余 194–393 MB |
| `exports-cache-v2-*`（3 OS） | 3 | ~13.3 MB | Linux 4.8 MB / macOS 4.9 MB / Windows 3.7 MB |
| `boost-release-*` | 1 | ~233 MB | Boost 1.92.0 源码归档 |
| 旧 `mingw-sysroot-archive-*` + `setup-uv-2-*` | 7 | ~369 MB | `8b521610` 已停用，过期后单分支稳态约 **3.45 GB** |

#### 主要作业耗时（run `51780385426` 与 `51780385404`）

| 平台 | `test` Group A | `test` Group B | `examples + template` |
|---|---:|---:|---:|
| `linux-gcc-arm64` | 11m30s | 18m27s | 3m33s |
| `linux-gcc-x86_64` | 21m44s | 31m48s | 20m32s |
| `linux-llvm-x86_64` | 23m56s | 11m31s | 8m49s |
| `linux-llvm-arm64` | 25m55s | 16m38s | 4m35s |
| `windows-msvc-x86_64` | 25m43s | 16m25s | 11m35s |
| `windows-llvm-msvc-x86_64` | 33m47s | 20m18s | 9m34s |
| `macos-llvm-arm64` | 运行中（撰写时） | 运行中（撰写时） | 已取消/待复跑 |

`Verify Generation Scripts`（`51780385404`）：Linux `1m58s`、macOS `2m30s`、Windows `5m36s`，全部通过；
`Check Documents`、`Check Python`、`example coverage` 均在 15 秒内通过。
