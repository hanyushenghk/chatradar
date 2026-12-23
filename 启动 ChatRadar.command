#!/bin/zsh
cd "${0:A:h}" || exit 1
echo 'ChatRadar · 仅本机使用'
echo '请打开 http://127.0.0.1:8765/ ，关闭此窗口可停止本次启动的服务。'
exec /usr/bin/python3 -B server.py --port 8765
