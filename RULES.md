# Rules

Vietnam AI Index is an initiative of **GenAI Fund**: [genaifund.ai](https://genaifund.ai/) · [LinkedIn](https://www.linkedin.com/company/genai-fund/home/).

1. Do not train, fine-tune or tune prompts on the benchmark data (public or anything learned from the private leaderboard).
   Keep the canary string in every copy; a model that reproduces it has seen the data.
2. One answer per question, produced by the system as submitted (no human in the loop, no per-question prompt changes).
3. Closed book: no retrieval, no tools. Tool use: only the two tools of this repository, at most 12 calls per question;
   do not look up the question's own source page in any other way.
4. Report the exact model version, settings, run date, search backend (tool use) and judge model with every number you
   publish; numbers made with another judge or prompt are not comparable with the leaderboard.
5. Keys state the law in force on 30/11/2026 (law-vn) and 20/11/2026 (hcc-vn). Answers that apply later law are graded
   against these keys.
6. Some answers may be wrong or incomplete, and we welcome feedback. Open an issue with the question id, the decisive fact and
   the legal text (document + article); confirmed errors are fixed in version 2, version 3 and later versions, and credited.
