# 記事の執筆の担当への指示（雛形・publishing-hub）

```
Write the body of <one of: the Zenn article (canonical) / the Qiita article / the note article> in E:\Github\publishing-hub for <テーマ>. The social posts are a separate job, done after the article is live.
MANDATORY: read AGENTS.md and CLAUDE.md first and follow them exactly (new branch feat/<slug>-article; never
push to main; LF; AI disclosure at the top; no work-environment paths; Co-Authored-By trailer; run
npm run check / social:validate / npm test; do NOT write fact_review / cold_read records). Read
docs/social-editorial-guide.md, lint/policies/*.json, and the previous pair as a model
(articles/<前回の slug>.md + its derivatives + social post + review records). Register the two new repos in
lint/policies/review.json like the previous entry.
Sources (the only allowed facts): the guide repo (README, deck text, research/notes, research/reviews) and the
case-study repo (README, results/summary.md, results/*.json, catalog docs). Count numbers from the result
files, say what a count counts, keep conditions attached to numbers, distinguish real products from mocks,
label untested recommendations, and do not claim artefacts that do not exist.
Already decided, do not change: <伝えたいことの 1 行／題／冒頭の 2 段落／読み手 1 人>. Follow the steps and the "本文" section of
.claude/skills/article-write (SKILL.md, references/editorial-standard.md); where they differ from this prompt, the skill wins.
Read two model articles to the end first: <手本の記事の URL 2 本>. Write straight through to the end, so that each paragraph makes
the reader want the next. Leave out anything the one message does not need, however costly it was to obtain. Put method, conditions
and limits in one place after the story; only a condition that reverses the conclusion goes where the claim is made.
Wording (what reviewers kept finding): name things instead of counting them ("the other five", "the 11 rules" mean
nothing to a reader who has not seen the list); define a number (what, out of how many) where it first appears; one name per thing, the same name in the article, README and slides; the text
to copy and the commands must be the shipped files, run in an empty folder; before the first step, say in one sentence the setup that was
measured (what was given, environment, version) and what it needs to run, and whether a derivative recommends a different
form; write a causal link ("as a result", "because") only when a result shows it, and check what a tool does in its code or
output; for each fork in a procedure (it does not improve, an input is missing, another OS) write the next command and run
it once, or say it is unchecked; no traces of the making (review rounds, step names, "as noted earlier").
Links to offer at the end: web slides, both repos. Set publication switches on the branch (Zenn published: true; Qiita private: false;
note status: ready) — publishing happens only when the human merges.
Commit on the branch, do not push. Report: branch, files, check results, uncertainties (under 300 words).
```

査読（事実の査読・読者役）は原稿ごとに別の担当へ。指示書は publishing-hub の `scripts/review/prompts/`。正本（スライド・README・結果）を直したら、査読の記録の `source_quote` が、直した後の正本にそのままあるかを機械で突き合わせてから出す。
