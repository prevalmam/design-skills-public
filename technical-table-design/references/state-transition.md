# 状態遷移表

状態遷移は表の用途。構造は状態×トリガーなら `matrix`、現在状態・トリガー・遷移先を1行ずつ列挙すれば `record`。いずれも `data-table-purpose="state-transition"` を追加する。通常の比較表にはこの検査を適用しない。

## 設計

- 初期状態は `initialState` で状態IDを明示し、表の前に凡例と一緒に表示する。先頭行や S01 から推定しない。並べ替えで初期状態を動かさない。表示IDを振り直す場合は参照と初期状態も同じ対応で更新する。
- 遷移先ID、遷移なし（`–`、U+2013）、未記入（matrix は `?`、record は「未記入」）を区別する。遷移なしは確定可。自己遷移には自分のIDを書く。共通の適用外（`—`、U+2014）を遷移なしに流用しない。
- IDだけでは意味を追いにくい場合、軸にIDと名称を併記し、参照先の状態名も追えるようにする。遷移元とトリガーを黄、遷移先を黒地に白で示す方法もある。自己遷移、遷移なし、未記入で誤った相手を強調しない。見本は基本の二軸ガイドのみを実装する。

## 単一の遷移先を持つ表の検査

[見本](../assets/matrix-example.html)のように state-transition.js を追加する。以下は初期状態が2行目の例。

```js
const transition = {initialState:'S02', states:['S01','S02'], triggers:['T01','T02']};
const rows = [['S01','S02','–'], ['S02','S01','S02']];
table.dataset.initialState = transition.initialState;
TechnicalTable.prepare(table, rules, rows, {transition});
```

- matrix の各行は現在状態ID、続いて列順の遷移先。列見出しの data-axis-id と全件データの並びを対応させる。record の各行は現在状態ID、トリガーID、遷移先の順。
- 確定前に共通の checkRows と `TransitionTable.check(transition, kind, rows, triggerIds)` の両方で canFinalize を確認する。triggerIds は matrix なら画面の列順のトリガーID配列。record では省略する。
- 各軸IDの一意性、初期状態の存在、全組合せが各1件、遷移先の参照、未確定値を検査する。表示検査では data-initial-state と initialState も照合する。利用者に見える初期状態名と並べ替え前後の意味の同一性は別途確認する。
- 条件分岐で同じ組合せが複数件になる表や、省略時の既定動作がある仕様では、先にデータ表現と検査方法を相談する。
