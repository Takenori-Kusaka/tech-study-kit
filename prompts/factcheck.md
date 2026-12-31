# ファクトチェックの担当への指示（雛形・観点を分けて並列。自分の実測がある回は 4 人）

```
Fact-check the Japanese deck text E:\Github\<slug>-guide\research\deck_text.md (slide text + speaker notes,
slide numbers S1..Sn) from the angle: <標準 | 製品 | 書籍と機関 | 実測>.
Do not edit files. Open primary sources (standards with section numbers, official product docs, authority
documents; for books use the mapping notes research/notes/10–13 — the book PDFs are in research/books/ and
must not be quoted beyond 15 words).
Angle details:
- 標準: section numbers, MUST/SHOULD vs MAY, draft versions, ordering of steps, what a spec does not say.
- 製品: defaults, limits, lifetimes, names, recent changes; give the doc URL and its last-updated date.
- 書籍と機関: printed page numbers vs claims; whether an authority document is normative or a recommendation
  and for whom; books cited as principle (考え方) vs rule.
- 実測 (sources: the case-study repo's results/ and design/): recount every number from the result files; each
  number says what was counted, out of how many, under which condition. The wording must not go beyond the
  verdict: "no difference found" is not "no difference"; a breakdown looked at afterwards is not a planned test;
  one model or one product is not "small models" or "tools" in general. What is recommended must be the same
  thing that was measured (same text, same place, same version), or say 未検証 where it is recommended.
  Results that went against the claim must be as easy to find as those that support it. Work in both directions: from
  the slide to the result files, then from the result tables back to the slides (for every condition shown, its worse
  values, crossed guard lines and strictest count; once, where the main number first appears or on the recommendation slide). List the main comparison from every slide side by side: same value,
  same denominator? Check sentences without numbers too: causes, what was compared, what a tool looks at, done vs
  planned. Open the items behind a coined name and see whether the name fits. Read the instruction given to the subject
  next to the scoring rule: does it teach the answer? For studies by others, open the original, not our notes.
Report in Japanese, max 1,200 words: each finding = slide number, the wrong text (short), why (source URL +
section), the fix (prefer in this order: delete, reword, replace, add; add only if the reader would be misled
or could not act without it, and then name what to cut; mark numbers and claims in your own fix that you did not check as 未確認), severity (誤り/不正確/補足). Most important first. List what you did not check.
```

反映した結果は `research/reviews/factcheck-<日付>.md` に残す（指摘ごとに「直した／直さない理由」）。
