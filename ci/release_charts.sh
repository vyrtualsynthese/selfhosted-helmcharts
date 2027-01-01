#!/usr/bin/env bash
# Package changed Helm charts, upload them as GitHub releases and update the
# gh-pages index. This replaces helm/chart-releaser-action@v1.6.0 from the old
# GitHub Actions release workflow.

set -euo pipefail

owner="${CHART_RELEASER_OWNER:-vyrtualsynthese}"
repo="${CHART_RELEASER_REPO:-selfhosted-helmcharts}"
charts_dir="${CHART_RELEASER_CHARTS_DIR:-charts}"
config="${CHART_RELEASER_CONFIG:-cr.yaml}"

repo_root="$(git rev-parse --show-toplevel)"
cd "$repo_root"

git fetch --tags

if ! latest_tag="$(git describe --tags --abbrev=0 HEAD~ 2>/dev/null)"; then
	latest_tag="$(git rev-list --max-parents=0 --first-parent HEAD | head -n 1)"
fi

echo "Discovering changed charts since '$latest_tag'..."
changed_files="$(git diff --find-renames --name-only "$latest_tag" -- "$charts_dir")"

changed_charts=()
while IFS= read -r file; do
	[ -n "$file" ] || continue
	case "$file" in
	"$charts_dir"/*/*) ;;
	*) continue ;;
	esac
	relative="${file#"$charts_dir"/}"
	chart_name="${relative%%/*}"
	chart="$charts_dir/$chart_name"
	[ -d "$chart" ] || continue
	[ -f "$chart/Chart.yaml" ] || continue
	if [[ " ${changed_charts[*]:-} " != *" $chart "* ]]; then
		changed_charts+=("$chart")
	fi
done <<<"$changed_files"

if [ "${#changed_charts[@]}" -eq 0 ]; then
	echo "Nothing to do. No chart changes detected."
	exit 0
fi

rm -rf .cr-release-packages .cr-index
mkdir -p .cr-release-packages .cr-index

for chart in "${changed_charts[@]}"; do
	echo "Packaging chart '$chart'..."
	cr package "$chart" --package-path .cr-release-packages --config "$config"
done

echo "Releasing charts..."
cr upload \
	-o "$owner" \
	-r "$repo" \
	-c "$(git rev-parse HEAD)" \
	--config "$config" \
	--skip-existing

echo "Updating charts repo index..."
cr index \
	-o "$owner" \
	-r "$repo" \
	--push \
	--config "$config"
