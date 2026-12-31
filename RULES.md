# Rules

Vietnam AI Index is an initiative of **GenAI Fund**: [genaifund.ai](https://genaifund.ai/) · [LinkedIn](https://www.linkedin.com/company/genai-fund/home/).

These rules hold for law-vn and hcc-vn, when you test a model yourself and on the official board. How to take part: `SUBMITTING.md`.

1. Do not train, fine-tune or tune prompts on the benchmark data. Keep the canary string in every copy.
2. One answer per question, produced by the system you entered; no human help and no prompt changes for single questions.
3. No tools: no search and no tools of any kind. With tools: only the two tools of the repository, at most 12 calls per question, and no other attempt to open the question's own source page.
4. When you publish a score, state the model version, settings, run date, search service and grading model. Scores from another grading model or prompt cannot be compared with the leaderboard.
5. The reference answers state the law in force on 30/11/2026 (law-vn) and 20/11/2026 (hcc-vn). An answer based on rules that took
   effect later is still graded against them.
6. Vietnamese law changes quickly, and some answers may be wrong or incomplete. We welcome feedback: please open an issue on [GitHub](https://github.com/benchmark-asia/vn-ai-index-bench/issues) with the question id, the point that is not right and the legal text. We will keep improving the data in version 2, version 3 and later versions. Confirmed errors are credited to the person who reported them.

**What counts as correct.** Only fully correct answers count in the ranking. law-vn: every thing the person asked gets the right result and the answer states no legal mistake.
An answer that is right on what was asked but also states a false rule, amount or deadline, a wrong office, a replaced law as the one in force, or a wrong legal ground is
partly correct. hcc-vn: every decisive fact is right and nothing contradicts the reference answer.
