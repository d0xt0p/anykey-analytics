#!/bin/bash
set -euo pipefail
umask 077
container=${NPM_CONTAINER:-npm-app}
data=$(docker inspect "$container" --format '{{range .Mounts}}{{if eq .Destination "/data"}}{{.Source}}{{end}}{{end}}')
[[ -n "$data" && -d "$data/nginx" ]]
dir=$data/nginx/custom
docker exec "$container" nginx -t
includes=$(docker exec "$container" nginx -T 2>&1 | grep -E 'include .*/server_proxy|include .*/http_top')
[[ $includes == *server_proxy* && $includes == *http_top* ]] || { echo 'Проверьте custom includes NPM'; exit 1; }
mkdir -p "$dir"
cd "$dir"
if [[ ${1:-enable} == disable ]]; then
  for f in server_proxy.conf http_top.conf; do
    if [[ -f $f ]]; then sed -i '/^# BEGIN ANYKEY21$/,/^# END ANYKEY21$/d' "$f"; fi
  done
  docker exec "$container" nginx -t && docker exec "$container" nginx -s reload
  exit
fi
if grep -qs '^# BEGIN ANYKEY21$' http_top.conf server_proxy.conf; then echo 'Уже добавлено. Проверьте конфигурацию.'; exit 1; fi
backup=$(mktemp -d ../anykey-owner-XXXXXXXX)
echo "Backup: $PWD/$backup"
for f in http_top.conf server_proxy.conf; do
  [[ ! -L "$f" ]] || exit 1
  if [[ -f $f ]]; then cp -a "$f" "$backup/"; fi
done
restore(){
  for f in server_proxy.conf http_top.conf; do
    if [[ -f $backup/$f ]]; then cp -a "$backup/$f" .; else rm -f "$f"; fi
  done
}
trap restore ERR
cat >>http_top.conf <<'EOF'

# BEGIN ANYKEY21
map $request_uri $ak_owner_article {
    default 0;
    ~^/[0-9][0-9][0-9][0-9]/[0-9][0-9]/[0-9][0-9]/[^/?]+/?(?:[?]|$) 1;
}
map "$host:$cookie_ak_owner:$request_method:$status:$ak_owner_article" $ak_owner_log {
    default 0;
    "anykey.blog:1:GET:200:1" 1;
    "www.anykey.blog:1:GET:200:1" 1;
}
map $request_uri $ak_owner_path {
    default "";
    ~^(/[^?]*) $1;
}
log_format ak_owner_only '$time_local|$remote_addr|$ak_owner_path';
# END ANYKEY21
EOF
cat >>server_proxy.conf <<'EOF'

# BEGIN ANYKEY21
access_log /data/logs/anykey-owner.log ak_owner_only if=$ak_owner_log;
# END ANYKEY21
EOF
docker exec "$container" nginx -t
docker exec "$container" nginx -s reload
trap - ERR
echo 'OK. Для отмены выполните bash owner.sh disable из каталога установки.'
