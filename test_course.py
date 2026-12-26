import unittest
import numpy as np
import course

class TranscriptTests(unittest.TestCase):
    def test_time(self):
        self.assertEqual(course.stamp(3599.9999), '01:00:00,000')
    def test_filename(self):
        self.assertEqual(course.clean('a:b?'), 'a_b_')
    def test_chunk_roundtrip(self):
        audio = np.arange(9 * course.RATE).astype(np.int16)
        parts = list(course.chunks([audio[:731], audio[731:]], 4))
        np.testing.assert_array_equal(np.concatenate(parts), audio)

if __name__ == '__main__':
    unittest.main()
