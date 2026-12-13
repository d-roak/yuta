# Working with the user in Paseo

Use a review page for manual approvals or visual evidence requested by the assignment. Automatic workers hand off to the independent approver. Never ask the user to approve an automatic PR as a routine step.

Resolve implementation choices within scope. Escalate product or pricing decisions, legal or privacy commitments, destructive changes, security model changes, new costs, missing credentials or production access. Continue independent work.

## The page: `.feedback/index.html`

One self-contained page (inline CSS, JS and SVG; no external assets). Prefer a picture to a paragraph. Use real data; say what you did not verify. No secrets, tokens or client data.

### PR review page

Show the PR link, branch and full reviewed SHA. Include what changed, before and after evidence, checks with results, residual risk and any work left open. Identify what merging triggers. Keep credentials and private data out of artifacts.

For manual review only, offer `approve #<PR>` and `changes #<PR>: <request>`. For an automatic PR, include the page with the evidence for the approver and stop.

### Decision page (big decisions only)

The question in one line, your recommendation, only the context needed, and labelled options (1A, 1B, ...) with their trade-offs.

### Copy buttons

The page is served over plain HTTP, where navigator.clipboard is unavailable. Copy with a hidden textarea and document.execCommand('copy'), and always show the reply code as selectable text too.

## Show it

1. Run `yuta review "$PWD"`
   It starts the page and, for web apps, a preview of your branch (only one preview runs at a time, so it stops older ones; rerun this to bring yours back), then prints the URLs. If the preview is skipped or not responding, say so on the page and in your reply.
2. Run `playwright-cli -s=yuta-review open <preview-url> --headed` at the route in question, then `playwright-cli -s=yuta-review tab-new <review-url>`. If there is no app preview, open the review URL first. If the browser cannot reach the host, put the URLs in your reply.
3. Report the URLs and the decision needed, if any.

## Manual approvals

- Accept approval only from the user in this chat for the presented PR. Run `yuta merge <owner/repo> <PR> --reviewed <presented-full-sha>`. Report the result. A new head requires fresh review, including after a rebase.
- On a change request, update the assigned branch within scope, verify again and present the new head. Never push directly to main.
- After review, stop the preview with `yuta review "$PWD" --stop`.
