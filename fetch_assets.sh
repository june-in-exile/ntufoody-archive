#!/bin/bash
set -u
SITE=/Users/june/Documents/ntufoody/site
BASE="https://web.archive.org/web/20250520id_/https://ntufoody.tw"

ASSETS=(
  "/wp-content/themes/rowling/style.css"
  "/wp-content/themes/rowling/fa/css/font-awesome.css"
  "/wp-includes/css/dist/block-library/style.min.css"
  "/wp-content/cache/minify/64d29.css"
  "/wp-content/cache/minify/a5ff7.css"
  "/wp-content/cache/minify/d0fc7.css"
  "/wp-content/cache/minify/419eb.js"
  "/wp-content/cache/minify/73f7b.js"
  "/wp-content/cache/minify/92205.js"
  "/wp-content/cache/minify/9ed70.js"
  "/wp-content/themes/rowling/js/doubletaptogo.js"
  "/wp-content/themes/rowling/js/global.js"
  "/wp-content/plugins/jetpack/_inc/build/widgets/google-translate/google-translate.min.js"
  "/wp-content/plugins/google-analytics-for-wordpress/assets/js/frontend-gtag.min.js"
  "/wp-includes/js/comment-reply.min.js"
  "/wp-includes/js/wp-embed.min.js"
  "/wp-includes/js/jquery/jquery.min.js"
)

for path in "${ASSETS[@]}"; do
  target="$SITE$path"
  mkdir -p "$(dirname "$target")"
  url="$BASE$path"
  size=$(curl -sL "$url" -o "$target" -w "%{size_download}")
  if [ "$size" -gt 200 ]; then
    echo "OK   ($size) $path"
  else
    echo "FAIL ($size) $path"
    rm -f "$target"
  fi
  sleep 2
done
