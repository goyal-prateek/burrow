import os
"""Remove the fourth demo only. Default is a read-only preflight."""
import argparse
import base64
import json
from pathlib import Path
import subprocess
import urllib.request
import uuid

from login import detect

domain = os.environ['BURROW_DOMAIN']
host = 'test4.' + domain


def records_api(root):
    pem = subprocess.check_output([str(root / 'keychain'), 'read', domain])
    if detect(pem) != 'Selected domain: ' + domain:
        raise SystemExit('Unexpected Cloudflare zone')
    block = pem.split(b'-----BEGIN ARGO TUNNEL TOKEN-----')[1].split(b'-----END')[0]
    token = json.loads(base64.b64decode(block))
    url = 'https://api.cloudflare.com/client/v4/zones/' + token['zoneID'] + '/dns_records'

    def request(path, method='GET'):
        req = urllib.request.Request(url + path, method=method,
                                     headers={'Authorization': 'Bearer ' + token['apiToken']})
        with urllib.request.urlopen(req, timeout=15) as response:
            data = json.load(response)
        if not data['success']:
            raise SystemExit('Cloudflare request failed')
        return data['result']
    return request


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('root', type=Path)
    parser.add_argument('--delete-id')
    args = parser.parse_args()
    config = args.root / '.cloudflared'
    tunnel = str(uuid.UUID((config / 'tunnel-id').read_text().strip()))
    request = records_api(args.root)
    query = '?name=' + host
    records = request(query)
    if not records:
        print('Record absent')
        return
    if len(records) != 1:
        raise SystemExit('Ambiguous hostname')
    record = records[0]
    if (record['name'] != host or record['type'] != 'CNAME' or not record['proxied']
            or record['content'].rstrip('.') != tunnel + '.cfargotunnel.com'):
        raise SystemExit('Record does not match this tunnel')
    print(host, record['type'], record['content'], record['id'])
    if args.delete_id is None:
        return
    if record['id'] != args.delete_id:
        raise SystemExit('Record changed')
    deleted = request('/' + record['id'], 'DELETE')
    if deleted['id'] != record['id'] or request(query):
        raise SystemExit('Could not confirm deletion')
    print('Confirmed DNS removal')


if __name__ == '__main__':
    main()
