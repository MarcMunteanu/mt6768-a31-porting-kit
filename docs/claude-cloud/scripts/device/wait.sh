N=$1; SHA=${2:-$(git -C kit rev-parse HEAD)}
for i in 1 2 3 4 5 6; do RID=$(curl -s "https://api.github.com/repos/MarcMunteanu/mt6768-a31-porting-kit/actions/runs?head_sha=$SHA" | python -c "
import json,sys
for r in json.load(sys.stdin).get('workflow_runs',[]):
    if 'integration' in r['name']:print(r['id'])"); [ -n "$RID" ] && break; sleep 5; done
echo run $RID $SHA
sed "s/3e739d778ab9df0fff4d8f3138e941305bdd6cf3/$SHA/;s/51852802079/$RID/g;s/dl9/dl$N/g;s/fail9/fail$N/;s/time.sleep(40)/time.sleep(20)/" wait9.py > wait$N.py
exec python wait$N.py
