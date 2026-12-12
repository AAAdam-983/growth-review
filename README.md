# Growth Review

一款 B2B SaaS 增长实验评审台。把激活率、客服成本和实验质量放进同一份决策备忘录，让产品、增长和运营可以用同一套证据决定下一步。

**[在线试玩](https://aaadam-983.github.io/growth-review/)** · [上游与许可证](THIRD_PARTY.md)

![Growth Review 的实验判断、区间和决策备忘录](assets/preview.png)

## 产品与运营

- **产品问题**。新手清单能否提高工作区激活率，同时控制新增客服需求？样例把首次有效操作作为激活事件，一个工作区在每项指标中最多计一次。
- **决策前置**。实验开始前定义每组样本量、最低值得推广的提升和客服接触率上限。默认样例用 +2.00 个百分点的激活提升和 +1.50 个百分点的客服护栏。
- **运营动作**。五种情况分别给出分阶段发布、停止、迭代、等待样本或检查分流。批准后可从 10% 推广，并在扩大发布前复查客服指标。
- **样例对照**。线上工作台可以切换五组合成实验，查看不同决策和对应证据。分群结果标为探索性读数。

## Agent 工作流

```mermaid
flowchart LR
  S[Experiment counts] --> G[Deterministic checks and verdict]
  G --> W[Memo writer]
  W --> V[Evidence and action evaluator]
  V -->|Revise with feedback| W
  V -->|Pass| M[Decision memo]
  V -->|Attempt limit| T[Verified template]
```

服务端计算固定时点的 50/50 样本比例检查，以及两个独立比例之差的 95% Newcombe–Wilson 区间。分流异常和样本不足优先阻断发布判断。通过完整性检查后，正向决策要求激活差值置信区间下界达到最低实用提升，同时客服差值置信区间上界低于或等于护栏。

Claude 通过结构化工具选择证据和允许的运营动作。评审器检查其选择，最多反馈三轮。统计值、结论和最终展示文本来自服务端。

## 运行

Python 3.11+。下列命令从仓库根目录运行。

```bash
python -m pip install -r requirements.txt
python -m uvicorn growth_review.server:app --host 127.0.0.1 --port 8081
```

打开本地 [评审台](http://127.0.0.1:8081/) 或 [OpenAPI 文档](http://127.0.0.1:8081/api/docs)。本地评审台支持输入两组汇总样本。浏览器试玩使用预先生成的合成数据。

| API | 用途 |
| --- | --- |
| GET /api/scenarios | 列出演示案例及完整结论 |
| POST /api/experiments/{id}/review | 复审样例，可接 Claude |
| POST /api/analyze | 验证提交的两组汇总数据，生成评审 |

安装 `requirements-live.txt`，在服务器环境中设置 `ANTHROPIC_API_KEY` 和 `ANTHROPIC_MODEL`。连接后，评审台会提供 **Review with Claude**。模型接收已汇总的决策证据，服务端持有密钥。

```bash
python -m growth_review review
python -m growth_review export
python -m unittest discover -s tests -v
```

## 改造范围

基于 Anthropic Cookbook 的生成、评审、反馈循环，加入固定最大轮数、结构化输出、证据与动作校验，以及规则回退。实验统计、决策条件、五类测试场景、API 与界面为 Growth Review 的项目实现。固定上游版本及署名见 [THIRD_PARTY.md](THIRD_PARTY.md)。

*English summary.* Growth Review combines fixed-horizon A/B decision rules, product guardrails, and a Claude writer constrained by an independent evaluator.
