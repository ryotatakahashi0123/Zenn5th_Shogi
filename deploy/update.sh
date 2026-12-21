#!/usr/bin/env bash
# 公開中のふりかえり将棋を更新する。ふだんは画面（shogi-web）だけ。権限や設定は変えない。
#
#   export PROJECT_ID=zenn5thshogi
#   bash deploy/update.sh          # 1. 新しい版を、確認用のURLにだけ出す（利用者にはまだ見えない）
#   bash deploy/update.sh go       # 2. 確認できたら、公開URLを新しい版に切り替える
#   bash deploy/update.sh engine   # 将棋エンジン（shogi-engine）を更新する。解析のしかたを変えたときは、画面より先に行う
#   bash deploy/update.sh back     # 困ったら、切り替える前の版に戻す
#
# 確認用のURLも、本番と同じ保存先（Cloud Storage）と Gemini を使う。試すときは試験用の利用者で行う。
# shogi_analyzer/ の kifu_analysis・service・usi_engine か engine_service/ を変えたら、engine も実行する（古い画面からも、そのまま呼べる形を保つこと）。
# 権限や設定を変えたときは、この1本ではなく deploy/setup.sh を使う。
set -euo pipefail
cd "$(dirname "$0")/.."

: "${PROJECT_ID:?先に export PROJECT_ID=zenn5thshogi を実行してください}"
REGION="${REGION:-asia-northeast1}"
REPO="${REPO:-shogi}"
SERVICE=shogi-web
PREV_FILE="${PREV_FILE:-$HOME/.furikaeri_shogi_previous}"
GC=(gcloud --project "$PROJECT_ID" --quiet)

# いま公開URLが見せている版（リビジョン）の名前
serving() {
  "${GC[@]}" run services describe "$SERVICE" --region "$REGION" --format json | python3 -c '
import json, sys
t = json.load(sys.stdin)["status"]["traffic"]
print(max(t, key=lambda x: x.get("percent") or 0)["revisionName"])'
}
# 確認用の印（next）が付いた版の名前かURL
next_of() {
  "${GC[@]}" run services describe "$SERVICE" --region "$REGION" --format json | python3 -c '
import json, sys
t = [x for x in json.load(sys.stdin)["status"]["traffic"] if x.get("tag") == "next"]
print(t[0][sys.argv[1]] if t else "")' "$1"
}

# コミット済みかを確かめ、版の名前（TAG）を決める
name_version() {
  if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
    echo "まだコミットしていない変更があります。どの版を公開したか分からなくなるので、先にコミットしてください。" >&2; exit 1
  fi
  VERSION="$(python3 -c 'import runpy; print(runpy.run_path("shogi_analyzer/version.py")["VERSION"])')"
  TAG="v${VERSION}-$(git rev-parse --short HEAD)"
}

case "${1:-preview}" in
engine)
  name_version
  echo "== ${TAG} をビルド（将棋エンジンだけ）"
  "${GC[@]}" builds submit --config cloudbuild.engine.yaml --substitutions "_REGION=${REGION},_REPO=${REPO},_TAG=${TAG}"
  OLD="$("${GC[@]}" run services describe shogi-engine --region "$REGION" --format 'value(status.latestReadyRevisionName)')"
  "${GC[@]}" run deploy shogi-engine --region "$REGION" \
    --image "${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPO}/shogi-engine:${TAG}"
  echo "元に戻すとき: gcloud run services update-traffic shogi-engine --project ${PROJECT_ID} --region ${REGION} --to-revisions ${OLD}=100"
  ;;
preview)
  name_version
  if python3 -c 'import pytest, streamlit' 2>/dev/null; then
    echo "== 試験"; python3 -m pytest -q --ignore=tests/test_engine_api.py --ignore=tests/test_agent_flow.py
  else
    echo "== 試験は飛ばします（この環境に pytest がありません）。GitHub の Pull request で緑のチェックを確かめてください"
  fi
  echo "== ${TAG} をビルド（画面だけ）"
  "${GC[@]}" builds submit --config cloudbuild.web.yaml --substitutions "_REGION=${REGION},_REPO=${REPO},_TAG=${TAG}"
  echo "== 確認用のURLにだけ出す"
  "${GC[@]}" run deploy "$SERVICE" --region "$REGION" --no-traffic --tag next \
    --image "${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPO}/${SERVICE}:${TAG}"
  echo
  echo "確認用のURL: $(next_of url)"
  echo "画面の一番下が v${VERSION} になっていて、ログインと解析ができたら: bash deploy/update.sh go"
  ;;
go)
  NEW="$(next_of revisionName)"; NOW="$(serving)"
  if [ -z "$NEW" ]; then echo "確認用の版がありません。先に bash deploy/update.sh を実行してください。" >&2; exit 1; fi
  if [ "$NEW" = "$NOW" ]; then echo "公開URLは、もう新しい版（${NEW}）になっています。"; exit 0; fi
  echo "$NOW" > "$PREV_FILE"
  "${GC[@]}" run services update-traffic "$SERVICE" --region "$REGION" --to-revisions "${NEW}=100"
  echo "切り替えました: ${NOW} → ${NEW}"
  echo "元に戻すとき: bash deploy/update.sh back"
  ;;
back)
  if [ ! -s "$PREV_FILE" ]; then
    echo "戻す先の記録がありません。次の一覧から選び、下のコマンドで戻してください。" >&2
    "${GC[@]}" run revisions list --service "$SERVICE" --region "$REGION" >&2
    echo "gcloud run services update-traffic ${SERVICE} --region ${REGION} --to-revisions <版の名前>=100" >&2; exit 1
  fi
  OLD="$(cat "$PREV_FILE")"
  "${GC[@]}" run services update-traffic "$SERVICE" --region "$REGION" --to-revisions "${OLD}=100"
  echo "${OLD} に戻しました"
  ;;
*) echo "使い方: bash deploy/update.sh [engine|go|back]" >&2; exit 2 ;;
esac
