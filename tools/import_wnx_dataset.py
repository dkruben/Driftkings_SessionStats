# -*- coding: utf-8 -*-
"""Import a locally supplied WNX expected-value file into a SessionStats configuration directory.

Controlled-testing helper, not part of the WOTMOD and not run by the game. It never downloads anything: the
input is a file the owner obtained under the publisher's usage conditions, and the dataset is never bundled or
committed. The import goes through the same validated ExpectedCache the mod reads (schema, duplicates, fallback
count, raw and normalized SHA-256, formula and assistance definition).

    py -3 tools/import_wnx_dataset.py FILE CONFIG_DIR [--source URL] [--retrieved YYYY-MM-DD]

CONFIG_DIR is the directory that contains cache/ (the mod's configs/driftkings_sessionstats directory, or a
scratch copy of it). The dataset revision label is a local snapshot id derived from the retrieval date and the file
checksum, because the publisher response timestamp is not a stable revision.
"""
from __future__ import print_function

import argparse
import hashlib
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'src', 'python'))

from driftkings_sessionstats.statistics import ratings  # noqa: E402

DEFAULT_SOURCE = 'https://api.tomato.gg/api/wnx/wnx-expected-values.json'


def import_wnx(filename, config_dir, source=DEFAULT_SOURCE, retrieved=None):
    with open(filename, 'rb') as stream:
        digest = hashlib.sha256(stream.read()).hexdigest()
    if retrieved is None:
        import time
        retrieved = time.strftime('%Y-%m-%d', time.gmtime())
    version = 'local-snapshot:%s:%s' % (retrieved, digest[:16])
    return ratings.ExpectedCache(config_dir).import_file(
        'wnx', filename, source=source, table_date=retrieved, version=version, imported_on=retrieved,
        formula_version=ratings.WNX_FORMULA_VERSION, assistance_definition=ratings.SELECTED_WNX_POLICY)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('file')
    parser.add_argument('config_dir')
    parser.add_argument('--source', default=DEFAULT_SOURCE)
    parser.add_argument('--retrieved')
    args = parser.parse_args(argv)
    document = import_wnx(args.file, args.config_dir, args.source, args.retrieved)
    meta = document['metadata']
    print('imported %d vehicles (%d rejected, %d fallback) version=%s raw_sha256=%s table_sha256=%s' % (
        meta['valid_vehicles'], meta['rejected_entries'], meta['fallback_entries'], meta['version'],
        meta['sha256'], meta['table_sha256']))
    return 0


if __name__ == '__main__':
    sys.exit(main())
