# Submitting to the benchmark.asia leaderboards

Vietnam AI Index is an initiative of **GenAI Fund**: [genaifund.ai](https://genaifund.ai/) · [LinkedIn](https://www.linkedin.com/company/genai-fund/home/).

## Public leaderboard (self-run answers, graded by the team)
1. Answer every question of the public set with `vnbench law answer` (closed book; add `--tools` for the tool-use track).
2. Check the file: `vnbench law check --items test.jsonl --answers answers.jsonl` must report 0 problems and 0 missing ids.
3. Send `answers.jsonl` through the submission page on benchmark.asia with: model name and version, provider, weights
   (open / closed), the exact settings (temperature, max tokens, reasoning effort), the date you ran it, and for tool use the
   search backend. One JSON object per line: `{"id": "law-...", "answer": "..."}` (other fields are kept but not used).
4. The team grades the file with the official judge and publishes the row, marked "self-run". Your own `vnbench law judge`
   score should match within the judge's run-to-run noise.

## Private leaderboard (official, run by the team)
- Provide model access: an OpenAI-compatible endpoint + key on no-training, no-retention terms, or open weights.
- The team runs the private ranking set, grades the answers, and publishes aggregate numbers only (no private questions or answers).
- Limited runs per model version; results are dated. Public and private scores are not compared with each other: the questions differ.
