# 多名单制裁匹配（OpenSanctions 聚合快照）

日期：2026-11-27
脚本：`scripts/fetch_sanctions_wallets.py`（抓取过滤）+ `scripts/compare_sanctions_lists.py`（匹配）
数据：`data/raw/sanctions/`（原始快照 + 过滤表，gitignored）、`data/observations/expansion/sanctions_multi_list.json`
结论：**只看 OFAC 会漏掉大量被其他政府名单列出的地址**——Ethereum 135 个命中里 8 个不在 OFAC，TRON 908 个里 **574 个只在非 OFAC 名单**（几乎全部是 IL MOD 反恐融资钱包清单）。

## 1. 目的

C3 的遗留缺口是"只有 OFAC 一个制裁体系"。要把 EU / UK / UN / 其他政府名单补上，有两种做法：

1. 逐个抓官方名单（EU FSF XML、UK OFSI CSV、UN Consolidated XML）——多为**姓名/实体**级，极少带地址；
2. 用 OpenSanctions 的聚合快照——它把各名单的**加密钱包地址**规范化成 `CryptoWallet` 实体，并保留 `datasets` 字段标明来源名单。

本方案用第 2 种做**地址级**匹配，第 1 种作为背景（官方的姓名名单不能与地址直接匹配）。

## 2. 方法

```bash
cd BlackList_最终交付版
python3 scripts/fetch_sanctions_wallets.py          # 下载 ~384MB 并在流式写盘时算 SHA-256
python3 scripts/compare_sanctions_lists.py          # 与我们每条链的地址集匹配
```

- 快照：`https://data.opensanctions.org/datasets/latest/sanctions/entities.ftm.json`，383.6 MB，sha256 `ead1abc7…cc84`，抓取于 2026-11-27。
- 过滤：只保留 `CryptoWallet` 实体里能解析成 EVM（`0x…`）或 TRON（`T…`）的地址，输出 `sanctions_crypto_wallets.csv`（**1,259 行**：EVM 169 / TRON 1,090，按地址去重后 1,183）。
- 名单分布（地址数）：`il_mod_crypto` 702、`us_ofac_sdn` 490、`gb_fcdo_sanctions` 55、`jp_mof_sanctions` 9、`fr_tresor_gels_avoir` 3。
- 我们的地址集：Ethereum 3,753（`ethereum-logs.json`）、Base 526、Arbitrum 517（各自 events.csv）、TRON 8,106（`tron-aligned/events.csv`，20 字节 hex → Base58Check 后匹配）。

## 3. 结果

| 链 | 地址数 | 命中任意名单 | 其中 OFAC | **仅非 OFAC** | 命中率 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Ethereum | 3,753 | 135 | 127 | **8** | 3.60% |
| Base | 526 | 70 | 66 | **4** | 13.31% |
| Arbitrum | 517 | 72 | 66 | **6** | 13.93% |
| TRON | 8,106 | 908 | 334 | **574** | 11.20% |

- **TRON 是重点**：908 个命中地址中，334 个在 OFAC，574 个只在非 OFAC 名单（主要是 IL MOD 的 702 条钱包清单）。也就是说，只看 OFAC 会漏掉 TRON 侧的 **63.2%** 命中地址。
- Ethereum/Base/Arbitrum 的"仅非 OFAC"数量很小（4–8 个），说明 EVM 侧的制裁地址与 OFAC 高度重合，多名单的边际收益主要在 TRON。
- 明细：`data/observations/expansion/sanctions_multi_list_matches.csv`（每条含链、地址、名单、实体 ID）。

## 4. 解释边界

1. **IL MOD 不是 OFAC 式制裁**：`il_mod_crypto` 是以色列国防部的反恐融资/扣押钱包清单，属于政府限制名单；命中只说明"该地址被某政府列入限制名单"，不能等同于 OFAC SDN 的法律效力。
2. 只做**地址精确匹配**，没有做实体归并、别名或跨链同实体推断；同一实体在不同链上的地址会被分别计数。
3. OpenSanctions 的 `CryptoWallet` 覆盖依赖各名单是否公布地址；EU/UN 的名单在该快照里几乎没有地址，因此"补了多名单"主要补到 UK FCDO、IL MOD、JP MOF、FR Trésor。
4. 快照会变；本文件所有数字绑定上面的 SHA-256。
5. 命中不等于这些地址的冻结原因就是制裁（发行人可能因执法请求冻结），只能描述"名单重合"。

## 5. 看板呈现

「链上扩展」页新增 **多名单制裁匹配（OpenSanctions 快照）** 面板：每条链的地址数、命中任意名单、其中 OFAC、仅非 OFAC、命中率与主要名单；命中明细可下载 `/sanctions-multi-list-matches.csv`，完整结构见 `/sanctions-multi-list.json`。
