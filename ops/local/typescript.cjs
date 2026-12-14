const fs = require("node:fs")
const ts = require(process.argv[2])
const files = JSON.parse(fs.readFileSync(0, "utf8"))
const findings = []

for (const [path, text] of Object.entries(files)) {
	const file = ts.createSourceFile(path, text, ts.ScriptTarget.Latest)
	const report = (rule, offset) => findings.push([path, rule, file.getLineAndCharacterOfPosition(offset).line + 1])
	for (const comment of ts.getLeadingCommentRanges(text, 0) ?? []) {
		if (/^\/\/\/?\s*@ts-nocheck\b/i.test(text.slice(comment.pos, comment.end))) {
			report("unchecked-file", comment.pos)
		}
	}
	if (/\.[cm]?tsx?$/.test(path)) {
		const inspect = (node) => {
			if (node.kind === ts.SyntaxKind.AnyKeyword) report("explicit-any", node.getStart(file))
			ts.forEachChild(node, inspect)
		}
		inspect(file)
	}
}
process.stdout.write(JSON.stringify(findings))
