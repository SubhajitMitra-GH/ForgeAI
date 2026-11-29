## Spike: `qwen3.5:9b`, 3 reps per task

| Task | Avg seconds | Correct | Failed after retries |
|---|---|---|---|
| extract | 10.1 | 3/3 | 0/3 |
| answer | 4.3 | 3/3 | 0/3 |
| refuse | 6.8 | 3/3 | 0/3 |
| judge(wrong answer) | 9.6 | 3/3 | 0/3 |

- Extra calls caused by invalid output (retries): 0
- Output speed: 9.8 tokens/s overall (incl. prompt reading)
- Embedding 30 chunks: 0.9s

