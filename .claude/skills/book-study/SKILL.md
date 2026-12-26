---
name: book-study
description: books/ の本を 1 冊ずつ、問い直し・最新の技術での実測・ガイド・記事の公開まで無人で進める回の、1 工程を受け持つ。Orca の定期実行から「/book-study auto」で呼ばれる。ユーザーが「本の回の状況」「書籍の記事化を止めて・再開して」「Docswell をまとめて公開して」と言ったときにも使う（status / pause / resume / approve / docswell）。
argument-hint: auto | status | pause | resume | approve | docswell
---

# /book-study — 書籍の回の 1 工程

引数: $ARGUMENTS

道具: `python E:/Github/tech-study-kit/scripts/book-loop/loop.py`（以下 `loop.py`）。

| 引数 | すること |
| --- | --- |
| `auto` | 下の「無人の 1 工程」 |
| `status` | `loop.py status` を実行し、いまの本と工程、済んだこと、待ち、人の作業を短く伝える |
| `pause`・`resume` | `loop.py pause`・`loop.py resume`。止めても、動いているセッションは終わらない。そのことも伝える |
| `approve` | ユーザーが公開前の確認を終えたとき。直してほしい点があれば、先に直して見せ、指摘を `<slug>-guide/research/reviews/user-<日付>.md` に残す（s13 で道具へ戻す）。ユーザーが公開してよいと言ったら `loop.py approve` |
| `docswell` | `playbook/09-book-rounds.md`「Docswell は、後でまとめて公開する」の 3。ユーザーがいる前提で、ログインを確かめてから始める |

## 無人の 1 工程（auto）

見ている人はいない。質問せず、計画の承認も待たない（AskUserQuestion はフックが止める。EnterPlanMode は使わない）。

1. `loop.py claim` を実行する。`claimed: false` なら、何もせずに終わる。ほかのセッションが動いている。出力の `held` に本があれば、その本ごとに `loop.py published --book <id>` を 1 回流す（Zenn の上限で待っていた記事が出たかの確認。まだでも、自分の工程を進める）
2. 読む：`playbook/09-book-rounds.md`（自分の工程）、`playbook/10-unattended-defaults.md`、`playbook/08-lessons.md`、`principles/README.md` から工程に要るもの。続いて `<slug>-guide/research/plan.md` の「進捗」と `research/decisions.md`、git のログ
3. タブの名前は `loop.py` が付ける。自分で `orca terminal rename` を使わない（`--terminal` を省くと、ユーザーが見ている別のタブの名前が変わる）
4. 受け取った 1 工程だけを行う。リポジトリは `E:/Github/<slug>-guide` と `E:/Github/<slug>-casestudy`。s01 で作る（`playbook/01`「新しいリポジトリを立ち上げる」。公開は s11 まで手元だけ）
5. 区切りごとに、成果物をコミットし、`plan.md` の「進捗」に、終わったこと・数字・次の 1 手を書く。いつ止まっても、次のセッションがここから続けられる状態を保つ
6. 工程の「終わりの条件」を 1 つずつ確かめる。満たした証拠（コマンドの出力、件数）を「進捗」に書く。満たしていないのに終えない
7. `loop.py done <工程> --note "<数字の入った 1 行>"` で閉じ、結果を 3 行以内で書き、**続けて `loop.py` が出した 4 行（何番目の工程か、次の開始、ユーザーの作業）をそのまま載せて**終わる。`yield`・`defer`・`block` でも同じ。公開前の確認の前（s10）は、結果の代わりに確認の依頼の全文を載せる。次の工程は、次のセッションが行う

`mode: "diagnose"` を受け取ったら、同じ工程が何度も止まっている。作業を続ける前に、なぜ止まるかを git・進捗・記録から突き止め、やり方を変える。変えても進まないなら `loop.py block` で理由を残す。

## 途中で

| 起きたこと | すること |
| --- | --- |
| 工程が大きい、文脈が長くなった | 区切りでコミットして `loop.py yield --note`。次のセッションが同じ工程を続ける |
| 25 分以上、出力の無い処理を待つ | 先に `loop.py busy --until <時刻> --reason`（最長 6 時間）。できれば 9 分以内に区切る |
| 時間を置く必要がある（Zenn の 24 時間、公開の反映） | `loop.py defer --until <時刻> --reason` |
| `this session does not hold the stage` と出た | 別のセッションが引き継いだ。何も書き込まずに終わる |
| 人にしかできないことが要る | `loop.py human --add` と PushNotification。その部分を飛ばす |

知らせる（PushNotification、1 行）のは、本を始めた、記事が公開された、人の作業が増えた、止めた、の 4 つだけ。

## 担当の分け方

- 調査・Part の執筆・点検は、サブエージェントに分ける（`prompts/`）。同時に 4 つまで。書いた担当に点検させない
- サブエージェントの結果は、重要な点を自分で一次資料に当たってから使う
- 深い調査では、束ごとに、支持する資料と反証の両方を探させる。見つからなかったことも書かせる

## 記事の PR とマージ（s09〜s12）

- publishing-hub の本体のフォルダはほかの作業と共用なので触らない。`git worktree add E:/Github/publishing-hub-book origin/main -b feat/book-<slug>` で分け、終わったら外す。push と PR は s11
- 原稿・画像・SNS・査読の記録の名前は、全部 `<slug>` で始める（`articles/<slug>-guide.md`、`images/<slug>/`、`social/posts/<slug>-<年月>.yaml`）。`loop.py merge` は、ほかの名前のファイルがあるとマージしない
- 手元の `npm run check` の `review` の段は、公開済みのほかの記事の R3（正本との引用のずれ）でも不合格になる（2026-12-26 時点で 5 本 21 件）。見るのは自分の `<slug>` の行だけで、それが 0 で、CI の `validate` が緑ならよい。ほかの記事は直さない
- Zenn のスラッグは使い回せない。同じ名前の記事が過去に無いことを確かめる
- マージは `loop.py merge --pr <番号>` だけ。断られたら理由を直す。直せないものは PR を開いたまま `human` に登録し、`loop.py block`
