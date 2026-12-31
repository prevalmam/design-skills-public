# Design Skills

**機械には一貫性を、AIには創造性を、人間にはルールの決定権を持たせる。**

HTMLツール、単体SVGと技術表の設計・検査に使う2つのCodexスキルを管理します。共通の設計値は [design-tokens.css](html-tool-design/assets/design-tokens.css) を参照します。

## [HTMLツール設計](html-tool-design/SKILL.md)

- インクには、意味を持たせる。
- 余白には、関係性を持たせる。
- 強調には、強弱を持たせる。

[単体HTMLの見本](html-tool-design/assets/example.html) · [共通規約](html-tool-design/assets/rules.json)

## [技術表の設計](technical-table-design/SKILL.md)

HTML の各 table と role="grid" に `data-table-type="record"`（各行が1件）または `data-table-type="matrix"`（行と列の交点が1件）を明示します。旧値 `technical` は表ごとに用途を確認して移行し、埋め込みの表用 CSS と規約も更新してください。共通検査に加え、[マトリクス](technical-table-design/references/matrix.md)の寸法・角度・ガイド線を検査します。[状態遷移表](technical-table-design/references/state-transition.md)は構造と独立に用途を宣言します。

- 表にする前に、比較する価値を問う。
- 整列には、比較の意図を持たせる。
- 列幅は、情報量から決める。
- 罫線には、区切る理由を持たせる。
- 空欄を許さず、状態を明示する。

[マトリクスの見本](technical-table-design/assets/matrix-example.html) · [レコードの見本](technical-table-design/assets/example.html) · [列種別と状態](technical-table-design/assets/table-rules.json) · [検査の範囲](technical-table-design/references/checks.md)

## 導入

リポジトリを取得し、両スキルのディレクトリを名前を保ったまま Codex の skills 直下に並べます。既存版を更新する場合は変更点を確認してから置き換えます。表だけの依頼では technical-table-design を直接利用できます。

Python 3.12 で確認しています。リポジトリのルートで依存ライブラリとブラウザを準備します。

```sh
python -m pip install -r html-tool-design/scripts/review-requirements.txt
python -m playwright install chromium
python -B tools/run_tests.py
```

## 検査

信頼できるHTML・SVGに対して実行してください。描画検査では埋め込まれたJavaScriptが動きます。出力先はスキルの外に指定します。

```sh
python -B html-tool-design/scripts/validate.py tool.html -o result.json
python -B technical-table-design/scripts/validate_table.py tool.html -o table-result.json
```

[単体SVGの作成と検査](html-tool-design/references/svg.md) では `python -B html-tool-design/scripts/validate.py figure.svg -o result.json` でSVG内の技術表まで検査します。左端の位置や余白の美しさは裁量に委ねます。

上記のHTML用コマンドの1行目は表を含む一括検査、2行目は表単独の検査です。終了値は 0 が PASS、1 が FAIL、2 が INCOMPLETE です。共通入口の `--static` は描画を省略し未完扱いになります。見た目や使いやすさは検査結果と別に評価します。

[変更履歴](CHANGELOG.md)

## 配布前の確認

初版・修正版ともに[検査と配布の手順](html-tool-design/REVIEW.md)を実施します。

## ライセンス

[Apache License 2.0](LICENSE) の下で公開します。
