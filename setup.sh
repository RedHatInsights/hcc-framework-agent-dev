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
  "$LOGIN_HELPER/node_modules/.bin/playwright" install chromium

# Fail the image build if the helper's pinned Playwright cannot find its own
# executable. This prevents a successful base-browser install from masking a
# missing helper-specific revision.
UI_TEST_PLAYWRIGHT_PACKAGE="$LOGIN_HELPER/node_modules/playwright" \
PLAYWRIGHT_BROWSERS_PATH="$LOGIN_HELPER_BROWSERS" \
node -e '
const fs = require("node:fs");
const path = require("node:path");
const packageRoot = process.env.UI_TEST_PLAYWRIGHT_PACKAGE;
const { chromium } = require(packageRoot);
const version = require(path.join(packageRoot, "package.json")).version;
const executable = chromium.executablePath();
fs.accessSync(executable, fs.constants.X_OK);
const match = executable.match(/chromium-(\d+)/);
if (!match) throw new Error("Playwright returned an unrecognized Chromium path");
console.log(`[ui-test-agent] Playwright ${version}, Chromium ${match[1]}: ${executable}`);
'

# Instance-specific packages and tools go here:
# dnf install -y --nodocs <package>
# pip3.12 install <package>
# npm install -g <package>

echo "Instance setup complete: hcc-framework-agent-dev"
