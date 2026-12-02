# ChatGPT execution protocol (mandatory)

This document fixes the operational integration between ChatGPT and GitHub Actions. It is not a market-data source and does not relax TASK_REPORT_OUTPUT_RULES.md.

## Repository
- Repository: cfcf123/crypto-market-data
- Collector workflow: .github/workflows/collect.yml
- Artifact naming: market-data-<run_number>
- Required artifact files: output/market-data.json, output/data-quality.json, output/trade-analysis.json, trigger.txt, test-status.txt

## Trigger policy: user-command-only
1. All cron/scheduled collection and watchdog auto-dispatch mechanisms are disabled. Do not re-enable them unless the user explicitly asks.
2. Every explicit user request to execute a report (including “执行一次任务” and “严格执行一次任务”) MUST start one fresh collection through a new push to main. Do not reuse a previous successful run, even if its data is less than 600 seconds old.
3. Trigger the run by creating or updating the repository-root file manual-trigger.txt. Its content must be unique for every request and include a UTC timestamp plus a short execution identifier. The collector workflow listens for pushes to this file.
4. Wait for the workflow run caused by that exact push. Match its head_sha to the trigger commit, then verify run status and conclusion. Do not select an unrelated run.
5. The collection workflow has no workflow_dispatch trigger; a push to main is the only supported trigger.
6. Do not make unrelated documentation-only commits as a substitute for a user-triggered run. Use manual-trigger.txt for each requested execution.

## Correct way to inspect Actions from ChatGPT
1. Use the GitHub fetch action on the browser URL:
   https://github.com/cfcf123/crypto-market-data/actions/runs
2. Do NOT use https://api.github.com/... with the generic GitHub fetch action if that connector rejects API URLs.
3. Parse workflow_runs and select the run whose path is .github/workflows/collect.yml, branch is main, and head_sha exactly matches the trigger commit. Record id, run_number, head_sha, event, status, conclusion, created_at, updated_at.
4. If status is queued or in_progress, re-fetch Actions until that exact run completes. Never read an older artifact as the current run.
5. Once completed with conclusion=success, call fetch_workflow_run_jobs(repo_full_name, run_id) and require collection, validation, analysis, and artifact-upload steps to be successful.
6. Call fetch_workflow_run_artifacts(repo_full_name, run_id). Select only artifact named market-data-<same run_number>, require expired=false, and record artifact id, created_at, digest.
7. Download that exact artifact with download_workflow_artifact. Inspect its ZIP and require all five files. Cross-check trigger.txt run_id/run_number/sha against Actions metadata and ensure all JSON generated_at timestamps agree.
8. Require data-quality.json and trade-analysis.json to exist and parse successfully. Require trade-analysis.json for BOTH BTCUSDT and ETHUSDT and validate the mandatory four strategy branches plus five strategy-opportunity weights per symbol before writing the report. Do not perform a separate data-age/freshness gate after download; the user's explicit push already starts a new collection for every task.
9. Record run id, run number, head SHA, artifact id/digest, generated_at, data age, and workflow conclusion in the report.

## Workflow trigger scope
- collect.yml triggers on push to main only when manual-trigger.txt, Python source, requirements files, or collect.yml changes.
- Push is the only collection trigger; workflow_dispatch is disabled.
- There is no cron schedule in collect.yml.
- The scheduled watchdog workflow has been removed; no background workflow may automatically dispatch collection.
- Ordinary documentation edits do not trigger collection.

## Hard failure rules
- A run's success is not enough: artifact, SHA, run number, timestamps, quality report, and trade-analysis must all match.
- If the artifact cannot be downloaded/read or any integrity check fails, mark DATA_UNAVAILABLE and do not produce live price levels from stale data.
- Do not send an email claiming a complete report unless the exact same validated report is also present in the chat.
- Preserve all constraints in TASK_REPORT_OUTPUT_RULES.md, including Binance Spot reference-price authority when available, same-exchange candles per symbol, and all four left/right long/short strategies for BTC and ETH. Do not apply a separate post-download data-age/freshness threshold; every user request must trigger a new push and use only that push's artifact.


