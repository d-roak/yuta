#!/usr/bin/env sh
set -eu

HARNESS_DIR="$(cd "$(dirname "$0")" && pwd)"
export HARNESS_DIR

target=""
for arg in "$@"; do
	case "$arg" in
		--persona) YUTA_PERSONA=1 ;;
		*)
			if [ -n "$target" ]; then
				echo "usage: $0 [all|shared|claude|codex|opencode|mcp] [--persona]" >&2
				exit 1
			fi
			target="$arg"
			;;
	esac
done
export YUTA_PERSONA="${YUTA_PERSONA:-}"
target="${target:-all}"
case "$target" in
	all|shared|claude|codex|opencode|mcp) ;;
	*)
		echo "install: unknown target '$target'; allowed: all, shared, claude, codex, opencode, mcp" >&2
		exit 1
		;;
esac

. "$HARNESS_DIR/install-lib.sh"

case "$target" in
	all)
		install_shared
		install_claude
		install_codex
		install_opencode
		install_mcp
		echo "all: done"
		echo "Codex asks you to trust new hooks once: run /hooks inside codex."
		;;
	shared) install_shared ;;
	claude) install_claude ;;
	codex) install_codex ;;
	opencode) install_opencode ;;
	mcp) install_mcp ;;
esac
