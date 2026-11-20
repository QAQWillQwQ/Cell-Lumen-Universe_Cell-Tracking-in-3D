import gzip
import hashlib
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SPEC=importlib.util.spec_from_file_location('reviewed_test_runtime',Path(__file__).resolve().parents[1]/'hayes_reviewed_baseline_runtime.py')
runtime=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runtime)

class TraceArchiveTest(unittest.TestCase):
    def test_streamed_archive_matches_original_and_preserves_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            source,dest=Path(tmp)/'events.jsonl',Path(tmp)/'trace.gz'
            body=(b'{"kind":"pull_summary","status":"complete"}\n'*26000)*8
            source.write_bytes(body)
            with patch.object(Path,'read_bytes',side_effect=AssertionError('whole-file read forbidden')):
                digest=runtime.archive_trace(source,dest)
            self.assertEqual(digest,hashlib.sha256(body).hexdigest())
            with gzip.open(dest,'rb') as f:self.assertEqual(f.read(),body)
            self.assertTrue(source.exists())
            self.assertFalse(dest.with_name(dest.name+'.partial').exists())

    def test_failed_verification_does_not_publish_or_delete(self):
        with tempfile.TemporaryDirectory() as tmp:
            source,dest=Path(tmp)/'events.jsonl',Path(tmp)/'trace.gz'
            source.write_text('unique evidence')
            with patch.object(runtime.gzip,'open',side_effect=OSError('readback failure')):
                with self.assertRaises(OSError):runtime.archive_trace(source,dest)
            self.assertTrue(source.exists())
            self.assertFalse(dest.exists())
            self.assertTrue(dest.with_name(dest.name+'.partial').exists())

if __name__=='__main__':unittest.main()
