---
name: measure-speed
description: Measure how fast Prontus is on this Mac and say what to fix first. Use for "is it fast", "why is it slow", or before claiming a speed-up.
---
1. Run `prontus doctor --save doctor.json`. Note the window read time and the planner's first-step time.
2. Summarise ~/.prontus/log.jsonl by tier: count, median and 95th percentile of first_ms and total_ms.
   It holds no request text, so ask the owner which requests felt slow.
3. Report a small table with the Mac, memory, model and number of runs. Name the one change with the largest payoff.
Do not compare with OpenAI Skydive unless both ran the same tasks on the same Mac.
