# rounds/ — 書籍の回を動かす

`books/`（公開しない）の本を、週に 1 冊、[playbook/09](../playbook/09-book-rounds.md) の工程で進める。

| もの | 役目 |
| --- | --- |
| `queue.json` | 本の順番と、1 冊ごとの題材の種・測り方の案・避けること。設定（モデル、枠の上限、自動マージの可否） |
| `docswell.json` | Docswell のまとめ公開を待つスライド（最初の回で作られる） |
| `.loop/state.json` | いまの本と工程、担当のセッション、人の作業（この PC だけ。コミットしない） |
| `.loop/loop.log` | 判定の記録。始めなかった理由も残る |

## しくみ

1. Orca の定期実行「書籍の回」が 30 分ごとに `loop.py gate` を流す。AI は動かないので、枠を使わない
2. 始めてよいときだけ、新しいセッションが `/book-study auto` で 1 工程を受け持つ
3. 次のときは始めない：別のセッションが作業中、枠の上限（リセットの 30 分後に再開）、今週の本が終わった、一時停止中
4. 途中で止まったら（再起動、上限、異常終了）、25 分の沈黙のあと、次のセッションが同じ工程を続ける。5 回目は原因を調べ、それでも進まなければ止まって人を待つ
5. 終わったセッションのタブは、直近の 3 つを残して閉じる（メモリのため）。会話の記録は Claude Code に残る
6. `review_before_publish` が `true` の本は、点検が全部終わったところで止まり、ユーザーの確認を待つ（いまは 1 冊目だけ）。待つ間、次の本は始まらない
7. 本が替わるのは、前の本が終わっていて、水曜 12:00 を過ぎたとき。終わっていなければ、同じ本を続ける

## 操作

```bash
python scripts/book-loop/loop.py status                 # いまの状況
python scripts/book-loop/loop.py pause                  # 次から始めない（動いているセッションはそのまま）
python scripts/book-loop/loop.py resume                 # 再開。止まった状態（blocked）も解く
python scripts/book-loop/loop.py approve                # 公開前の確認を終えた本の公開を許す
python scripts/book-loop/loop.py human --clear 0        # 人の作業を済ませたら消す
python -m unittest discover -s scripts/book-loop        # 判定の試験
```

- Claude Code からは `/book-study status`・`pause`・`resume`・`approve`・`docswell`
- 順番を変える：`queue.json` の `books` を並べ替える。やめる本は `status` を `skip` に
- 本を足す：PDF を `books/` に置き、`queue.json` に 1 件足す
- 記事のマージを人に戻す：`queue.json` の `auto_merge.publishing-hub` を `false` に

## PC の側の前提

- サインインしていて、Orca が起動している（自動起動は登録済み）
- スリープしている間は進まない。Orca の設定「エージェントの実行中はスリープしない」を入れておく
