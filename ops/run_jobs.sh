#!/bin/zsh
# Every minute: load what the archive pulled, freeze what's due, score
# what's out. Each job does nothing when nothing is due, so running often is
# safe. After 00:10 Copenhagen: the day's stamped file, pushed (only when
# nothing unapproved is on main). Every 5 min: the local health check. Hourly:
# the backup to the private nordcast-backups repo.
set -u
export PATH=/opt/homebrew/bin:/usr/bin:/bin
cd "$(dirname "$0")/.."
unset VIRTUAL_ENV DATABASE_URL BACKUP_REPO  # the shell's are energy-forecasting's
[[ -f .env ]] && { set -a; . ./.env; set +a; }
stamp() { date -u +%FT%TZ; }

# Push only the jobs' own commits. Anything else ahead of origin/main is work
# waiting for my approval, so the push is held and logged, not made.
push_own() {
  git fetch -q origin main 2>&1 || { echo "$(stamp) $1 push failed: fetch"; return; }
  local others
  others=$(git log --format='%h %s' origin/main..main | grep -vE '^[0-9a-f]+ (Stamp dk1-[0-9-]+(, dk1-[0-9-]+)*|Scorecard [0-9]{4}-[0-9]{2}-[0-9]{2})$')
  if [[ -n $others ]]; then
    echo "$(stamp) $1 push held: unapproved commits on main: ${others//$'\n'/; }"
  else
    git push -q origin main 2>&1 || echo "$(stamp) $1 push failed"
  fi
}

uv run --quiet python jobs/pull_live.py || echo "$(stamp) pull_live failed"
uv run --quiet --group models python jobs/freeze.py || echo "$(stamp) freeze failed"
uv run --quiet python jobs/score.py || echo "$(stamp) score failed"

if [[ $(TZ=Europe/Copenhagen date +%H%M) -ge 0010 ]]; then
  if uv run --quiet python jobs/stamp_daily.py | grep -q '^Stamp'; then
    uv run --quiet python jobs/scorecard.py || echo "$(stamp) scorecard failed"
    push_own stamp
    # Once a day, after the stamp: the full suite, on its own test database so
    # it can't drop one another session is using.
    if ! out=$(NORDCAST_TEST_DB=nordcast_test_daily uv run --quiet --all-groups pytest -q 2>&1); then
      echo "$(stamp) daily tests failed: ${out##*$'\n'}"
      osascript -e 'display notification "The daily test run failed: see the jobs log" with title "nordcast"'
    fi
  fi
fi

# Every 5 min: status/heartbeat.json; a stale record reaches the log and the screen.
alarm=$(uv run --quiet python jobs/heartbeat.py | grep '^ALARM')
if [[ -n $alarm ]]; then
  echo "$(stamp) $alarm"
  osascript -e 'display notification "Freezes or pulls have gone stale: see the jobs log" with title "nordcast"'
fi

# Minute 05 of each hour; launchd's start drift can skip one, the next hour covers it.
if [[ $(date -u +%M) == 05 ]]; then
  uv run --quiet python -c 'from nordcast import backup; backup.run("hourly")'
  # Energinet's column definitions and sign against the pins; a change reaches
  # the log and the screen. Exit 0 when unchanged or unreachable.
  if ! uv run --quiet pytest -q --network tests/test_eds_definitions.py tests/test_sign_convention.py >/dev/null 2>&1; then
    echo "$(stamp) EDS definitions or sign changed: see tests/test_eds_definitions.py, tests/test_sign_convention.py"
    osascript -e 'display notification "Energinet changed a column definition or sign" with title "nordcast"'
  fi
fi
