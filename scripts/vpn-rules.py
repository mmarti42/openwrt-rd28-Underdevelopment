"""Rebuild RD28 rules from a routing-only JSON/YAML file or the public subscription mirror."""
import argparse
import ipaddress as ip
import json
from pathlib import Path
import urllib.request

MIRROR = 'https://raw.githubusercontent.com/mmarti42/ShadowRocketSimpleConfig/846d5d3fee25435aaa88906e7b4f323c025c4407/'
GEO = 'https://raw.githubusercontent.com/Loyalsoldier/geoip/8ab0c3ed11e36face92230aebb10ef45c22c7df7/surge/ru.txt'



def fetch(url):
    with urllib.request.urlopen(url, timeout=60) as f:
        return f.read().decode('utf-8-sig')


def public_rules():
    lines = fetch(MIRROR + 'baseline.conf').splitlines()
    return [s for s in lines if s.startswith(('DOMAIN-SUFFIX,', 'IP-CIDR,', 'RULE-SET,', 'FINAL,'))]


def subscription(file):
    # Read only routing fields. Never serialize subscription nodes, URLs or credentials.
    text = file.read_text(encoding='utf-8-sig')
    if file.suffix in ('.yml', '.yaml'):
        import yaml
        doc = yaml.safe_load(text)
    else:
        doc = json.loads(text)
    if 'subClashRules' in doc:
        doc = json.loads(doc['subClashRules'])
    return doc['rules']


def convert(lines):
    rules, networks = [], []
    tags = set()
    for line in lines:
        kind, val, *rest = line.split(',')
        if kind in ('FINAL','MATCH') and val in ('VPN-Pool','PROXY'):
            break
        if not rest or rest[0] not in ('DIRECT','PROXY','VPN-Pool'):
            raise ValueError('Unsupported action')
        if kind == 'DOMAIN-SUFFIX':
            if not all(x.isascii() and x.replace('-', 'a').isalnum() for x in val.split('.')):
                raise ValueError('Invalid suffix')
            rules.append({'domain':val.lower(), 'route':'direct' if rest[0]=='DIRECT' else 'vpn'})
        elif kind == 'IP-CIDR' and rest[0]=='DIRECT':
            networks.append(str(ip.IPv4Network(val)))
        elif kind in ('RULE-SET','GEOSITE') and rest[0]=='DIRECT':
            if val.endswith('/client-ru-geosite.list'):
                tags.update(['category-ru','yandex'])
            elif val.endswith('/surge/ru.txt') or val == 'ru-ip':
                tags.add('ru-ip')
            else:
                tags.add(val)
        else:
            raise ValueError('Unsupported rule')
    else:
        raise ValueError('Missing default VPN route')
    if tags != {'category-ru','yandex','ru-ip'}:
        raise ValueError('Unexpected geo sources')
    return {'domains':rules,'local':networks}


def write(name, data):
    (OUT/name).write_bytes((json.dumps(data, separators=(',',':'))+'\n').encode())


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--subscription', type=Path)
    parser.add_argument('--out', type=Path, default=Path("build/rd28-rules"))
    args = parser.parse_args()
    OUT = args.out
    OUT.mkdir(exist_ok=True,parents=True)
    policy = convert(subscription(args.subscription) if args.subscription else public_rules())
    domains = {'domain': [], 'domain_suffix': []}
    for line in fetch(MIRROR + 'lists/client-ru-geosite.list').splitlines():
        if line and not line.startswith(('#',';')):
            k, value = line.split(',')
            domains[{'DOMAIN':'domain','DOMAIN-SUFFIX':'domain_suffix'}[k]].append(value)
    nets = [ip.IPv4Network(x.split(',')[1]) for x in fetch(GEO).splitlines() if x.startswith('IP-CIDR,')]
    collapsed = list(map(str,ip.collapse_addresses(nets)))
    assert len(collapsed)>5000 and len(domains['domain_suffix'])>500
    policy['networks']=len(collapsed)
    write('defaults.json',policy)
    write('sites.json',{'version':3,'rules':[domains]})
    write('ru.json',{'version':3,'rules':[{'ip_cidr':collapsed}]})
    print(len(nets),len(collapsed),len(domains['domain']),len(domains['domain_suffix']))