## Permanent user preference: no scheduled collection
The user explicitly requires that market data collection must NOT run every 10 minutes or on any other automatic schedule. Every report execution is initiated only by the user's explicit chat instruction. For each such instruction:
- Generate a unique trigger marker in repository-root `manual-trigger.txt` and push it to `main`.
- That push must trigger exactly one fresh collection run.
- Wait for and verify the run and its matching artifact before analysis.
- Never reuse a prior run's artifact, regardless of its age.
- No cron, scheduled workflow, watchdog, stale-data auto-dispatch, or background refresh may be reintroduced unless the user explicitly changes this preference.
- Do not use unrelated commits to trigger a run.
- This preference applies across new chat windows and is recorded here as the repository's durable source of truth.


## Same-time cross-exchange basis validation (mandatory)
- Never compare Binance Spot live price with a previous candle close to determine exchange basis. Candle close age is not a live quote timestamp.
- Collector must timestamp every secondary live ticker independently (cross_exchange[].observed_at) and timestamp the Binance Spot reference (spot_price.observed_at).
- Compare only valid positive live prices whose timestamps differ by no more than 30 seconds.
- Calculate basis as abs(secondary_live_price - Binance_spot_price) / Binance_spot_price * 100. A verified same-time difference above 0.5% sets execution_allowed=false and execution_status=paused_basis_mismatch.
- If no secondary live quote has a valid aligned timestamp, set execution_allowed=false and execution_status=paused_basis_unverified. Missing data must never be interpreted as zero basis.
- Do not scale ATR, EMA, swing highs/lows, or other candle structure by the ratio between a live spot price and a stale candle close. Keep candle-derived levels in the source candle series native price scale.
- Preserve conditional levels for observation, but clearly pause live execution when basis is mismatched or unverified. Automated tests must cover stale-close false positives, aligned live prices below/above threshold, and missing/misaligned timestamps.


## 左侧预埋策略规则（永久固定，EMA20不得一票否决）
1. BTCUSDT、ETHUSDT必须独立评估左侧回调做多与左侧反弹做空；不得仅因EMA20相对现价的位置不符合旧条件而判定不可用。
2. EMA20/EMA50仅为辅助评分因素，不是硬性门槛；均线一致加分，不一致减分，但不得单独否决。
3. 左侧做空独立检查现价上方有效前高/摆动高点/结构压力；左侧做多独立检查现价下方有效前低/摆动低点/结构支撑。结构缺失、与现价重叠或距离超过8 ATR，方可因结构证据不足判定不可用。
4. 可用候选必须提供入场区间、止损、TP1、TP2、风险收益比、结构依据、质量评分/等级和收盘K线确认条件。评分低于60仅观察，不建议挂单；预埋价不等于成交。
5. 评分综合大周期趋势、结构位置/距离及EMA20/EMA50辅助方向。成交量拒绝、供需区、成交密集区、VWAP、斐波那契、威科夫等仅在数据实际可用时纳入，不得假称已计算。
6. 止损置于结构失效位置之外；止盈在有利方向，TP1/TP2顺序正确，盈亏比有效。
7. 不得取消本次 Push 与本次 Artifact 的对应关系、Binance参考价、同币种K线来源一致、基差超过0.5%暂停执行、用户手动Push触发及四类策略完整输出等既有保护。


## 威科夫结构确认模块（WYCKOFF-SEQUENCE-V2，永久固定）
1. BTCUSDT、ETHUSDT及各可用周期独立分析；只使用同一交易所、已收盘OHLCV，不混合成交量或K线来源。
2. 多头结构按Spring候选（可选）→ SOS候选 → SOS后回踩测试 → LPS确认；空头结构按UTAD候选（可选）→ SOW候选 → SOW后反抽测试 → LPSY确认。Spring/UTAD不是必需条件。
3. SOS筛选条件：收盘有效突破此前结构区间阻力、上涨K线收盘位置靠近高点（至少70%）、成交量不低于此前均量1.15倍、K线波幅不低于此前平均波幅1.20倍。SOW按相反方向对称判定（收盘跌破支撑、收盘位置不高于30%、量能至少1.15倍、波幅至少1.20倍）。阈值是保守筛选参数，不是市场定律。
4. SOS/SOW只能先标记候选/等待测试。SOS后LPS确认需在突破位附近回踩、收盘守住原突破位、测试阶段成交量均值低于突破K线的80%、平均波幅低于突破K线的85%，并出现方向性拒绝及后续跟进。SOW后LPSY按镜像规则判定。
5. 若回踩/反抽收盘重新进入原区间，标记突破失败；若测试量能或波幅未收缩，标记测试弱/未确认；数据不足时标记等待，不得补造事件。
6. 报告展示结构区间、Spring/UTAD候选、SOS/SOW状态、LPS/LPSY状态、突破/测试位置、量能/波幅相对值、失效条件及对应周期。状态区分“未发现、候选、等待确认、已确认、失败、数据不足”。
7. 多周期证据冲突时明确披露（例如周线SOW、4小时SOS），不得只选择有利方向的周期。威科夫证据仅作有限权重辅助，不得覆盖多周期趋势、价格结构或风险约束。
8. 单点OI、资金费率或单根放量阳线不得用来断言空头回补/挤空。缺少连续OI变化、强平数据和主动买卖成交流（taker flow）时，必须写“无法区分真实需求与空头回补”。
9. SOS/LPS与SOW/LPSY是结构证据，不是自动交易指令；实际点位仍由四类策略引擎独立计算。EMA20/EMA50只参与辅助评分，不能单独否决左侧策略。


