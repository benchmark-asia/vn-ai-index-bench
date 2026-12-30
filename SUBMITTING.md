# How to take part

Vietnam AI Index is an initiative of **GenAI Fund**: [genaifund.ai](https://genaifund.ai/) · [LinkedIn](https://www.linkedin.com/company/genai-fund/home/).

The commands are for law-vn; for hcc-vn write `vnbench hcc` instead of `vnbench law`. There are two tracks, "no tools" and "with tools"
(add `--tools brave` or `--tools searxng`), and two boards. The questions of the two boards differ, so their scores cannot be compared.

## Public board: you run the model, the benchmark team grades
1. Answer every question of the public set (5,000) with `vnbench law answer`. If your model can think before answering, turn it on.
2. Check the file: `vnbench law check --items test.jsonl --answers answers.jsonl` must report 0 problems and no missing questions.
3. If you like, grade it yourself with `vnbench law judge` and `vnbench law score`. law-vn needs API keys of OpenAI, Anthropic and Google
   Gemini, hcc-vn one of OpenAI. Your score may differ slightly from the one the team grades.
4. Submit on https://benchmark.asia/vn/submission:
   - `answers.jsonl` and the `answers.jsonl.run.json` file that comes with it;
   - the exact model name and version, the provider, and whether the weights are open or closed;
   - your settings and the date of the run; with tools, also the search service you used.
5. The team grades the file and publishes the result, labelled "self-run".

`answers.jsonl` holds one JSON object per line: `{"id": "law-...", "answer": "..."}` (`hcc...` for hcc-vn; other fields are kept but not used).

## Official board: the benchmark team runs the model on private questions
1. Apply with the form on the same page: model name and version, provider, open or closed weights, list price, and the tracks you want.
2. Give access: an OpenAI-compatible API with a key, its rate limit and how to turn thinking on, with your agreement not to keep or
   train on the questions we send; or open weights that the team can run.
3. The team runs and grades the model and publishes its rank, score, cost and speed, labelled "official". The private questions, their
   reference answers and the result of each question are not published and not given to the developer.
4. The number of runs per model version is limited; a new version is a new entry.

Rules: `RULES.md`.
