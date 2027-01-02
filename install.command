#!/bin/sh
# Fresh install for the active Hermes profile. Keep Hermes in charge of the plugin.
set -eu
repo=https://github.com/dhansxd/hermes-original-chrome-cdp
revision=$(git ls-remote --exit-code "$repo" refs/heads/dev/prd-1.3)
hermes plugins install --enable --ref "${revision%%[[:space:]]*}" "$repo"
hermes original-chrome-engine install
hermes config set browser.cloud_provider original-chrome-default
echo 'Original Chrome installed. Enable remote debugging in Chrome and macOS Accessibility for Hermes.'
echo 'New chat: “Check Original Chrome setup and explain what is missing for my chosen features.”'
echo 'Optional Telegram: one bot, separate HTTPS endpoints for Kredensial and Live Browser; Live also uses WebRTC.'
echo 'Check: hermes original-chrome-engine status · Skill: original-chrome-default:chrome-profiles → references/setup.md'
