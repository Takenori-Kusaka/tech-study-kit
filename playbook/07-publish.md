# 07 公開と記事

**すべて外向きの行為。それぞれ、ユーザーに確認してから行う。** 無人の書籍の回だけは、確認の代わりに [09](09-book-rounds.md) の「公開の条件」を使う。

## 公開前の確認

```bash
grep -rIl -i "users\\\\\|/users/\|gmail\|BEGIN .*PRIVATE" --exclude-dir=node_modules --exclude-dir=.git .
git status --short   # 書籍の PDF・本文、鍵、make.sh のローカルパスが入っていないか
```

README に：ガイド・ケーススタディ・一覧表の相互リンク、調査日、限界、ライセンス（文章 CC BY 4.0／コード MIT）、生成 AI の利用の開示。件数は結果のファイルから数える。

## 公開の流れ（`/tech-study` の GitHub と Pages）

点検 → ユーザーの承認 → 公開 → 反映の確認を、[Lightflow](https://github.com/google/lightflow) が順に進める（`flows/publish/`）。ガイドとケーススタディの点検（[04](04-factcheck.md)）を終え、`docs/` を作り、`main` にコミットしてから始める。書籍の回は使わない（`loop.py` のまま）。

```bash
bash scripts/flow.sh start --lightflow=flows/publish --log_id=publish-<slug> --payload='{"slug":"<slug>"}'
bash scripts/flow.sh resume --log_id=publish-<slug>                       # 直した後、承認の後、反映待ちの後
bash scripts/flow.sh rewind --log_id=publish-<slug> --from_stage=check    # 点検の後に中身を変えたとき、公開後に出し直すとき。続けて resume
```

| 段 | 通る条件 |
| --- | --- |
| check | 2 つのリポジトリとも：点検の記録（`reviews.mjs`）に全指摘の採否があり、今の原稿の版である。はみ出し・重なり 0。原稿の検査のエラー 0。Web 版の枚数が原稿と同じ。`prepublish_check.py` が問題 0。`main` にコミット済み。ガイドに `reviews/expert*.md` がある |
| approval | **ユーザー本人**が「公開を承認 `<slug>`」とだけ入力した（フックが記録する）。点検し直したら、承認も取り直す |
| publish | 点検した版のまま。リポジトリが無ければ公開で作り、push し、Pages を有効にする |
| live | Web 版の `index.html` が、手元のコミットと同じ |

- PowerPoint を使い、終わると PowerPoint を閉じる。**始める前に、ユーザーが開いている資料が無いかを確かめる**
- 終了コード 5 は待ち（承認か反映）、1 は差し戻し。差し戻しは理由を直して `resume`
- 承認を求めるときは、点検の結果（枚数、残した指摘）と、出る URL を見せる。Claude が承認の記録を作らない
- 流れを通さずに `gh` や `git push` を直接使えば、公開はできてしまう。うっかりを防ぐ仕組みで、守りの壁ではない
- 承認を記録するフック（UserPromptSubmit）は、本人の入力のほかに、`/loop` などの予約した作業、裏のサブエージェントの報告、別のセッションから届いた文でも動く（[公式の文書](https://code.claude.com/docs/en/hooks)、2027-01-01 に確認。試していない）。フックは送り主を見ないので、承認の文を、予約した作業や別のセッションへの伝言に書かない
- 内容が正しいかは見ない。見るのは、点検の記録がそろっているか
- 試用中：回の終わりに、差し戻しの回数と、手で助けた回数を `plan.md` の「進捗」に書く。次に広げるかは、それで決める

## GitHub と Pages（流れを使わないとき）

```bash
gh repo create <owner>/<slug>-guide --public --description "..." --source . --remote origin --push
# Pages：Settings → Pages → main / docs。Web 版は docs/index.html（#sN でスライドに飛べる）
```

## Docswell

- Claude in Chrome で docswell.com を開き、ユーザーがログイン
- PDF をアップロード（file_upload）。タイトル、説明（リポジトリと Web 版へのリンク）、タグ、公開範囲を入れる
- 更新は同じスライドの「差し替え」で URL を保つ

## 記事（publishing-hub）

**進め方は [12](12-phases.md) の「記事」と「SNS」**（案や原稿への承認は求めず、公開した記事を読んでもらって直す。SNS は記事の公開の後に別に進める）。下は publishing-hub の中での手順。

`E:\Github\publishing-hub` の `AGENTS.md` と `CLAUDE.md` が正本。要点：

1. ブランチを切る（`main` に push しない）
2. 執筆の担当（[prompts/article-writer.md](../prompts/article-writer.md)）が、決めた題と冒頭の続きを、Zenn（正本）・Qiita・note の 1 本ずつ書く。正本にない事実を足さない。`lint/policies/review.json` に新しいリポジトリを正本として登録
3. `node scripts/review/pack.mjs <原稿>` で入力を作り、**原稿ごとに事実の査読と読者役を別の担当**に（`scripts/review/prompts/` の指示書）。出力は `.tmp/review/<id>/fact.yaml`・`cold.yaml`
4. 取りまとめ役（自分）が採否を決め、執筆の担当が直す（[04 の「指摘の反映」](04-factcheck.md)。長くしない）。`meta.yaml` → `node scripts/review/assemble.mjs <原稿>`。**原稿と記録は別のコミット**
5. `npm run check`（review 以外エラー 0、派生物の段階は警告 0）、`npm run social:validate`、`npm test`
6. push して PR。ユーザーがマージすると即時公開。**Zenn・Qiita・note・LinkedIn・Bluesky の 5 つに漏れなく出す**のが既定で、外すときは理由をユーザーに伝える。SNS は記事の公開の後に別の PR で出し、それまで `lint/policies/channels.json` の `pending` に書く。全部のマージ後に `python scripts/book-loop/loop.py published --slug <原稿の名前の共通の頭>` と各 URL で、5 つとも出たことを確かめてから報告

注意：査読の出力が YAML として壊れていたら、書いた担当に直させる（取りまとめ役は中身を書き換えない）。

## Teams の共有文の型

```
**【共有】<タイトル>を公開しました**
<何の資料か、誰向けか、1〜2 文>
<一番伝えたいこと、1〜2 文>

■ ガイド（N 枚のスライド）
- 内容：…
- 根拠：…
- Web 版／Docswell／リポジトリ（調査ノート・書籍の対応表・ファクトチェックの記録）

■ ケーススタディ（実測）
- 題材と測り方、主な結果 3 点、実機と模擬の区別
- リポジトリ

■ 付録：一覧表（Excel、N 行）
- 何が入っているか、どう使えるか、ダウンロードのリンク

■ 記事
- Zenn／Qiita／note

※ 調査日、仕様が変わること、生成 AI の利用の開示
```

**ガイドのリポジトリのリンクを落とさない**（根拠の記録そのもの。JWT の回で落としてユーザーに指摘された）。
