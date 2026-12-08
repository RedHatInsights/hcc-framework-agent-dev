#!/bin/bash
set -e

echo "hcc-framework-agent-dev" > /home/botuser/app/.instance-id

# Install the UI-test login helper dependencies in the shared runner image.
LOGIN_HELPER=/home/botuser/app/instance/ui-test-agent/agent/login-helper
npm ci --prefix "$LOGIN_HELPER"
# CRITICAL UI TEST AGENT REQUIREMENT: the helper's Playwright package and its
# required Chromium revision MUST match exactly. The shared browser preset
# installs a separate revision; keep this helper-specific install or sign-in
# fails at launch_browser even when the sidecar reports chromium_ready.
PLAYWRIGHT_BROWSERS_PATH=/opt/pw-browsers \
  "$LOGIN_HELPER/node_modules/.bin/playwright" install chromium

# Instance-specific packages and tools go here:
# dnf install -y --nodocs <package>
# pip3.12 install <package>
# npm install -g <package>

echo "Instance setup complete: hcc-framework-agent-dev"
