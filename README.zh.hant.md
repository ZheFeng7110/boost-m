# boost

> Boost 1.92.0 的 C++23 具名模組封裝 —— 用 `import` 引入，繼續寫 `boost::`。

**[English](README.md)** · [简体中文](README.zh.md) · [繁體中文](README.zh.hant.md) · [Upstream](https://github.com/boostorg/boost) · [發佈](https://github.com/mcpplibs/boost-m/releases) · [mcpp](https://github.com/mcpp-community/mcpp) · [索引](https://github.com/mcpplibs/mcpp-index)

[![C++23](https://img.shields.io/badge/C%2B%2B-23-blue.svg)](https://en.cppreference.com/w/cpp/23)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![mcpp-community](https://img.shields.io/badge/mcpp--community-mwrap-blue)](https://github.com/mcpp-community)
[![tests](https://github.com/mcpplibs/boost-m/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/mcpplibs/boost-m/actions/workflows/tests.yml)

117 個 Boost 庫可以按具名模組使用：封裝在模組的全域模組片段中 `#include` 上游標頭檔，
再用 `export using` 重新匯出上游實體，因此型別、多載、ADL 與拼寫都仍是 Boost 的。
純標頭庫、編譯庫與純巨集庫各自保留既有消費方式；程式裡只有 vendored Boost 這一實作，
不會重複連結第二份。

## 模組

- `import mcpplibs.mwrap.boost;`：目前啟用的公開模組閉包（彙總模組）
- `import mcpplibs.mwrap.boost.optional;`：Boost.Optional
- `import mcpplibs.mwrap.boost.filesystem;`：Boost.Filesystem（編譯庫）
- `import mcpplibs.mwrap.boost.json;`：Boost.JSON（編譯庫）
- `import mcpplibs.mwrap.boost.type_traits;`：Boost.TypeTraits（feature `type-traits`）
- `import mcpplibs.mwrap.boost.macros;`：可映射的巨集常數（`BOOST_VERSION`、`BOOST_LIB_VERSION`）

> 更多模組 API -> [使用與 API](docs/usage.md)

## 快速開始

```sh
mcpp new boost-app --template mcpplibs.mwrap.boost@1.92.0
cd boost-app
mcpp run
```

在既有專案中：

```toml
[dependencies]
mcpplibs.mwrap.boost = { version = "1.92.0", features = ["optional"] }
```

```cpp
import std;
import mcpplibs.mwrap.boost.optional;

int main() {
    boost::optional<int> answer = 42;
    std::println("{}", *answer);
}
```

## features

feature 名一律小寫 kebab-case；模組後綴保留 Boost 自己的分組拼寫
（`type-traits` 啟用 `mcpplibs.mwrap.boost.type_traits`）。

| Feature | 作用 |
|---|---|
| `all-modules` | 全部模組介面（118 個）；`log`、`unit-test-framework` 仍需明確啟用 |
| `macros` | 巨集常數映射模組；`version` 會重新匯出它 |
| `log`、`unit-test-framework` | 無模組的編譯庫：直接 include 上游標頭檔 |
| `backend-log-avx2`、`backend-log-ssse3` | 建置期 Boost.Log dump 實作（僅 x86_64，同軸互斥） |
| `backend-asio-none`、`backend-asio-openssl`、`backend-asio-wolfssl` | Asio SSL/TLS 後端（預設無 SSL/TLS） |
| `backend-regex-none`、`backend-regex-icu` | Regex Unicode 後端（預設無 ICU，可選 ICU） |

列出要匯入的庫即可，各庫會帶上自己的 `implies` 閉包。庫特徵在多條依賴邊上做加法聯集。Asio 與 Regex 的後端選擇使用 mcpp 2026.12.18.1+ 的門控互斥組，詳見[使用指南](docs/usage.zh.md#42-asio-与-regex-后端选择)。

## 測試與平台

CI 在 Linux x86_64（GCC 16.1 與 LLVM）、Linux arm64（GCC）、macOS arm64（LLVM）與
Windows x86_64（clang-msvc）上建置並執行。請求不可用的 backend 會明確失敗，不會被靜默跳過。

兩個彙總限制有明確診斷，不隱藏：GCC 下根模組不重新匯出 `mcpplibs.mwrap.boost.sort`
（彙總模組重新匯出它會觸發 BMI ICE，可直接單獨 import），clang 建置整份 `all-modules`
閉包可能觸達 source-location 上限 —— 請按分組 import。純 include-only 庫（巨集 API 與
受編譯器缺陷影響的庫）列在[使用文件](docs/usage.md)中。

## 版本維護

自 Boost 1.92.0 起，`boost-m` 按最新版本的滾動視窗維護上游 Boost 版本
（`main` 追蹤最新版本，歷史維護版本位於 `boost-<version>` 分支）：

| 版本視窗（從最新版算起） | 維護狀態 |
|---|---|
| 最近 3 個版本（含最新版） | 活躍維護 |
| 更舊的 2 個版本（第 4–5 個版本） | 不再活躍開發，僅修復致命問題 |
| 歷史 5 個版本以前 | 不再維護 |

## 範例與文件

- [範例](examples) —— 彙總模組、明確 feature、profile 三種消費者
- [使用與 API](docs/usage.md) —— 消費方式、巨集拆分、feature 與平台約定
- [架構](docs/architecture.md) —— 模組佈局、生成鏈、ABI 與實作歸屬

## 授權

封裝貢獻使用 [Apache-2.0](LICENSE)，歸屬見 [NOTICE](NOTICE)。vendored Boost 保留其原始
BSL-1.0 [README 與授權](upstream/boost/)；保留在 [upstream/boost-module](upstream/boost-module/SOURCE.md)
的舊封裝貢獻繼續適用其自身的 BSL-1.0 聲明。根授權不會重新授權任何一個上游部分。
