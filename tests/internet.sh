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
while [ "$1" != -o ]; do shift; done
case "$5" in
    *msftconnecttest*)
        case "$SCENARIO" in
            cert) exit 60;;
            redirect) echo 302; exit;;
            wrong) echo "Login" >"$2";;
            *) printf 'Microsoft Connect Test' >"$2";;
        esac ;;
    *) echo '# Robots.txt file for www.microsoft.com v2' >"$2";;
esac
echo 200
SH
chmod +x ip ping eg-curl
export PATH="$PWD:$PATH"
for mode in 'silent yes yes - - - CARD yes' 'active yes yes - - - CARD no' 'active no yes - - - CARD yes'; do
    echo "$mode" >eg-profile
    sh test eth1
    test ! -e eg-eth1.internet
done
echo 'active yes yes - - - DEFAULT yes' >eg-profile
for pair in ok:PASS cert:CERT redirect:REDIRECT wrong:CONTENT; do
    SCENARIO=${pair%:*} sh test eth1
    grep -Eq "^192[.]0[.]2[.]4 [0-9]+ 0 17[.]5 0 17[.]5 ${pair#*:} PASS$" eg-eth1.internet
done
echo 'Internet profile gates, RTT, certificate, redirects and body checks passed'