## 消息面与事件风险采集（NEWS-COLLECTION-V1，永久固定）
1. 每次用户触发的新采集必须收集最近7天新闻；新闻失败不得阻断价格/K线采集，但必须披露来源成功/失败数、文章数及可信度限制。
2. 覆盖BTC/ETH与加密监管、现货ETF资金流、美国经济与美联储/FOMC、特朗普/白宫/国会政策、地缘政治/制裁/战争、英伟达/黄仁勋/AI芯片/半导体、Binance/CZ/CoinGlass及交易所风险。
3. 来源包括Google News主题RSS，以及美联储、SEC、白宫官方RSS。重要公司/监管/央行公告优先引用官方原文；重大事件尽可能用Reuters/AP/Bloomberg/FT交叉核验。保留标题、发布方、发布时间、抓取时间、原文链接、分类及来源状态。
4. 重大事件（央行决议、战争/制裁、重大监管、交易所破产/黑客、ETF批准/资金异常、头部公司CEO变动、Nvidia/AI产业链重大事件）必须单独列出；黄仁勋/Nvidia高层变化为重点关键词。
5. 区分“已核实事实、市场可能的传导机制、尚未证实的推断/假设”；不得把相关性写成因果关系，不得仅凭标题判断方向。
6. 分别说明BTC和ETH的影响路径：美元/美债利率/流动性、全球风险偏好、科技股与纳指相关性、监管/ETF资金、加密行业自身风险；区分直接影响与间接情绪影响。
7. 报告提供正面/负面/中性事件、重要性、影响期限（即时/1-3天/1-4周）、BTC影响、ETH影响、确认数据及是否构成暂停交易条件。
8. 经济日历、ETF每日净流、CoinGlass清算和官方社交媒体动态若结构化来源未成功获取，标记未获取/不可用，不得用RSS标题冒充实时数据。
9. 新闻优先级关键词只作初筛，最终方向由分析确定；新闻不直接改变点位，不自动生成交易指令。消息面与技术面冲突时明确披露并下调信号可信度。
10. RSS覆盖不完整，逐源报告成功/失败并保留链接与抓取时间。


## 安全做空备选进场规则（SAFE-SHORT-ENTRY-V1，永久固定）
1. 若左侧反弹做空评分不足、结构不支持或风险收益不合格，报告不得只写“不推荐做空”；必须继续独立评估右侧确认型空单，分别给出“压力位确认做空”和“有效跌破后反抽做空”两类候选方案。
2. 压力位确认做空：先标出压力区与观察价；只有价格到达压力区后出现可验证的转弱证据（如关键周期收盘受阻/重新跌回压力区下方、冲高回落、量价转弱或结构性低点被破坏）才可列为确认进场。不得把触及压力位本身视为触发。
3. 跌破后反抽做空：先要求关键支撑被指定周期的闭合K线有效跌破；再等待反抽原支撑/突破位附近，确认收盘无法重新站回且出现卖压/拒绝信号后才考虑进场。未完成反抽确认不得追空。
4. 两类方案均必须给出具体入场区间、触发周期与收盘条件、止损价及结构失效理由、TP1、TP2、预估R倍数/盈亏比、取消条件；点位须基于本次新鲜数据计算，不得沿用旧报告价位或为凑数编造。
5. 明确区分“预埋观察价/提醒价”与“确认进场价”。观察价仅用于提醒，不代表可直接挂单；若需等待收盘确认，应明确写“条件单/提醒，不提前成交”。
6. 若左侧评分低于60分，仍只列观察价并注明“仅观察、不建议挂单”。右侧方案也须经过风险收益和结构有效性评估；不满足时明确写“无安全空单”，给出等待条件，不强行提供可执行单。
7. 优先考虑“跌破后反抽失败”这一确认路径，但不得机械固定；若压力位拒绝信号更清晰、止损更合理，可将其列为首选。若行情单边下跌且无反抽，不追空，等待下一结构。
8. BTC与ETH分别评估，不能因两者相关性而复制同一入场价/触发条件。消息面与技术面冲突、数据基差异常或采集失败时降低信号等级，必要时暂停给出可执行点位。
9. 报告在左侧策略不推荐时，仍需展示首选安全空单方案、次选方案（若存在）、触发/失效条件及“当前是否已触发”；任何方案均非自动交易指令，不代用户下单。


