# 単体SVGの作成と検査

## 共通規約の適用

- UTF-8 の `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 幅 高さ">` を使う。幅と高さを指定するときは正の数値またはpxを使う。
- [CSS正本](../assets/design-tokens.css) の `:root` を `<style id="design-tokens"><![CDATA[ ... ]]></style>` に埋め込む。小・中・大のサイズは図の用途に合わせて昇順のpxで調整できる。色、フォント、文字サイズは属性やCSSから変数で参照する。座標や図形の寸法は図ごとに決める。
- 標準は Noto Sans JP と Noto Sans Mono を使う。両方の `@font-face` に必要な文字を含むフォントを data URL で埋め込み、ライセンスを metadata に含める。容量制約がある場合はルートに `data-ui-mode="light"` を指定し、書体の2変数を [rules.json](../assets/rules.json) の `tokens.lightFonts` に合わせる。
- SVGの既定の黒はパレットと異なる。ルートに `fill="var(--color-black)" font-family="var(--font-body)" font-size="var(--font-size-medium)"` を設定すると子要素へ継承される。線だけの図形は `fill="none" stroke="var(--color-gray)"` などとする。数値やコードには `data-ui-role="code"` 等と `font-family="var(--font-mono)"` を指定する。
- 派生色や半透明化、外部画像や外部書体への依存を避ける。位置合わせや余白の美しさは図の目的に応じて判断する。

## 技術表の場合

[表規約](../../technical-table-design/SKILL.md) と [列種別](../../technical-table-design/assets/table-rules.json) を使う。表を含むSVGだけに適用する。

- `g[role=table]` または `g[role=grid]` に `aria-label` と `data-table-type="record"` または `"matrix"` を付ける。各 `g[role=row]` の直下に、先頭行では `role="columnheader"`、本文では `role="cell"` または `"gridcell"` のグループを並べる。列種別は列見出しまたは各セルの `data-column-type` に記す。単に線と文字を並べた図から表を推測しない。
- matrix の本文先頭は `role="rowheader"`。各交点は `tabindex="0"` と当たり判定用の `<rect class="hit" fill="none" pointer-events="all" .../>` を持つ。ガイド線を含めず当たり判定領域で寸法をそろえる。記号や文字がポインターを遮らないようにする。
- 各軸の見出しに `.active`、交点に `.focus` の強調図形を置き、通常は `visibility="hidden"`、対象セルの hover と focus で3点だけ表示する。間に別の交点がある方向に限り、そのセル内の `.guide.horizontal` と `.guide.vertical` を見出しまで表示する。線と強調図形には `pointer-events="none"` を指定する。図面上の線の経路や文字との重なりは別途判断する。
- [状態遷移表](../../technical-table-design/references/state-transition.md) は表に `data-table-purpose="state-transition"`、`data-initial-state`、`data-transition`（initialState・states・triggers を持つJSON）を記す。matrix のトリガー列見出しに `data-trigger`、表示とIDが異なるセルに `data-value` を記す。

## 検査結果

信頼できる作成物に対しスキル直下から `python -B scripts/validate.py figure.svg -o result.json` を実行する。検査にはHTMLと同じ依存ライブラリと Chromium を使う。未知の入力には `--static` を付けて描画・スクリプト実行を省く。出力先はスキル外にする。

- 終了値0は合格、1は違反、2は未完。文字同士の矩形の重なりは警告で、合格時にも件数を確認する。図の外へのはみ出しは違反。未完の場合も検出済みの違反を確認する。
- 初期描画で書体ロード・計算済みの色と書体・表示図形の外接矩形を測る。回転、クリップ、線端、マーカー、文字の代替グリフ、画像内部や複雑な合成は厳密な画素検査の対象外。動的な全状態を保証しない。アニメーション要素や foreignObject がある場合は未完として扱う。
- 表は `measurements[].tables` で件数と内容を確認する。表の検出漏れを防ぐため、元データ上の表数とも照合する。SVGの表専用入口 `technical-table-design/scripts/validate_table.py` は共通検査を含み、表が見つからない場合は合格にしない。
