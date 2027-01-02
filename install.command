#!/bin/sh
# Fresh install for the active Hermes profile. Keep Hermes in charge of the plugin.
set -eu
repo=https://github.com/dhansxd/hermes-original-chrome-cdp
revision=$(git ls-remote --exit-code "$repo" refs/heads/dev/prd-1.3)
hermes plugins install --enable --ref "${revision%%[[:space:]]*}" "$repo"
hermes original-chrome-engine install
hermes original-chrome-engine install --peekaboo
hermes config set browser.cloud_provider original-chrome-default
echo 'Original Chrome installed. Open a new Hermes session after completing Chrome setup.'
