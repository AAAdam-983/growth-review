# Upstream attribution

The campaign analysis uses Kevin Hillstrom's [MineThatData E-Mail Analytics and Data Mining Challenge](https://blog.minethatdata.com/2008/03/minethatdata-e-mail-analytics-and-data.html), accessed through the [scikit-uplift release](https://github.com/maks-sh/scikit-uplift-data/releases/tag/hillstrom-v1). Only derived aggregates are included. The split, audience policies, cost assumptions and interactive analysis are additions to this project, developed with Codex assistance.

The memo workflow adapts the Anthropic Cookbook's evaluator-optimizer pattern at [`5484c26`](https://github.com/anthropics/claude-cookbooks/blob/5484c267fba9131143ec5490643ad424faba18b4/patterns/agents/evaluator_optimizer.ipynb). Copyright (c) 2023 Anthropic. The applicable MIT license is preserved in [LICENSE](LICENSE).

The generator/evaluator loop is used in `growth_review/optimizer.py`. The experiment model, interval calculations, decision rules, scenario dataset, constrained Claude writer, API, and review interface were implemented for Growth Review.
