# 11 学びを戻す

回で得た学びを、次に使う場所へ戻す。記事が出た後に始める。戻し忘れを防ぐために、[Lightflow](https://github.com/google/lightflow) の流れ（`flows/feedback/`）で閉じる。書籍の回は使わない（09 のまま）。

## 戻し先は 4 つ

| 戻し先 | 戻すもの | 戻さないもの |
| --- | --- | --- |
| このキット | 考え方は `principles/`、手順は `playbook/`、つまずきは `playbook/08`、一覧は `examples/projects.md` に 1 行 | その回だけの誤字・事実の誤り |
| kusaka-books（索引、非公開） | 公開したリポジトリと記事、実測で確かめた主張（「反証」「判定できず」も） | 公開していないもの |
| kusaka-ai-skills | ほかの仕事でも使う手順・基準。測った結果か、レビューの指摘で裏づけたもの | 本だけが根拠の規則 |
| kusaka-brand | 見た目・語調・図の作法。測った結果で裏づけたもの | 手順 |

書き方と裏づけの条件は、[09 の「学びの戻し方」](09-book-rounds.md)と同じ。違うのは次の 1 つ：**PR のマージも却下も、ユーザーが行う**（`loop.py merge` は使わない）。作業は `git worktree` で分け、手元の本体のフォルダに触らない。

学びは、まず「ほかのどこに同じ欠陥があるか」で探す。例：承認の書き方を測った回では、スキル集を「承認」で検索して、同じ書き方の手順を見つけた。

## 手順

1. `rounds/feedback/<slug>.json` を書く。4 つの全部に、戻したもの（`returned`）か、戻さない理由（`none`。何を見て、なぜ戻さないか）のどちらか 1 つを書く

```json
{"repos": ["<slug>-guide", "<slug>-casestudy"],
 "targets": {
  "tech-study-kit": {"returned": ["playbook/08-lessons.md"]},
  "kusaka-books": {"returned": ["<主張の id>"]},
  "kusaka-ai-skills": {"returned": [33]},
  "kusaka-brand": {"none": "見た目・語調・図の作法に関わる学びが、この回には無かった"}}}
```

2. 流れを始める。止まったら、理由を直して `resume`

```bash
bash scripts/flow.sh start --lightflow=flows/feedback --log_id=feedback-<slug> --payload='{"slug":"<slug>"}'
bash scripts/flow.sh resume --log_id=feedback-<slug>
bash scripts/flow.sh rewind --log_id=feedback-<slug> --from_stage=sort    # 仕分けを変えたとき。続けて resume
```

| 段 | 通る条件 |
| --- | --- |
| sort | 4 つの全部に、`returned` か `none` がある |
| books | 索引の `main`（push 済み）に、リポジトリと主張の全部がある |
| prs | PR が全部、マージか却下になった。**ユーザーが GitHub で決める**。開いている間は終了コード 5 で止まる |
| close | 記録・戻したファイル・`examples/projects.md` の行が、キットの `main` にある |

- 流れは読むだけで、書き込みもマージもしない
- **学びの中身がよいか、理由がもっともかは見ない。** 見るのは、書いたかと、届いたか
- 試用中：流れが止めた戻し忘れを、記録の `caught` に 1 行ずつ書く（無ければ空の一覧）。続けるか、広げるかは、それで決める
