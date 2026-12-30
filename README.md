# vn-ai-index-bench

Vietnam AI Index is an initiative of **GenAI Fund**: [genaifund.ai](https://genaifund.ai/) · [LinkedIn](https://www.linkedin.com/company/genai-fund/home/).

Run, grade and score a model on the **Vietnam AI Index** benchmarks of **GenAI Fund** with the same prompts, tools, limits and
judges as the official leaderboard on benchmark.asia. Code only (MITNC-1.1); the data is on Hugging Face (gated, CC BY-NC 4.0).

| benchmark | what | data | status |
|---|---|---|---|
| **law-vn** | real legal questions of Vietnamese people, keys per the law in force on 30/11/2026 | [benchmark-asia/law-vn](https://huggingface.co/datasets/benchmark-asia/law-vn) (public 5,000, gated) | this release |
| **hcc-vn** | questions about Vietnamese administrative procedures (competent agency, deadline, fee, papers; real questions to agencies), keys per the law in force on 20/11/2026 | [benchmark-asia/hcc-vn](https://huggingface.co/datasets/benchmark-asia/hcc-vn) (public 5,000, gated) | this release |

## Install
```bash
pip install -e ".[parquet]"           # Python 3.10 or later
```

## law-vn in three steps
1. **Get the data**: accept the terms of [benchmark-asia/law-vn](https://huggingface.co/datasets/benchmark-asia/law-vn) on Hugging Face,
   then download `data/test.jsonl` (or `.parquet`), e.g. `hf download benchmark-asia/law-vn --repo-type dataset --local-dir law-vn`.
2. **Answer** with any model behind an OpenAI-compatible endpoint (OpenAI, vLLM, OpenRouter, ...):
   ```bash
   export MY_KEY=...
   vnbench law answer --items test.jsonl --model my-model --base-url https://my-endpoint/v1 --api-key-env MY_KEY \
       --out answers.jsonl --resume
   ```
   No tools ("closed book" in the code): the official system prompt, one answer per question; an empty answer, or one cut at the output limit
   or by the provider's content filter, is asked once more (the official no-answer rule). With tools ("tool use" in the code): add `--tools brave` (env `BRAVE_API_KEY`) or `--tools searxng`
   (env `SEARXNG_URL`): web search + open page, at most 12 tool calls, the question's own source page blocked.
3. **Grade and score** with the official judge (law-judge-v8; `gpt-6-luna`, and `gpt-6.1-sol` for the question sheets, through
   the OpenAI API, env `OPENAI_API_KEY`; `claude-haiku-5-5` as the second judge through the Anthropic API, env `ANTHROPIC_API_KEY`;
   `gemini-4-hydrogen` as the third through the Gemini API, env `GEMINI_API_KEY`):
   ```bash
   vnbench law judge --items test.jsonl --answers answers.jsonl --out graded.jsonl --resume
   vnbench law score --items test.jsonl --graded graded.jsonl --system-id my-model
   ```
   The judge works in five steps: (a) a **sheet** per question, written once from the question and its key before any answer is
   seen: what the person asks and the right result of each part (`--sheets` keeps them, so every system you grade is graded
   against the same sheets; they are made by your judge call, so scores are close to, not identical with, the leaderboard's);
   (b) two votes compare the answer with the sheet, a third when they differ; (c) every answer is read
   blind, up to three times, by a judge of another maker; when it agrees with the votes, the grade stands; (d) otherwise a stronger
   model of a third maker reads the answer with the same instruction, without seeing what the first two said, and decides alone. It is
   asked in both directions, so a correct grade can fall and a refused answer can become correct. One exception: an answer refused because of the document the
   person asked for stays refused; (e) an answer that is right so far, but on which a reader noted a possible false statement, is
   opened once more by the third maker's model. A real legal mistake makes it "partial": a false rule, amount or deadline, a wrong
   office, a replaced law used as the one in force, or a wrong legal ground. Leaving something out, extra information the key does
   not speak of, and a slip in an article number do not count. This step can only lower a grade.
   The score row has the leaderboard's format: `strict_pct` (THE ranking metric: % correct),
   `half_credit_pct` (correct + 0.5 x partial), and the same per topic.
   A score covers the whole public set (5,000 questions): `score` stops if any question has no grade, so answer and
   grade the rest first (`--resume`). `--partial` prints the row anyway, marked `"official": false`; it is not a
   leaderboard score.

**Foreign-script rule (both benchmarks, since 03/12/2026, `foreign-script-1`).** After the judge, an answer that writes words
in another script (Han, kana, hangul, Cyrillic, Thai, Arabic, Devanagari) in place of Vietnamese is graded wrong, whatever the
judge said, as on the official leaderboard. The graded row keeps the judge's verdict in `verdict_before` and lists what was
found in `script_penalty`; no extra judge call. CJK punctuation is not counted. `script_penalty` lists the script names (`scripts`) and the distinct foreign runs found
(`chars`). On the leaderboard: law-judge-v8 + `foreign-script-1` and hcc-judge-v13 + `foreign-script-1`. Code: `vnbench/script_rule.py`.

## hcc-vn
The same three steps with `vnbench hcc` and the [benchmark-asia/hcc-vn](https://huggingface.co/datasets/benchmark-asia/hcc-vn) data:
```bash
vnbench hcc answer --items test.jsonl --model my-model --base-url https://my-endpoint/v1 --api-key-env MY_KEY --out answers.jsonl --resume
vnbench hcc judge  --items test.jsonl --answers answers.jsonl --out graded.jsonl --tables tables.jsonl --resume
vnbench hcc score  --items test.jsonl --graded graded.jsonl --system-id my-model
```
The hcc-vn judge (hcc-judge-v13, default judge model `gpt-6-luna`, reasoning effort high) works in three steps:
1. a **grading table** per question (the asked points, the decisive facts that answer them, side facts, and the action
   facts the official answer states: who files, where / to whom, the deciding authority, the fee, the asker's own
   deadline), made once from the question, the official answer and its decisive facts, before any answer is seen;
   `--tables` keeps them, bound to the key and table version, so every system you grade is graded against the same tables
   (the tables are made by your judge call, so scores are close to, not identical with, the leaderboard's);
2. each answer is graded against the table; a "wrong" is graded again and a split is settled by a third grading; an
   answer that sends the asker to another filer, office, authority, fee or deadline INSTEAD OF an action fact (with a
   sentence quoted from the answer) is wrong, even when the question did not ask for it; leaving it out costs nothing;
3. a "partial" is read again point by point three times, each reading ruling on every contradiction the first grading
   found; it becomes "wrong" when most readings find an action fact stated otherwise, and "correct" when most readings
   find every decisive point stated with no contradiction upheld.
Some official results were graded with earlier versions of these rules (v10, v12).
Only "correct" counts (strict accuracy); the foreign-script rule above applies. Prompts: `vnbench/hcc/prompts.py` (the answer prompt is dated 20/11/2026, the
date of the law the keys state, with and without tools; the official runs without tools were dated 18/11/2026, and five of the runs with tools 21/11/2026). The tool-use
track uses the same tools and limits as law-vn. The public and private halves are not equally hard: about half of the
private ranking set are combined questions (two or three facts, all must be right), every public procedure question asks
one fact; compare public and private scores only on the same question type.

## What is fixed (do not change it if you want comparable numbers)
- `vnbench/law/prompts.py` and `vnbench/hcc/prompts.py`: the answer prompts (law date 30/11/2026 for law-vn, 20/11/2026 for hcc-vn), the tool note, the tool definitions and limits, the judge
  prompt. A different judge model gives different numbers: report the judge you used.
- Verdicts, only **correct** counts. law-vn: correct = every thing the person asked gets the right result and the answer states no
  legal mistake (also no replaced or wrong law as its ground); partial = only some of it is right, or all of it with such a mistake; wrong = none of it is. hcc-vn: correct = every decisive fact right and nothing
  contradicted; partial = some decisive points right, others missing, vague or wrong; wrong = a decisive point wrong, or the question not answered.
- Tool use: the official runs used an in-house Google search service; results from another search API differ, so tool-use
  numbers you produce are "same protocol, your search service". A redirect that lands on the source page is refused too.
- Input: this tool asks law-vn models `question_with_date` (the asking date in front of the question; the asker's facts are as of
  that date, the law as of 30/11/2026). The law-vn boards published in 2026 asked the question without that date, so your numbers may
  differ a little.
- Generation settings are yours, not a matched copy of the official runs: the official direct-API runs used high reasoning
  effort (`--reasoning-effort high`); other provider fields go in `--extra-body`. Both are recorded.
- Run identity: every answer row carries `run_fp`, the hash of model, endpoint, prompt, track, search backend, generation
  settings and data file (full record in `<out>.run.json`). `--resume` continues only the same configuration and refuses
  another; a new run never appends to an existing file. Every grade carries the hashes of the answer, the key and the judge
  configuration; `judge --resume` grades again whatever changed, and `score` refuses a file graded by two judges.

## Keys can be wrong
Vietnamese law changes quickly, and some answers may be wrong or incomplete. We welcome feedback: please open an issue on [GitHub](https://github.com/benchmark-asia/vn-ai-index-bench/issues) with the question id, the point that is not right and the legal text. We will keep improving the data in version 2, version 3 and later versions.

## Official leaderboard
The numbers on benchmark.asia are always graded by the benchmark team. Public board: you run your model on the 5,000 public
questions and send the answers. Official board: the team runs your model on private questions, through access you provide. How to
take part: `SUBMITTING.md`; rules: `RULES.md`. The questions of the two boards differ, so their scores cannot be compared. The models that
grade (GPT-6 Luna; for law-vn also GPT-6.1 Sol, Claude Haiku 5.5 and Gemini 4 Hydrogen) are ranked models too.

## Licence
Code: MIT + No Capture License, MITNC-1.1 (`LICENSE`; https://github.com/the-shop/mitnc). Everyone except the "Excluded Parties" of its
section 2 has the rights of MIT, commercial use included. "NC" means No Capture, not NonCommercial; the licence is source-available, not OSI open source.

Data: see the dataset card (CC BY-NC 4.0; question text belongs to its original publisher; do not train
on it; keep the canary string).