## 四类挂单策略独立权重（ORDER-STRATEGY-WEIGHTS-V2，永久固定）
1. BTCUSDT、ETHUSDT、NVDAUSDT分别评估四种挂单路径：左侧回调做多（left_pullback_long）、右侧突破确认做多（right_breakout_long）、左侧反弹做空（left_rebound_short）、右侧跌破确认做空（right_breakdown_short）。
2. 用户的核心目标是评估四种挂单策略的相对优先级。四类策略权重单独计算，在至少存在一个合格策略候选时，四项合计必须为100.0%；不得把“观望/no_trade”作为第五项混入或稀释四项权重。
3. 某策略不可用、结构不成立、风险收益不合格或缺少必要数据时，该策略权重为0，并明确列出原因。若四种策略全部不可用/不合格，则四项均标记“N/A（当前无合格挂单策略）”，不得为了凑足100%而编造权重或策略。
4. 四项权重按本次有效候选策略的相对质量分配；必须同时显示每项strategy_score（0–100）、strategy_weight_pct、信号等级、入场区间/触发价、止损、TP1、TP2、最差成交价R倍数和当前触发状态。权重只表示四种路径之间的相对优先级，不代表胜率、成交概率、绝对成功概率、仓位比例或资金分配。
5. 不得因为方向性分析中的“观望/中性”比例较高，就机械压低四种有效挂单策略的权重。方向判断与挂单策略评估是两个独立维度：方向权重可作为市场背景另行展示，但不得与四项挂单权重做加总、换算或强制对齐，也不得用方向观望比例替代四项策略排序。
6. “当前即时交易状态”必须另设独立栏目，明确区分：当前价是否适合立即成交、是否建议预埋左侧限价单、右侧条件是否已确认、是否只设置提醒/条件单、是否暂不挂单。观望是即时执行状态，不是第五个挂单策略权重。
7. 左侧多/空属于预埋限价策略：必须说明挂单区间、结构依据、止损、TP1/TP2、最差成交价风险收益比、撤单/失效条件，以及是否允许不经额外确认直接挂单。触及区域不等于必然成交或策略触发。
8. 右侧多/空属于确认型策略：必须分别列出突破/跌破确认周期、闭合K线条件、确认后回踩/反抽要求及计划进场区间。确认条件尚未满足时，只能标记为“观察/提醒/条件单待触发”，不得建议提前放置会在确认前成交的普通限价单。
9. 若左侧策略评分低于60，仍可列出其相对权重用于比较，但状态必须标记“仅观察，不建议挂单”；不得因其权重非零而暗示可执行。所有策略仍须满足结构有效、止损合理和TP1最差成交R不低于1.0等既有风险门槛，未通过者权重为0。
10. 数据覆盖不足、周期冲突或所有候选质量偏低时，必须降低信号等级并明确“当前不建议挂单/等待”，但不得把这类状态转换成第五项数字权重。报告与邮件必须使用相同四项权重和执行状态。
11. 四项权重必须独立于方向看多/看空/观望权重。若仍展示方向权重，三项合计100.0%，仅用于描述市场方向证据；不得要求左侧多+右侧多等于方向看多，也不得要求no_trade等于或大于方向观望。

