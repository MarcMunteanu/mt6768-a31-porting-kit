# build.sh IMAGE DL PREV : wait for the build of HEAD, download it and make the image
. auth.sh; export GH_T=$T; SHA=${CODE:-$(git -C kit rev-parse HEAD)}; sleep 45
bash wait.sh $2 $SHA > wait$2.log 2>&1; tail -3 wait$2.log
RID=$(grep -oE "^run [0-9]{9,}" wait$2.log | tail -1 | cut -c5-); [ -d dl$2/b ] || { echo "no bundle, run $RID"; exit 1; }
mkdir -p wifi/inv$2; python wifi/artN.py $RID $2 > artN.log 2>&1 || { tail -3 artN.log; exit 1; }
echo "modem exit $(cat wifi/inv$2/a31-modem-loadable/exit-code.txt)"
NAME=MODEM WITH_MODEM=1 WITH_SOUND=1 COMMIT=$SHA bash mkN5.sh $1 $2 $3 2>&1 | grep -v " [tTdD] "
