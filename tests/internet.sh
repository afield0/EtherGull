#!/usr/bin/env bash
# Exercise the deployed probe with fake network tools and isolated state.
set -euo pipefail
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
sed -e "s|/run/|$tmp/|g" -e "s|/sys/class/net/\$dev/carrier|$tmp/carrier|" firmware/overlay/usr/bin/eg-internet > "$tmp/test"
cd "$tmp"
echo 1 >carrier
echo eth1 >eg-port
cat >ip <<'SH'
#!/bin/sh
echo '4: eth1 inet 192.0.2.4/24'
SH
cat >ping <<'SH'
#!/bin/sh
echo '3 packets transmitted, 3 packets received, 0% packet loss'
echo 'round-trip min/avg/max = 10.0/17.5/24.0 ms'
SH
cat >eg-curl <<'SH'
#!/bin/sh
proto=
while [ "$1" != -o ]; do
    case "$1" in
        --proto) proto=$2;;
        -L|--location|-k|--insecure) exit 2;;
    esac
    shift
done
case "$proto:$5" in
    =http:http://www.msftconnecttest.com/connecttest.txt)
        case "$SCENARIO" in
            redirect) echo 302; exit;;
            auth) echo 511; exit;;
            blocked) echo 403; exit;;
            dns) exit 6;;
            timeout) exit 28;;
            wrong) echo "Login" >"$2";;
            *) printf 'Microsoft Connect Test' >"$2";;
        esac ;;
    =https:https://www.microsoft.com/robots.txt)
        [ "$SCENARIO" != cert ] || exit 60
        echo 'Formatting changes are OK' >"$2";;
    *) exit 2;;
esac
echo 200
SH
printf '%s\n' '#!/bin/sh' 'echo "${NOW:-1800000000}"' >date
printf '%s\n' '#!/bin/sh' 'exit 1' >timeout
chmod +x ip ping eg-curl date timeout
export PATH="$PWD:$PATH"
for mode in 'silent yes yes - - - CARD yes' 'active yes yes - - - CARD no' 'active no yes - - - CARD yes'; do
    echo "$mode" >eg-profile
    sh test eth1
    test ! -e eg-eth1.internet
done
echo 'active yes yes - - - DEFAULT yes' >eg-profile
for pair in ok:NONE redirect:POSSIBLE auth:POSSIBLE wrong:POSSIBLE blocked:HTTP-403 dns:DNS timeout:TIMEOUT; do
    SCENARIO=${pair%:*} sh test eth1
    grep -Eq "^192[.]0[.]2[.]4 [0-9]+ 0 17[.]5 0 17[.]5 ${pair#*:} PASS$" eg-eth1.internet
done
SCENARIO=cert sh test eth1
grep -q ' NONE CERT$' eg-eth1.internet
NOW=123 SCENARIO=ok sh test eth1
grep -q ' NONE CLOCK$' eg-eth1.internet
echo 'Internet profile gates, RTT, HTTP portal detection and independent TLS checks passed'