## ChatGPT Actions lookup safeguard (permanent)
- For this repository's push-triggered collection, the authoritative lookup is the GitHub Actions runs page fetched through the GitHub browser URL: https://github.com/cfcf123/crypto-market-data/actions/runs .
- Do not use the dedicated commit-workflow-runs connector to decide whether a push run exists: that connector filters to pull-request-triggered runs and can return an empty list for a successful push run.
- Do not infer that Actions failed merely because a connector lookup returned no rows. Query the Actions runs page, match the newest run by exact head_sha == the manual-trigger commit SHA, path == .github/workflows/collect.yml, and event == push.
- A successful run must be verified through jobs, artifact metadata, artifact download, and the five-file integrity checks below. Report a connector/query limitation separately from a real workflow failure.
- For NVDAUSDT, Binance USD-M is the preferred source when reachable, but the user explicitly permits non-Binance perpetual venues. If Binance is unavailable, use the configured validated perpetual fallback (OKX/Bybit); always label the actual quote and candle source. Never label an OKX/Bybit quote as Binance USD-M.


## Balanced directional weighting and rebound correction (BALANCED-DIRECTION-MODEL-V1, permanent)
1. Replace the previous trend-dominant directional score with five evidence categories: multi-timeframe trend 25%, rebound strength 25%, price structure 20%, derivatives 15%, broader market context 15%.
2. De-duplicate correlated timeframes inside the trend category: macro (1M/1w/1d), swing (12h/4h), tactical (1h/15m) are grouped before aggregation; do not let seven correlated EMA/MACD votes count as seven independent confirmations.
3. Rebound strength must use actual recent closed-candle price change normalized by ATR, with RSI and MACD as secondary confirmation. Oversold RSI alone is not a bullish reversal; a strong positive rebound during a larger downtrend must materially reduce the short tilt and increase either long or neutral weight.
4. Price structure is scored separately from trend. Use available closed-candle structure/range evidence only; do not claim order-flow, VWAP, volume profile, or liquidity data unless collected.
5. Derivatives are contextual and bounded. OI level alone is not directional; funding and long/short positioning may provide only limited contrarian evidence. Market context must be explicitly sourced; if unavailable, mark unavailable rather than infer it from headlines or correlations.
6. Missing categories are not assigned invented neutral values. Renormalize only the available category weights, disclose category coverage, and increase neutral weight as coverage falls.
7. Calculate timeframe conflict across the five independent categories, not by counting correlated timeframes. Strong disagreement between long-term trend and short-term rebound should increase neutral weight and lower signal confidence rather than mechanically force a high short percentage.
8. Report two separate outputs: (a) directional weights long/short/neutral and (b) five strategy opportunity weights. Directional weights are evidence allocations, not win probabilities; strategy weights are not win probabilities, position sizing, or capital allocation.
9. Do not impose an arbitrary fixed ceiling/floor on long or short percentages. Strong counter-trend rebounds must be allowed to change the result; confirmed breakdown/rejection evidence may restore bearish weight.
10. Treat the new parameters as a transparent initial model, not a statistically optimized or backtested probability model. Preserve category scores, weights, coverage and conflict in output so future reports can be audited and recalibrated.


