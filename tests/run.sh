#!/bin/sh
# Runs every test file at once. Each must report the expected number of passes and no failures.
cd "$(dirname "$0")" || exit 1
rm -rf tmp && mkdir tmp
python3 security.py > tmp/security.txt 2>&1 &
for t in pin install log bills phone text; do timeout 120 node $t.js > tmp/$t.txt 2>&1 & done
wait
bad=0
for want in security:26 pin:25 install:11 log:13 bills:17 phone:34 text:11; do
  t=${want%:*}; n=$(grep -c '^ok' tmp/$t.txt)
  echo "$t: $n of ${want#*:} passed"
  if [ "$n" != "${want#*:}" ] || grep -qE '^(FAIL|ERR|PAGEERROR)' tmp/$t.txt; then grep -vE '^ok' tmp/$t.txt; bad=1; fi
done
exit $bad
