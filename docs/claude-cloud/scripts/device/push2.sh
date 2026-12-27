# push2.sh CODE_COMMIT|- : code to the fork alone (it builds), then HEAD, which must have [skip ci], to both; then check
. ../auth.sh; BR=a31-6.6-claude-turbo; export GCM_INTERACTIVE=never GIT_TERMINAL_PROMPT=0 T
git log -1 --format=%B | grep -qF '[skip ci]' || { echo "HEAD has no [skip ci]"; exit 1; }
o fetch -q origin $BR; git merge-base --is-ancestor FETCH_HEAD HEAD || { echo "origin has other work"; exit 1; }
[ "$1" = - ] || { git push -q fork $1:refs/heads/$BR; sleep 5; }
git push -q fork HEAD:refs/heads/$BR; o push -q origin HEAD:refs/heads/$BR
echo "local $(git rev-parse HEAD)"; echo "fork  $(git ls-remote fork refs/heads/$BR | cut -f1)"; echo "main  $(o ls-remote origin refs/heads/$BR | cut -f1)"; sleep 12
python -I - $(git rev-parse HEAD) <<'P'
import os,sys,json,urllib.request as u
r=u.Request('https://api.github.com/repos/Mouhamad10/mt6768-a31-porting-kit/actions/runs?head_sha='+sys.argv[1],headers={'Authorization':'Bearer '+os.environ['T']})
print('new runs on the main repository:',json.load(u.urlopen(r))['total_count'])
P
