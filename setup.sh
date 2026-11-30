#!/bin/bash
set -e

echo "hcc-framework-agent-dev" > /home/botuser/app/.instance-id

# Install the UI-test login helper dependencies in the shared runner image.
LOGIN_HELPER=/home/botuser/app/instance/ui-test-agent/agent/login-helper
if [ -f "$LOGIN_HELPER/package-lock.json" ]; then
  npm ci --prefix "$LOGIN_HELPER"
  # Keep the helper's Chromium revision matched to its pinned Playwright package.
  PLAYWRIGHT_BROWSERS_PATH=/opt/pw-browsers \
    "$LOGIN_HELPER/node_modules/.bin/playwright" install chromium
fi

# Instance-specific packages and tools go here:
# dnf install -y --nodocs <package>
# pip3.12 install <package>
# npm install -g <package>

echo "Instance setup complete: hcc-framework-agent-dev"