## 宏观经济日历与事件预警及点位优化（MACRO-EVENT-ALERT-V2，永久固定）
1. 每次 Task A 手动执行时，必须独立核验执行时刻起未来24小时内即将公布的美国重要宏观事件；不得用新闻RSS代替经济日历。重点覆盖官方非农NFP与失业率、CPI/核心CPI、PCE/核心PCE、FOMC利率决议/声明/记者会、美联储主席及票委重要讲话，并覆盖ADP、ISM、JOLTS、GDP、初请失业金等可能显著影响利率预期和风险偏好的数据。
2. 事件时间一律转换为新加坡时间（SGT，UTC+8），明确写出日期、星期和具体时间。每项尽可能列出事件名称、重要性、市场共识、前值及修正值、官方/可信来源链接、影响标的；尚未公布的实际值不得臆测。优先核对ADP、BLS、BEA、Federal Reserve等官方日历/公告，并用可信经济日历交叉核验。来源或发布时间无法确认时，明确标记“日历未核实”，不得猜测。
3. 对未来24小时内的事件必须在报告中主动预警，即使距离公布只剩几分钟也不得漏报。预警是风险提示，不是禁止交易指令。任务A仍必须完整给出BTCUSDT、ETHUSDT、NVDAUSDT的方向判断、四类策略独立评分/权重，以及有结构依据且通过风险门槛的入场、止损、TP1、TP2点位；不得因未来有事件而一律取消点位或将所有策略标记暂停。
4. 对事件公布前的候选点位采取更审慎的安全优化：优先选择有效结构中更远、更有缓冲的支撑/压力区域；检查事件瞬时波动是否容易扫损；必要时降低策略质量评分/挂单优先级、扩大合理的结构缓冲或要求更明确的确认。所有调整必须有ATR、结构位、波动或风险收益依据，不得随意把点位平移、扩大止损来伪造“安全”，不得破坏左侧至少1.25 ATR距离、入场区间±0.20 ATR、TP1最差成交价至少1R及其他既有风险约束。若没有符合条件的安全点位，应如实说明“无合格安全点位”，但仍展示可供观察的结构价位和触发条件。
5. 报告必须区分：可按当前条件预埋的左侧限价候选；只可设置提醒/条件单、须等收盘确认的右侧候选；以及因事件临近而建议降低优先级或暂缓新挂的候选。明确说明事件前挂单的额外跳空/滑点/瞬时波动风险，并提示用户自行评估已有订单；不代用户下单、撤单或修改订单。
6. 宏观事件公布后的时间规则：公布后0至5分钟（含第5分钟）标记“事件刚公布，短时反应观察中”。仍正常展示四类策略权重和具体条件点位，不得仅凭最初几分钟的单向波动机械改变策略方向；若出现异常波动、点差/基差失真或价格跳跃，可基于实际风险临时降低优先级或说明点位暂不适合执行。
7. 一旦事件公布已超过5分钟，该事件不再作为宏观预警事项，也不得仅因该事件继续暂停交易、降低策略评分、限制挂单或调整入场/止损/止盈点位。按正常技术结构、价格行为、成交量、衍生品和市场环境重新分析。已公布的实际数据及其可观察到的市场反应可以作为普通背景事实陈述，但不能单独构成持续的宏观交易限制。只有另有一项尚未发生且仍在未来24小时内的事件，才按第1至5条预警。
8. 对公布后超过5分钟的市场反应，可描述“数据方向—价格反应是否一致”，但不能让已过5分钟的事件本身继续改变点位。若用户要求专门研究事件冲击，可另行分析；这不改变 Task A 的默认规则。
9. 数据解释必须区分明显高于预期、明显低于预期和符合预期；ADP不得等同官方NFP。不得把“利多但价格涨幅很低”直接判定为利空，或把“利空但跌幅很低”直接判定为利多。若事件发生后5分钟内观察到反应钝化/反向反应，只作为短时观察标签；除非价格结构、成交量和其他证据独立确认，否则不得据此改变四类策略方向或点位。
10. 本规则取代旧版MACRO-EVENT-GATE-V1中所有固定的公布前3小时/2小时暂停、公布后30分钟/1小时暂停、等待15分钟及完整1小时K线后才恢复等宏观时间限制。不得继续引用或执行这些旧限制。与宏观事件无关的既有保护继续有效，包括基差异常、数据不可用、结构无效、止损/风险收益不合格、右侧收盘确认及左侧入场距离规则。
11. 若未来24小时经济日历无法可靠核验，必须明确披露具体缺失来源/事件，不得声称已完成核验；在重大事件时间无法排除时，保守标记事件日历不确定，并说明点位执行风险，但不得虚构事件或无依据地触发旧版固定暂停。
12. 邮件与聊天报告必须展示相同的未来24小时事件预警、SGT时间、事件状态、点位安全说明和执行状态。


## 左侧预埋距离升级（LEFT-ENTRY-DISTANCE-V2，永久固定）
1. 左侧回调多与反弹空必须分别基于本币种有效前低/前高结构计算，不得直接把现价上下平移成虚构挂单价。
2. 结构位与现价的最小间距从0.25 ATR提高至1.25 ATR；不足1.25 ATR时，该左侧策略标记“不可用/距离不足”，权重按现有规则处理，不得把近价挂单包装成左侧机会。
3. 入场区间由结构位±0.15 ATR调整为结构位±0.20 ATR；止损仍置于结构失效位之外，必须重新计算整个入场区间最差成交价的TP1风险收益比。TP1最差成交R低于1.0时，不得列为优先候选。
4. 1.25 ATR是最小间距，不是要求每次都必须产生左侧单；若有效结构距离更远，可按原有8 ATR上限和风险收益约束评估。若因此没有合格左侧机会，应如实标记不可用，不得降低门槛凑单。
5. 此项只调整左侧入场距离/区间，不改右侧突破与跌破确认逻辑，不改数据采集源、基差保护、止损框架、四策略独立权重或用户手动触发机制。
