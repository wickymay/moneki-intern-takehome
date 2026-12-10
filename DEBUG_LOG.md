# 第一轮调试记录

用 Python 3.12 重建后启动 Uvicorn，通过真实 HTTP 运行原版 `eval/run_eval.py`。原始提交为 `3af4d5c`。下表中的分数来自同一套公开题。

| 阶段 | 指标 | 检索 | 健康检查 | 合计 |
| --- | ---: | ---: | ---: | ---: |
| 原始版本 | 2/6 | 5/15 | 0/1 | 7/22 |
| 修复清洗、聚合、文档加载与索引 | 6/6 | 9/15 | 1/1 | 16/22 |
| 修复检索与边界输入 | 6/6 | 15/15 | 1/1 | 22/22 |

## POS 与指标

下表中的根因行号均指原始提交。

| 现象 | 假设 | 验证 | 根因 | 修复 | 回归测试和修复前结果 |
| --- | --- | --- | --- | --- | --- |
| N01 保留 17,839 行，预期 18,168 行。M06 的 6 月 12 日净营业额为 820 元，预期 842 元 | 排查日期解析和去重。若按订单号去重，会丢失同单的第二个商品和后续退款 | 用四条明细覆盖混合日期、编号空格、带货币符号的金额、规范化后的完全重复和同单退款。原实现只保留 1 条，预期 3 条。修复后完整数据的重复行计数从 429 降到 100，保留 18,168 行 | `starter/kbqa/cleaning.py:143–146` 生成七字段键后，实际只把订单号写入去重集合 | `727c90b` | `test_cleaning_compares_all_normalised_fields` 原来少 2 条，修复后仅删除真正重复的那条 |
| M01 退款金额为 0，预期 711 元。汇总和逐日接口对有效订单数的算法不一致 | 清洗和汇总 SQL 均可能有错。样本若已有一条退款，还返回 0 元，就能独立定位聚合 | 构造同单两条销售、隔天一条退款和一条零金额明细。汇总原来为净额 38、退款 0、2 单，手算应为净额 42、退款 38、1 单。退款当天逐日结果原来为 1 单，预期 0 单且客单价为空 | `starter/kbqa/tools.py:92–97,122–124` 的汇总排除了退款并按行计数，逐日将零金额行算作销售 | `727c90b` | `test_summary_counts_unique_sales_orders_and_refunds`、`test_daily_uses_refund_date_and_ignores_zero_value_for_orders` 先失败，再通过 |
| 使用临时目录运行测试时 SQLite 报 `unable to open database file` | 文件名里的 `#` 被当作 URI fragment | 在 `data#1/pos.db` 建表，再通过原只读函数连接，复现异常。通过标准文件 URI 连接后能读，写入仍由 SQLite 拒绝 | `starter/kbqa/cleaning.py:102` 直接把路径拼进 SQLite URI | `727c90b` | `test_open_readonly_accepts_uri_special_characters` 先报 `OperationalError`，修复后通过 |
| 不合法金额能中断重建，小数数量被截断 | `Decimal` 接受无穷和小数，转整数前需要检查 | `parse_amount("Infinity")` 抛出 `OverflowError`，`parse_qty("1.5")` 返回 1。修复后都作为无效输入处理 | `starter/kbqa/cleaning.py:64,76` 直接将解析结果转成整数 | `17ee01e` | `test_non_finite_amount_is_invalid`、`test_quantity_must_be_an_integer` 修复前失败 |
| 指标 API 接受契约之外的日期写法 | `date.fromisoformat` 的语法范围比 API 契约宽 | 用 FastAPI TestClient 请求 `20260601` 和 `2026-W23-1`，修复前均返回 200 | `starter/kbqa/server.py:53` 只检查是否能解析，没有比对规范化后的 ISO 日期 | `17ee01e` | `test_metrics_summary_bad_date` 新增的两个用例从 200 变为 400 |

零金额行按 KB-001 的剔除清单保留在清洗表，金额为零且不属于销售行或退款行。因此它不计入销量、有效订单或健康接口的有效销售与退款行数。

## 知识库与检索

