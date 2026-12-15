#!/bin/bash
set -e

echo "hcc-framework-agent-dev" > /home/botuser/app/.instance-id

# Install the UI-test login helper dependencies in the shared runner image.
LOGIN_HELPER=/home/botuser/app/instance/ui-test-agent/agent/login-helper
npm ci --prefix "$LOGIN_HELPER"
# Keep the login helper's browser separate from the shared browser preset.
# Playwright derives the required Chromium revision from its package lockfile.
LOGIN_HELPER_BROWSERS=/opt/ui-test-agent-browsers
PLAYWRIGHT_BROWSERS_PATH="$LOGIN_HELPER_BROWSERS" \
  node "$LOGIN_HELPER/node_modules/playwright/cli.js" install chromium

# Launch Chromium and run a local-page smoke check during the image build.
# This catches missing revisions, runtime-library problems, and launch errors.
PLAYWRIGHT_BROWSERS_PATH="$LOGIN_HELPER_BROWSERS" \
  node "$LOGIN_HELPER/browser-smoke.mjs"

# Instance-specific packages and tools go here:
# dnf install -y --nodocs <package>
# pip3.12 install <package>
# npm install -g <package>

echo "Instance setup complete: hcc-framework-agent-dev"
