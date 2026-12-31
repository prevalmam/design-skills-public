# 検査手順と適用範囲

## 正本と連携

- 列・状態・判定は assets/table-rules.json、共通値は ../html-tool-design/assets/design-tokens.css（スキルルート基準）。共通規約と同じ Python 環境・Playwright Chromium を使う。追加のパッケージは不要。
- table-tokens.css は表の共通表示。見出し線の幅は design-tokens 内に --ui-table-line として宣言する。tests/fixture.py で共通値と表資産を埋め込んだ軽量版の見本を再生成できる。
- 単独検査は python -B scripts/validate_table.py tool.html -o result.json。一括検査は python -B ../html-tool-design/scripts/validate.py tool.html -o result.json。検査出力先はスキル外。0はPASS、1はFAIL、2はINCOMPLETE。埋込JSを実行するため信頼できるHTMLに限る。
- python -B -m unittest discover -s tests で回帰確認する。変更した際は両スキルで実行する。

## 表の作成

各 table と role="grid" の data-table-type は table-rules.json の tableTypes にある `record` または `matrix` と完全一致させる。省略・空文字・旧値 `technical`・未知の値は TYPE 違反（一括検査では TABLE-TYPE）。検査結果の tableType に宣言値を記録する。検査対象の DOM に存在する非表示の表も種別を確認する。種別の妥当性は作成・レビュー時に判断する。マトリクスと状態遷移は下記の追加検査を行う。

1. table に種別と読み上げ名、thead の各 th に scope="col" と data-column-type を付ける。通常は単一見出し行。多段・結合は別途検討。数値比較列は符号付き十進、整数の桁区切りや16進アドレスも規約の正規表現を参照する。異種混在を text で回避しない。
2. 通常値の td に data-source で丸め前の表示用原文を渡す。数値は文字列のまま保持する。コピー検査は選択文字列の照合であり、クリップボードの上書き処理や他形式への変換は別途確認する。ファイル名など表示用の抽出結果は元データとの照合も行う。
3. 状態セルは data-state と規約の label（matrix で matrixLabel があればそちら）を併記する。編集中の空欄は編集終了時に missing へ。data-stage="draft" は未確定の下書きだけに指定する。下書きの表示検査がPASSでも canFinalize が偽なら確定しない。
4. table-layout.js と規約を埋め込み、描画後に TechnicalTable.prepare(table,rules,rows) を呼ぶ。rows は状態ラベルを含む全件分の表示文字列の二次元配列。絞り込み・改ページでも同じ全件を渡す。小数点調整用の空spanは文字列に加算されない。入力中の再描画を避け、編集確定時の拡張・操作部品の最大幅は使用側で管理する。
5. 編集対応時は確定・生成の直前に最新全件を TechnicalTable.checkRows(rules,columnTypes,rows,table.dataset.tableType) に渡し、canFinalize が偽なら処理を止める。状態ラベルは予約語。製品固有の値域や保存先の制約は既存の検査も行う。検査器は外部の保存処理を自動で遮断しない。

## 表示行の照合と確定判定

- 表の読み上げ名（caption、aria-label、aria-labelledby など）と列見出しの scope="col" を検査する。
- 表示行を全件データと行単位で照合する。通常値は data-source、状態は表示ラベルを使い、操作列は除く。同じ内容の行は全件に含まれる件数まで許可する。順序や全件との件数一致は求めないため、検索・並べ替え・改ページに対応する。表示値が同一のレコードの取り違えや、全件データ自体の欠落は別途確認する。
- 検査報告の canFinalize は各表の検索後の幅検査まで含めて判定し、違反・未検査・未確定値があれば偽となる。保存直前の checkRows は従来どおりデータだけを判定する。

## 構造と用途に応じた検査

- [matrix](matrix.md) の MATRIX は行見出し、同じ列種別の交点の幅・高さ、列名の角度混在、IDの傾きを検査する。等幅化による EXCESS は許容理由を報告する。見本を tests/matrix_fixture.py で再生成できる。
- GUIDE は表示中の右下の交点に mouseover と focusin を送り、対象3要素と、距離のある方向の線を検査する。実際のTab移動、全交点、重なり、スクロール後の追従は別途操作確認する。
- [状態遷移表](state-transition.md) の TRANSITION は用途を宣言したときに追加する。通常の表から内容で推定しない。初期状態・遷移先・全組合せを確認する。
- role="grid" も共通検査の対象。検査できる構造は単一見出し行と全列を持つデータ行。独自の仮想表示、複数段やセル結合は個別に確認する。

## 検査の限界

全件の幅・空欄・数値形式と、表示中のセルの整列・実寸・状態・選択文字列を分けて確認する。非表示ページのDOMや保存の成否は個別テスト対象。元の値を渡せない場合、見出しが複雑な場合、全件測定ができない場合は未検査を報告する。表の意味・過大な列幅の理由・操作の視認性は人間とAIが評価する。

副作用のないタブだけ button[type=button] に data-table-preview を付ける。検索欄 input[type=search] に data-table-filter を付けると、該当なし検索の前後で列幅を比較する。指定がなければ現在表示中の表だけを検査し、操作確認は別途行う。
