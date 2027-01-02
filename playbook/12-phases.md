# 12 5 つのフェーズ

2027-01-02 のユーザーの定義。**つながっているが、独立している。** 読み手、型、合格の条件を、フェーズごとに別に持つ。

| # | フェーズ | 誰のために | 出すもの（次へ渡すもの） | 合格 |
| --- | --- | --- | --- | --- |
| 1 | **調査**：題材と書籍を読み、裏付けを取り、今の最先端の情報と組み合わせて整理する | 自分たち | `<slug>-guide/research/findings.json` と調査ノート | 分かったことごとに、裏付け 2 つ以上、反対の根拠、確かめた日がある |
| 2 | **実測**：最新のやり方・パターン・使う場面を測り、仕事にすぐ入れられる仕組みと、その効果を確かめる | 自分たちの仕事 | `<slug>-casestudy/research/patterns.json` と動く仕組み | 組み合わせの全部に結果か測らない理由がある。仕組みを入れる前後の差がある |
| 3 | **記事**：一番伝えたいことをストーリーにする。サイトごとに読み手・題・筋を決める | サイトごとの読み手 | Zenn・Qiita・note の記事 | 公開した記事を、ユーザーが読んで良いとする |
| 4 | **解説スライド**：調査から実測までを、根拠と論理の筋でまとめる | テックリーダー | ガイドのスライド | 読んだ人が、技術の判断とレビューをできる |
| 5 | **SNS**：得られた学びを一言で伝え、記事やスライドへ案内する | SNS ごとの読み手 | LinkedIn・Bluesky の投稿 | 一言で分かる。その SNS の文化に合う |

## 独立を守る決まり

- **前のフェーズからは、固まった成果だけを受け取る。** 作りかけのメモや会話は受け取らない
- **後のフェーズの都合で、前を変えない。** 記事に合わせて実測を削らない。測ったから、という理由で記事に載せない
- **足りなければ、依頼として出す。** 依頼された側は自分の基準で進め、答えが期待と違えば、頼んだ側が伝えることを変える
- **3 と 4 は並んで進む。** 同じ材料から別の物を作る。スライドを縮めて記事にしない、記事を伸ばしてスライドにしない
- 5 は、案内する先の記事かスライドが公開されてから始める
- フェーズごとに担当（サブエージェント）を分ける。渡すのは、この表の行と、前のフェーズの成果だけ

## 動かし方

```bash
bash scripts/flow.sh list    # いま何が、誰を待っているか。最初と、中断から戻るときに打つ
bash scripts/flow.sh start --lightflow=flows/<流れ> --log_id=<流れ>-<slug> --payload='{"slug":"<slug>"}'
bash scripts/flow.sh resume --log_id=<流れ>-<slug>
```

| フェーズ | 流れ | 止まって返事を待つ所 |
| --- | --- | --- |
| 1 調査 | `research` | 分かったこと、割れていること、まだ不明なこと |
| 2 実測 | `measure` | 測る組み合わせの一覧と費用 |
| 3 記事 | `article`（log_id は `article-<slug>`） | PR のマージと、公開した記事を読んだ言葉。**案や原稿への承認は求めない** |
| 4 スライド | `slides`（筋）→ `publish`（点検と公開、[07](07-publish.md)） | 筋の 1 枚。その後、公開 |
| 5 SNS | `article`（log_id と記録は `sns-<slug>`） | PR のマージと、公開した投稿を読んだ言葉 |
| 締め | `feedback`（[11](11-feedback.md)） | スキル集・ブランドの PR |

**流れが防ぐのは、工程の漏れと、順番の入れ違いだけ。中身がよいかは分からない。** AI の点数・順位・合否は、どの条件にも使わない（ユーザーが退けた題を、AI の審査は 1 位にした）。返事は Claude が写すので、写し間違いや早とちりは止められない。ユーザー本人の操作で止まるのは、PR のマージと、`publish` の公開の承認だけ。書籍の回は、これまでどおり `loop.py` で進める（[09](09-book-rounds.md)）。

## 記録の形

**1 調査** `research/findings.json`。status は `裏付けあり`・`割れている`・`不明`、kind は `書籍`・`標準`・`公式`・`論文`・`事例`・`実測`。

```json
{"question": "知りたいこと", "reply": "ユーザーの返事",
 "findings": [{"finding": "分かったこと", "status": "裏付けあり", "counter": "反対の根拠。無ければ、探した所",
   "sources": [{"kind": "書籍", "where": "書名 章 印刷ページ", "checked": "2027-01-02"}, {"kind": "公式", "where": "URL", "checked": "2027-01-02"}]}]}
```

**2 実測** `research/patterns.json`。要因の組み合わせを全部並べる。多すぎるときは、広く少ない回数で測ってから、差が出た所の `runs` を増やす。

```json
{"question": "分かっていないこと", "cost": "回数と費用の見積もり", "reply": "ユーザーの返事",
 "factors": {"形": ["文章", "標準"], "足す文": ["なし", "定義"]},
 "patterns": [{"at": {"形": "文章", "足す文": "なし"}, "runs": 5, "done": 5, "result": "0/5"},
              {"at": {"形": "標準", "足す文": "定義"}, "skip": "測らない理由"}],
 "adopt": {"what": "仕事に入れられる仕組み。無ければ、無いと分かった理由", "path": "examples/…", "effect": "入れる前と後の結果"}}
```

**3 記事・5 SNS** `.loop/flows/articles/<slug>.json`（SNS は `sns-<slug>.json`）。書き方は `kusaka-ai-skills` の `article-write`、査読は publishing-hub の `docs/self-review.md`。サイトごとの読み手と文化は publishing-hub の `docs/publishing-model.md` と `docs/social-editorial-guide.md`。

```json
{"inputs": ["<slug>-guide/research/findings.json", "<slug>-casestudy/research/patterns.json"],
 "ideas": [{"line": "伝えたいことの 1 行", "known": "同じ話を探した語と、見つけた物", "mine": "自分にしか言えない所", "when": "読み手が今週やる作業の名前"}],
 "picked": "3 問で残った line",
 "sites": {"zenn": {"persona": "読み手 1 人", "message": "伝えたいことの 3 文", "references": ["似た題材の、企業や公的機関の記事の URL"],
   "titles": ["選んだ案（全角 40 字まで）", "…", "…"], "opening": "冒頭の 2 段落", "draft": "articles/<slug>.md"}},
 "read_reply": "公開した後の、ユーザーの言葉のまま", "repo": "<publishing-hub の作業用の場所>", "pr": 0, "prefix": "<原稿の名前の共通の頭>"}
```

SNS では `inputs` に公開済みの記事かスライドの URL、`opening` に投稿の全文を書く。`ideas`・`titles`・`references` は要らない。記事だけを先に出すときは、publishing-hub の `lint/policies/channels.json` の `pending` に SNS を書く。公開した記事を直すときは、`read_reply` を消して `rewind --from_stage=entry` の後に `resume` する。

**4 スライド** `research/storyline.json`。

```json
{"decisions": ["読んだ人が下せる判断"], "review_points": ["読んだ人がレビューで見る点"], "reply": "ユーザーの返事",
 "steps": [{"say": "この順に言うこと", "because": "根拠の所在（findings か patterns の何番）"}]}
```
