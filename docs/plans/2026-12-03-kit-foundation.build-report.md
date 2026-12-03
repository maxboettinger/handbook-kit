# superlite build report

projection: fixed forecast saved at lint 2026-12-03T10:31:15 (plan edited since); partial forecast: 7 of 14 tasks (only those compared; wall-clock and agents not compared)

                         Projected    Actual  Delta
wall-clock (min)               n/a      46.7  n/a
agent cost (USD, +rework)      2.45      2.71  +0.25 (+10%)
task-minutes                  34.0       5.2  -28.8 (-85%)
agents                         n/a        53  n/a
cost split: agents $2.01, rework $2.72, coordinator n/a, total $4.73
concurrency: peak 9 at once (projected 7); critical path actual T0 T3 T8; projected T5 (6.7 min)
model mix: sonnet 14 tasks $4.73
quality: tests 219 passed, 0 failed; first-time pass 7/14 (50%); rework dispatches 21; open incidents 0

task  model      pred  actual  delta             cost
T5    sonnet      6.7     1.1  -5.6 (-84%)     $0.422  first-time miss
T4    sonnet      5.3     0.9  -4.5 (-84%)     $0.579  first-time miss
T6    sonnet      5.1     0.8  -4.3 (-84%)     $0.705  first-time miss
T7    sonnet      4.9     0.6  -4.2 (-87%)     $0.131
T2    sonnet      5.0     0.8  -4.2 (-83%)     $0.625  first-time miss
(+9 smaller misses; `sl report --json` lists all)

takeaway: partial forecast 7 of 14; cost 10% over; biggest miss T5; biggest cost miss T5 (-$0.17)
