#!/bin/bash
# Generate a Claude-reviewable report from real E2E test results.
# After running: npx playwright test specs/real-e2e/
# Run this script to compile all manifests + screenshots into a review bundle.

RESULTS_DIR="./screenshots/real-e2e"
OUTPUT="./screenshots/real-e2e/REVIEW-BUNDLE.md"

echo "# Helix E2E Test Review Bundle" > "$OUTPUT"
echo "" >> "$OUTPUT"
echo "Generated: $(date -u +%Y-%m-%dT%H:%M:%SZ)" >> "$OUTPUT"
echo "" >> "$OUTPUT"
echo "## Instructions for Claude Reviewer" >> "$OUTPUT"
echo "" >> "$OUTPUT"
echo "Review each test's screenshots and data. For each step:" >> "$OUTPUT"
echo "1. Does the UI look correct? Any visual bugs?" >> "$OUTPUT"
echo "2. Do the numbers/data make scientific sense?" >> "$OUTPUT"
echo "3. Is the data flowing correctly end-to-end?" >> "$OUTPUT"
echo "4. Are there any UX issues visible in the screenshots?" >> "$OUTPUT"
echo "" >> "$OUTPUT"
echo "---" >> "$OUTPUT"
echo "" >> "$OUTPUT"

# Compile all manifests
for dir in "$RESULTS_DIR"/*/; do
  if [ -f "$dir/manifest.json" ]; then
    TEST_NAME=$(basename "$dir")
    echo "## Test: $TEST_NAME" >> "$OUTPUT"
    echo "" >> "$OUTPUT"

    # Include manifest data
    cat "$dir/manifest.json" | python3 -c "
import sys, json
m = json.load(sys.stdin)
print(f\"**Summary:** {m['summary']}\")
print(f\"**Steps:** {m['totalSteps']}\")
print(f\"**Completed:** {m['completed']}\")
print()
for s in m['steps']:
    print(f\"### {s['step']}\")
    print(f\"{s['notes']}\")
    print(f\"![{s['step']}](./{m['test']}/{s['screenshot']})\")
    if s.get('data'):
        print(f\"\\\`\\\`\\\`json\")
        print(json.dumps(s['data'], indent=2))
        print(f\"\\\`\\\`\\\`\")
    print()
" 2>/dev/null >> "$OUTPUT"

    echo "---" >> "$OUTPUT"
    echo "" >> "$OUTPUT"
  fi

  # Include API results if present
  if [ -f "$dir/api-results.json" ]; then
    echo "## API Endpoint Results" >> "$OUTPUT"
    echo '```json' >> "$OUTPUT"
    cat "$dir/api-results.json" >> "$OUTPUT"
    echo '```' >> "$OUTPUT"
    echo "" >> "$OUTPUT"
  fi
done

echo "" >> "$OUTPUT"
echo "## Screenshot Inventory" >> "$OUTPUT"
echo "" >> "$OUTPUT"
find "$RESULTS_DIR" -name "*.png" | sort | while read f; do
  echo "- \`$f\`" >> "$OUTPUT"
done

echo "" >> "$OUTPUT"
echo "---" >> "$OUTPUT"
echo "End of review bundle. Feed this file + the screenshots directory to Claude for review." >> "$OUTPUT"

echo "Review bundle written to: $OUTPUT"
echo "Screenshots at: $RESULTS_DIR"
echo ""
echo "To feed to Claude:"
echo "  cat $OUTPUT"
echo "  # Then share the screenshots directory"
