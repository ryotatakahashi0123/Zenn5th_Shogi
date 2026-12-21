#!/usr/bin/env bash
# 意見が届いたら、管理者にメールで知らせる設定をする（Cloud Monitoring。1回だけ実行すればよい。何度実行しても増えない）。
#
#   PROJECT_ID=zenn5thshogi bash deploy/notify.sh <メールアドレス>
#
# shogi-web のログの event=idea_received を見張る。続けて届いたときは、5分に1通にまとめる。
set -euo pipefail
: "${PROJECT_ID:?PROJECT_ID を設定してください}"
TO="${1:?宛先のメールアドレスを付けてください}"
NAME="ふりかえり将棋: 意見が届きました"
GC=(gcloud --project "$PROJECT_ID" --quiet)
URL="$("${GC[@]}" run services describe shogi-web --region "${REGION:-asia-northeast1}" --format 'value(status.url)')"
"${GC[@]}" services enable monitoring.googleapis.com
CH="$("${GC[@]}" beta monitoring channels list --filter "type=\"email\" AND labels.email_address=\"$TO\"" --format 'value(name)' | head -1)"
[ -n "$CH" ] || CH="$("${GC[@]}" beta monitoring channels create --type email --display-name "ふりかえり将棋の管理者" \
  --channel-labels "email_address=$TO" --format 'value(name)')"
if [ -n "$("${GC[@]}" alpha monitoring policies list --filter "displayName=\"$NAME\"" --format 'value(name)')" ]; then
  echo "通知の設定は、もうあります"; exit 0
fi
F="$(mktemp)"; trap 'rm -f "$F"' EXIT
cat > "$F" <<JSON
{"displayName": "$NAME", "combiner": "OR", "enabled": true,
 "documentation": {"mimeType": "text/markdown", "content": "アイデア・感想が届きました。ログインして「管理画面」で読んでください: $URL"},
 "conditions": [{"displayName": "意見の受付", "conditionMatchedLog": {
   "filter": "resource.type=\"cloud_run_revision\" AND resource.labels.service_name=\"shogi-web\" AND jsonPayload.event=\"idea_received\""}}],
 "alertStrategy": {"notificationRateLimit": {"period": "300s"}, "autoClose": "1800s"},
 "notificationChannels": ["$CH"]}
JSON
"${GC[@]}" alpha monitoring policies create --policy-from-file "$F" --format 'value(name)'
echo "設定しました"