| 现象 | 假设 | 验证 | 根因 | 修复 | 回归测试和修复前结果 |
| --- | --- | --- | --- | --- | --- |
| R03、R04、R05 的目标文档没有出现在检索结果中 | 排序之前可能就没有加载这些文件 | 直接加载同目录里的 Markdown、GB18030 文本和 HTML，只得到 Markdown。将带文档编号的 YAML 放到普通说明文件中，还会被误认作知识库文档 | `starter/kbqa/loader.py:13,239–242` 只放行 Markdown，文档编号也可能由头信息覆盖 | `a270895` | `test_loader_indexes_numbered_markdown_txt_and_html` 修复前漏掉 2 篇并误收说明文件 |
| 基线索引报告 25 篇文档和 25 个片段，长文只剩末尾一段 | 区分切块器漏切和索引接收时覆盖 | 构造含两节的文档。切块器能产出两节，检查索引时第一节里的「预约码」已消失 | `starter/kbqa/index.py:161` 用文档编号作为字典的键，同一文档的片段互相覆盖 | `a270895` | `test_index_keeps_every_section_in_a_document` 修复前找不到第一节 |
| 文档改了仍可能读取旧索引，原始重建还读到了随仓库提交的缓存 | 缓存键没有跟踪源文件 | 改写同名文件，将「东门」改为字节长度相同的「西门」。修复前键仍为 `8651fac326e2…`，正文也未更新。增加了文件改名验证 | `starter/kbqa/index.py:23–27` 只对三个版本号做哈希，`starter/kbqa/rebuild.py:22` 允许沿用旧缓存 | `a270895` | `test_index_cache_detects_content_changes_and_renames` 先在缓存键未变处失败，修复后验证正文和新编号 |
| N01 的 `kb_docs` 为 36，原始索引实际只有 25 篇 | 健康接口统计了目录文件 | 用一篇正式文档和一份目录说明启动服务，索引收录 1 篇，健康检查却报 2 篇 | `starter/kbqa/service.py:70` 遍历目录统计文件 | `a270895` | `test_health_counts_indexed_documents` 修复前为 2，修复后为 1 |
| 恢复索引后，R01、R04、R05、R13 和 R15 仍多次返回相同的兜底列表，R11 也漏召回 | 相关文档已入库，查询和原文可能没有共同词项 | 检查分词。对「Ｓ０１冷萃茶，Green Tea」，旧版只得到 `s01冷萃茶,green` 和 `tea`。独立的小知识库里，「行李寄存柜在哪里」错误返回了入场规定 | `starter/kbqa/tokenizer.py:20–22` 只按空白分词，中文语句和混合文本通常不能与正文词项对齐 | `eb283e4` | `test_mixed_language_text_has_chinese_terms_and_whole_identifiers`、`test_retrieve_ranks_a_relevant_chinese_passage` 修复前分别缺词和命中错误文档 |
| 按明确日期查询仍取现行版。请求范围覆盖整个索引时，过滤后会少返回片段 | API 没传时间，检索的补齐只在过滤后的集合里进行 | 用一新一旧两份停车政策，比对新版生效前和当前的响应。旧实现两个日期都返回新版。请求超过总片段数时，原先只返回 1 条，预期 2 条 | `starter/kbqa/service.py:92` 未传入问句时间，`starter/kbqa/retriever.py:294–315` 只在符合过滤条件的片段中补齐 | `eb283e4` | `test_retrieve_ranks_policy_at_requested_date`、`test_retrieve_fills_up_to_index_size_despite_version_filter` 修复前分别命中错误版本和少一条 |
| 检索回归测试单独运行通过，全量测试中却返回同一个退款文档 | 冒烟测试修改了全局检索方法 | 全量运行时 3 条检索测试实际都收到固定编号 `KB-013`，包括使用临时知识库的用例。改用真实服务和隔离的运行目录后，33 条测试全通过 | `starter/tests/conftest.py:50` 直接替换类方法，未在夹具退出时恢复 | `17ee01e` | `test_retrieve_ranks_a_relevant_chinese_passage` 等 3 条测试在全量运行时先失败。真实客户端的 `test_retrieve_ok` 也验证了条数 |

检索优先返回适用版本。只有条数不足时，独立检索接口才用过滤掉的片段按零分补足，原有聊天检索仍使用版本过滤。

## 替换包验证

在临时目录构造新的 SQLite 和知识库，沿用同一个 `VAR_DIR` 重建两次，并通过 HTTP 检查输出。第一次返回 1 篇文档、净营业额 25 元，检索命中南门的 Markdown 片段。第二次改写一条销售金额，删除原文档并增加 HTML 和 TXT，重建后返回 2 篇文档、净营业额 43 元，检索命中北门的 HTML 片段。两次均保留 1 条销售和 1 条退款，各有 1 个有效订单。

## AI 用法

使用 Codex 读题、检查 Python 和 SQL、运行测试及 HTTP 评测、修改代码并整理这份记录。前一次环境检查只检查了 PATH 上的 WindowsApps 别名，未确认机器上的 Python 3.12。在用户目录继续查找，实际执行 `python.exe --version` 后找到了 3.12.10。另一轮试跑返回 0/22，逐项检查发现本机套接字均报 `WinError 10013`，这是权限错误。改为实际获准的回环 HTTP 请求后，基线是 7/22。用键值、返回正文和手算的小样本验证每项修复，并用全量测试识别了单独运行检索测试时看不见的全局 mock 问题。
