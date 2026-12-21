# 画面で使うフォント

BIZ UDPゴシック（ユニバーサルデザインの書体。SIL Open Font License 1.1、`OFL.txt`）です。
画面を早く開けるように、よく使う文字（JIS第1水準の漢字・かな・英数字・記号と、画面の文で使う文字）だけを取り出し、WOFF2 にしました。
入っていない文字（珍しい人名の漢字など）は、端末の別の書体で表示されます。
`.streamlit/config.toml` と `assets/*/index.html` が読み込みます。PDF に使うフォントは `assets/fonts/` にあります。
