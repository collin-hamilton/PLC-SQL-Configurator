import sys
import json
from pycomm3 import LogixDriver


def list_tags(ip):
    with LogixDriver(ip) as plc:
        tags = plc.get_tag_list('*')
    print(json.dumps([t['tag_name'] for t in tags]))


def read_tag(ip, tag):
    with LogixDriver(ip) as plc:
        res = plc.read(tag)
    if res is not None and isinstance(res.value, dict):
        print(json.dumps({'fields': list(res.value.keys())}))
    else:
        print(json.dumps({'value': getattr(res, 'value', None)}))


if __name__ == '__main__':
    if len(sys.argv) < 3:
        print('usage: tag_cli.py <list|read> <ip> [tag]')
        sys.exit(1)
    cmd = sys.argv[1]
    ip = sys.argv[2]
    if cmd == 'list':
        list_tags(ip)
    elif cmd == 'read' and len(sys.argv) > 3:
        read_tag(ip, sys.argv[3])
    else:
        print('invalid arguments')
        sys.exit(1)
